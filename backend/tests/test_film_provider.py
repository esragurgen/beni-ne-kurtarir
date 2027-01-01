from collections.abc import Sequence
from typing import Any

import httpx
import pytest

from app.providers.base import ContentProvider
from app.providers.film import (
    MAX_CANDIDATES,
    MAX_PAGE,
    MAX_TOPIC_RESULTS,
    MIN_GENRE_RESULTS,
    FilmProvider,
)
from app.providers.tmdb import (
    PAGE_SIZE,
    THEME_KEYWORD_IDS,
    TOPIC_KEYWORD_IDS,
    TMDbClient,
    create_http_client,
)
from app.rules.film import MAX_EPISODE_MINUTES, MAX_MOVIE_MINUTES
from app.schemas.analysis import EmotionAnalysis, Topic
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA, make_analysis

pytestmark = pytest.mark.anyio

# Staying for the whole evening adds no rules.
ANSWERS = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
# Leaving with ANALYSIS_DATA's need (comfort) excludes dark genres and all themes.
LEAVE = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.EVENING)


def movie(id: int, title: str, year: int, genres: Sequence[int] = ()) -> dict[str, Any]:
    return {
        "id": id,
        "title": title,
        "original_title": title,
        "overview": "Overview",  # else an English one is requested
        "release_date": f"{year}-01-01",
        "genre_ids": list(genres),
    }


def show(id: int, name: str, year: int, genres: Sequence[int] = ()) -> dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "original_name": name,
        "overview": "Overview",
        "first_air_date": f"{year}-01-01",
        "genre_ids": list(genres),
    }


# What our fake TMDb knows. ANALYSIS_DATA suggests Paddington 2, Ted Lasso and Amélie.
SEARCH = {
    "Paddington 2": [movie(346648, "Paddington 2", 2017, [35, 10751])],
    "Ted Lasso": [show(97546, "Ted Lasso", 2020, [35, 18])],
    "Amélie": [movie(194, "Amélie", 2001, [35, 10749])],
    "Se7en": [movie(807, "Se7en", 1995, [80, 9648, 53])],  # crime, thriller
}
DISCOVER_MOVIES = [movie(1, "Movie A", 2010), movie(194, "Amélie", 2001)]
DISCOVER_SHOWS = [show(2, "Show B", 2015)]

# Keywords and length of a title, by detail path. Others: no keywords, 100 minutes.
DETAILS: dict[str, tuple[list[int], int | None]] = {}
SUICIDE, GRIEF = 236, 9872  # TMDb keyword ids


def details_body(path: str) -> dict[str, Any]:
    keyword_ids, runtime = DETAILS.get(path, ([], 100))
    keywords = [{"id": i, "name": "keyword"} for i in keyword_ids]
    if path.startswith("/movie/"):
        return {"runtime": runtime, "keywords": {"keywords": keywords}}
    episodes = [runtime] if runtime else []
    return {"episode_run_time": episodes, "keywords": {"results": keywords}}


class FakeTMDb:
    """Answers TMDb requests from the data above and records what was asked."""

    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()  # paths or queries that answer 500
        self.paths: list[str] = []
        self.searched: list[str] = []
        self.discovers: list[tuple[str, httpx.QueryParams]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/3")
        self.paths.append(path)
        query = request.url.params.get("query", "")
        if path.startswith("/search/"):
            self.searched.append(query)
        if path.startswith("/discover/"):
            self.discovers.append((path, request.url.params))
        if path in self.failing or query in self.failing:
            return httpx.Response(500)
        if path.startswith("/search/"):
            return httpx.Response(200, json={"results": SEARCH.get(query, [])})
        if path.startswith(("/movie/", "/tv/")):
            return httpx.Response(200, json=details_body(path))
        if path == "/discover/movie":
            return httpx.Response(200, json={"results": DISCOVER_MOVIES})
        return httpx.Response(200, json={"results": DISCOVER_SHOWS})

    def params(self, path: str, name: str) -> list[str | None]:
        """The value of one parameter in each discover request to the path."""
        return [params.get(name) for p, params in self.discovers if p == path]


def make_provider(tmdb: FakeTMDb) -> FilmProvider:
    http = create_http_client("fake-token", transport=httpx.MockTransport(tmdb))
    return FilmProvider(TMDbClient(http))


def analysis_with(**film: Any) -> EmotionAnalysis:
    return EmotionAnalysis.model_validate(
        ANALYSIS_DATA | {"film": ANALYSIS_DATA["film"] | film}
    )


def answers_with(time: TimeBudget) -> UserAnswers:
    return UserAnswers(direction=Direction.STAY, time=time)


def set_details(
    monkeypatch: pytest.MonkeyPatch, path: str, keywords: list[int], runtime: int
) -> None:
    monkeypatch.setitem(DETAILS, path, (keywords, runtime))


def test_film_provider_is_a_content_provider() -> None:
    provider: ContentProvider = make_provider(FakeTMDb())  # checked by mypy
    assert provider is not None


async def test_verified_suggestions_come_first_then_genre_titles() -> None:
    provider = make_provider(FakeTMDb())

    candidates = await provider.search_candidates(make_analysis(), ANSWERS)

    titles = [(c.title, c.from_llm) for c in candidates]
    assert titles == [
        ("Paddington 2", True),
        ("Ted Lasso", True),
        ("Amélie", True),
        ("Movie A", False),
        ("Show B", False),  # movies and shows alternate
        # "Amélie" from discover is a repeat, so it is dropped
    ]


async def test_unknown_suggestions_are_dropped() -> None:
    analysis = analysis_with(
        titles=[
            {"title": "No Such Film", "year": 2001, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Paddington 2", "year": 1990, "kind": "movie"},  # wrong year
        ]
    )

    candidates = await make_provider(FakeTMDb()).search_candidates(analysis, ANSWERS)

    assert [c.title for c in candidates if c.from_llm] == ["Ted Lasso"]


async def test_tv_discover_is_skipped_when_genres_have_no_tv_id() -> None:
    tmdb = FakeTMDb()
    analysis = analysis_with(genres=["romance", "history"])  # movie-only genres

    await make_provider(tmdb).search_candidates(analysis, ANSWERS)

    assert "/discover/tv" not in tmdb.paths
    assert "/discover/movie" in tmdb.paths


async def test_list_is_cut_at_max_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(20)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), ANSWERS
    )

    assert len(candidates) == MAX_CANDIDATES


async def test_failed_requests_are_skipped(caplog: pytest.LogCaptureFixture) -> None:
    tmdb = FakeTMDb(failing={"Ted Lasso", "/discover/tv"})

    candidates = await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    titles = [c.title for c in candidates]
    assert "Ted Lasso" not in titles
    assert "Show B" not in titles
    assert "Paddington 2" in titles
    assert "TMDb request failed (500)" in caplog.text


async def test_tmdb_down_returns_empty_list() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    http = create_http_client("fake-token", transport=httpx.MockTransport(down))
    provider = FilmProvider(TMDbClient(http))

    assert await provider.search_candidates(make_analysis(), ANSWERS) == []


async def test_few_genre_results_add_first_genre_alone() -> None:
    tmdb = FakeTMDb()  # discover answers fewer than MIN_GENRE_RESULTS titles

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    # ANALYSIS_DATA's genres: comedy (35), drama (18)
    assert tmdb.params("/discover/movie", "with_genres") == ["35,18", "35"]


async def test_enough_genre_results_need_no_second_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(MIN_GENRE_RESULTS)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    assert tmdb.params("/discover/movie", "with_genres") == ["35,18"]


# --- rules ---


async def test_discover_leaves_out_excluded_genres_of_each_kind() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), LEAVE)

    # comfort excludes crime (80), thriller (53), horror (27) and war (10752 / 10768)
    assert set(tmdb.params("/discover/movie", "without_genres")) == {"27,53,80,10752"}
    assert set(tmdb.params("/discover/tv", "without_genres")) == {"80,10768"}


async def test_excluded_genres_are_not_searched() -> None:
    tmdb = FakeTMDb()
    analysis = analysis_with(genres=["thriller", "comedy"])  # comfort: no thriller

    await make_provider(tmdb).search_candidates(analysis, LEAVE)

    assert tmdb.params("/discover/movie", "with_genres") == ["35"]


async def test_suggestion_with_excluded_genre_is_dropped() -> None:
    analysis = analysis_with(
        titles=[
            {"title": "Se7en", "year": 1995, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Paddington 2", "year": 2017, "kind": "movie"},
        ]
    )

    candidates = await make_provider(FakeTMDb()).search_candidates(analysis, LEAVE)

    titles = [c.title for c in candidates]
    assert "Se7en" not in titles
    assert "Ted Lasso" in titles


async def test_genre_title_with_excluded_genre_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # TMDb should never send it, but we do not rely on that.
    monkeypatch.setattr(
        f"{__name__}.DISCOVER_MOVIES", [movie(1, "Dark Comedy", 2010, [35, 80])]
    )

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), LEAVE
    )

    assert "Dark Comedy" not in [c.title for c in candidates]


async def test_staying_leaves_out_no_genre_and_no_theme() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    for path in ("/discover/movie", "/discover/tv"):
        assert set(tmdb.params(path, "without_genres")) == {None}
        assert set(tmdb.params(path, "without_keywords")) == {None}


async def test_short_time_finds_only_short_episodes() -> None:
    tmdb = FakeTMDb()

    candidates = await make_provider(tmdb).search_candidates(
        make_analysis(), answers_with(TimeBudget.SHORT)
    )

    assert tmdb.searched == ["Ted Lasso"]  # movie suggestions are not searched
    assert "/discover/movie" not in tmdb.paths
    assert (
        tmdb.params("/discover/tv", "with_runtime.lte")
        == [str(MAX_EPISODE_MINUTES)] * 2
    )  # also when topped up with the first genre
    assert {c.kind for c in candidates} == {"tv"}


async def test_medium_time_limits_only_movie_length() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(
        make_analysis(), answers_with(TimeBudget.MEDIUM)
    )

    assert set(tmdb.params("/discover/movie", "with_runtime.lte")) == {
        str(MAX_MOVIE_MINUTES)
    }
    assert set(tmdb.params("/discover/tv", "with_runtime.lte")) == {None}


async def test_whole_evening_has_no_runtime_limit() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    assert all("with_runtime.lte" not in params for _, params in tmdb.discovers)


# --- sensitive themes and suggestion details ---

TED_LASSO = "/tv/97546"
PADDINGTON = "/movie/346648"


async def test_discover_leaves_out_sensitive_keywords_when_leaving() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), LEAVE)

    every = sorted(i for ids in THEME_KEYWORD_IDS.values() for i in ids)
    expected = {",".join(str(i) for i in every)}
    assert set(tmdb.params("/discover/movie", "without_keywords")) == expected
    assert set(tmdb.params("/discover/tv", "without_keywords")) == expected


@pytest.mark.parametrize("keyword", [SUICIDE, GRIEF])
@pytest.mark.parametrize(("answers", "kept"), [(LEAVE, False), (ANSWERS, True)])
async def test_sensitive_suggestion_is_dropped_only_when_leaving(
    monkeypatch: pytest.MonkeyPatch, keyword: int, answers: UserAnswers, kept: bool
) -> None:
    set_details(monkeypatch, TED_LASSO, [keyword], 30)

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), answers
    )

    titles = [c.title for c in candidates]
    assert ("Ted Lasso" in titles) is kept
    assert "Paddington 2" in titles


async def test_suggestion_that_cannot_be_checked_is_dropped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    tmdb = FakeTMDb(failing={TED_LASSO})

    candidates = await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    titles = [c.title for c in candidates]
    assert "Ted Lasso" not in titles
    assert "Paddington 2" in titles
    assert "TMDb request failed (500)" in caplog.text


async def test_only_found_suggestions_are_checked() -> None:
    tmdb = FakeTMDb()
    analysis = analysis_with(
        titles=[
            {"title": "No Such Film", "year": 2001, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Paddington 2", "year": 2017, "kind": "movie"},
        ]
    )

    await make_provider(tmdb).search_candidates(analysis, ANSWERS)

    checked = [p for p in tmdb.paths if p.startswith(("/movie/", "/tv/"))]
    assert sorted(checked) == [PADDINGTON, TED_LASSO]


async def test_medium_time_drops_long_suggested_movies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_details(monkeypatch, PADDINGTON, [], MAX_MOVIE_MINUTES + 1)
    set_details(monkeypatch, "/movie/194", [], MAX_MOVIE_MINUTES)  # Amélie

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), answers_with(TimeBudget.MEDIUM)
    )

    titles = [c.title for c in candidates]
    assert "Paddington 2" not in titles
    assert "Amélie" in titles


async def test_short_time_drops_shows_with_long_episodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_details(monkeypatch, TED_LASSO, [], MAX_EPISODE_MINUTES + 1)

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), answers_with(TimeBudget.SHORT)
    )

    assert "Ted Lasso" not in [c.title for c in candidates]


async def test_suggestion_with_unknown_length_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(DETAILS, PADDINGTON, ([], None))

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), answers_with(TimeBudget.MEDIUM)
    )

    assert "Paddington 2" in [c.title for c in candidates]


async def test_whole_evening_keeps_long_suggestions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_details(monkeypatch, PADDINGTON, [], 300)

    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), ANSWERS
    )

    assert "Paddington 2" in [c.title for c in candidates]


# --- titles shown before ---


async def test_seen_titles_make_room_for_new_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(40)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)
    provider = make_provider(FakeTMDb())
    first = await provider.search_candidates(make_analysis(), ANSWERS)

    second = await provider.search_candidates(
        make_analysis(), ANSWERS, seen=[c.key for c in first]
    )

    assert len(second) == MAX_CANDIDATES  # filtered before the list is cut
    assert not {c.key for c in first} & {c.key for c in second}


async def test_seen_movie_does_not_hide_a_show_with_the_same_id() -> None:
    seen = ["movie-97546"]  # Ted Lasso is tv-97546

    found = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), ANSWERS, seen
    )

    assert "Ted Lasso" in [c.title for c in found]


# --- the user's filters ---


def choosing(**filters: Any) -> UserAnswers:
    return UserAnswers.model_validate(ANSWERS.model_dump() | filters)


async def test_filters_also_apply_to_suggestions() -> None:
    # All three suggestions are foreign movies or series.
    candidates = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), choosing(film_types=["series"])
    )
    turkish = await make_provider(FakeTMDb()).search_candidates(
        make_analysis(), choosing(film_types=["series"], film_origins=["turkish"])
    )

    assert [c.title for c in candidates] == ["Ted Lasso", "Show B"]
    assert turkish == []


async def test_movies_and_series_leave_out_the_other_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    japanese, korean = {"original_language": "ja"}, {"original_language": "ko"}
    shows = [
        show(1, "Anime", 2010, [16, 35]) | japanese,
        show(2, "K-drama", 2010, [18]) | korean,
        show(3, "Documentary", 2010, [99]),
        show(4, "Cartoon", 2010, [16, 35]),
        show(5, "Korean comedy", 2010, [35]) | korean,
        show(6, "Talk show", 2010, [10767, 35]),
        show(7, "Drama with a wrong genre", 2010, [10764, 18]),
    ]
    monkeypatch.setattr(f"{__name__}.DISCOVER_SHOWS", shows)

    async def titles(type: str) -> list[str]:
        found = await make_provider(FakeTMDb()).search_candidates(
            make_analysis(), choosing(film_types=[type])
        )
        return [c.title for c in found if c.kind == "tv" and not c.from_llm]

    assert await titles("series") == [
        "Cartoon",
        "Korean comedy",
        "Drama with a wrong genre",
    ]
    assert await titles("tv_show") == ["Talk show"]
    assert await titles("anime") == ["Anime"]
    assert await titles("kdrama") == ["K-drama"]
    assert await titles("documentary") == ["Documentary"]


async def test_turkish_search_asks_for_the_language_and_fewer_votes() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(
        make_analysis(), choosing(film_types=["movie"], film_origins=["turkish"])
    )

    assert set(tmdb.params("/discover/movie", "with_original_language")) == {"tr"}
    assert set(tmdb.params("/discover/movie", "vote_count.gte")) == {"20"}
    assert "/discover/tv" not in tmdb.paths


async def test_filtered_search_ends_without_the_mood_genres() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(
        make_analysis(), choosing(film_types=["anime", "movie"], anime_kinds=["tv"])
    )

    # The user's choice stays: animation (16) is in every anime search.
    assert tmdb.params("/discover/tv", "with_genres") == ["16,35,18", "16,35", "16"]
    assert tmdb.params("/discover/movie", "with_genres") == ["35,18", "35", None]


async def test_search_widens_when_the_user_has_seen_most_titles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(MIN_GENRE_RESULTS)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS, ["movie-100"])

    assert tmdb.params("/discover/movie", "with_genres") == ["35,18", "35"]


async def test_turkish_tv_shows_are_searched_once_with_either_genre() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(
        make_analysis(), choosing(film_types=["tv_show"], film_origins=["turkish"])
    )

    assert tmdb.params("/discover/tv", "with_genres") == ["10764|10767"]
    assert tmdb.params("/discover/tv", "vote_count.gte") == ["2"]
    assert "/discover/movie" not in tmdb.paths


async def test_next_page_is_read_when_everything_was_seen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(PAGE_SIZE)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(
        make_analysis(), ANSWERS, seen=[f"movie-{100 + i}" for i in range(PAGE_SIZE)]
    )

    # Our fake sends the same titles for every page, so it stops at the limit.
    pages = tmdb.params("/discover/movie", "page")
    assert pages == ["1", "1", *(str(p) for p in range(2, MAX_PAGE + 1))]


# --- topics ---


def about(*topics: str) -> EmotionAnalysis:
    data = ANALYSIS_DATA | {"topics": topics}
    return EmotionAnalysis.model_validate(data)


async def test_topics_are_searched_together_with_the_first_genre() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(about("new_year"), LEAVE)

    [params] = [
        p for path, p in tmdb.discovers if "with_keywords" in p and "movie" in path
    ]
    assert params["with_keywords"] == "613|252123"
    assert params["with_genres"] == "35"
    assert "27" in params["without_genres"].split(",")  # the same rules apply
    assert params["without_keywords"]


async def test_without_topics_there_is_no_keyword_search() -> None:
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    assert not [p for _, p in tmdb.discovers if "with_keywords" in p]


async def test_topic_titles_come_before_genre_titles_but_do_not_fill_the_list() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        by_topic = "with_keywords" in request.url.params
        if request.url.path != "/3/discover/movie":
            return httpx.Response(200, json={"results": []})
        name, start = ("Topic", 100) if by_topic else ("Genre", 200)
        found = [movie(start + n, f"{name} {n}", 2000) for n in range(20)]
        return httpx.Response(200, json={"results": found})

    http = create_http_client("fake-token", transport=httpx.MockTransport(handler))
    found = await FilmProvider(TMDbClient(http)).search_candidates(
        about("family"), ANSWERS
    )

    names = [c.title.split()[0] for c in found]
    topic = ["Topic"] * MAX_TOPIC_RESULTS
    assert names == topic + ["Genre"] * (MAX_CANDIDATES - MAX_TOPIC_RESULTS)


def test_every_topic_has_keywords() -> None:
    assert set(TOPIC_KEYWORD_IDS) == set(Topic)
