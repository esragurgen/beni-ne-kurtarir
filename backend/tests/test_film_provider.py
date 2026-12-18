from collections.abc import Sequence
from typing import Any

import httpx
import pytest

from app.providers.base import ContentProvider
from app.providers.film import MAX_CANDIDATES, MIN_GENRE_RESULTS, FilmProvider
from app.providers.tmdb import TMDbClient, create_http_client
from app.rules.film import MAX_EPISODE_MINUTES, MAX_MOVIE_MINUTES
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA, make_analysis

pytestmark = pytest.mark.anyio

# Staying for the whole evening adds no direction or time rules.
# ANALYSIS_DATA's need (comfort) still excludes crime, thriller, horror and war.
ANSWERS = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)


def movie(id: int, title: str, year: int, genres: Sequence[int] = ()) -> dict[str, Any]:
    return {
        "id": id,
        "title": title,
        "original_title": title,
        "release_date": f"{year}-01-01",
        "genre_ids": list(genres),
    }


def show(id: int, name: str, year: int, genres: Sequence[int] = ()) -> dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "original_name": name,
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

    await make_provider(tmdb).search_candidates(make_analysis(), ANSWERS)

    # comfort excludes crime (80), thriller (53), horror (27) and war (10752 / 10768)
    assert set(tmdb.params("/discover/movie", "without_genres")) == {"27,53,80,10752"}
    assert set(tmdb.params("/discover/tv", "without_genres")) == {"80,10768"}


async def test_excluded_genres_are_not_searched() -> None:
    tmdb = FakeTMDb()
    analysis = analysis_with(genres=["thriller", "comedy"])  # comfort: no thriller

    await make_provider(tmdb).search_candidates(analysis, ANSWERS)

    assert tmdb.params("/discover/movie", "with_genres") == ["35"]


async def test_suggestion_with_excluded_genre_is_dropped() -> None:
    analysis = analysis_with(
        titles=[
            {"title": "Se7en", "year": 1995, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Paddington 2", "year": 2017, "kind": "movie"},
        ]
    )

    candidates = await make_provider(FakeTMDb()).search_candidates(analysis, ANSWERS)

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
        make_analysis(), ANSWERS
    )

    assert "Dark Comedy" not in [c.title for c in candidates]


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
