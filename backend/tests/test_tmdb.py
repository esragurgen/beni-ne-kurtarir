import json
from collections.abc import Callable

import httpx
import pytest

from app.providers.tmdb import (
    FILM_GENRE_IDS,
    THEME_KEYWORD_IDS,
    Genre,
    Keyword,
    TitleDetails,
    TMDbClient,
    TMDbError,
    create_http_client,
)
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import FilmGenre, TitleKind

pytestmark = pytest.mark.anyio

TOKEN = "fake-token"
GENRES = {"genres": [{"id": 28, "name": "Aksiyon"}, {"id": 35, "name": "Komedi"}]}

Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler) -> TMDbClient:
    """Return a TMDb client whose requests are answered by the handler."""
    http = create_http_client(TOKEN, transport=httpx.MockTransport(handler))
    return TMDbClient(http)


def answer_with(body: object, status: int = 200) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return handler


async def test_movie_genres_are_returned() -> None:
    client = make_client(answer_with(GENRES))

    genres = await client.movie_genres()

    assert genres == [Genre(id=28, name="Aksiyon"), Genre(id=35, name="Komedi")]


@pytest.mark.parametrize(
    ("method", "path"),
    [("movie_genres", "/3/genre/movie/list"), ("tv_genres", "/3/genre/tv/list")],
)
async def test_request_has_path_language_and_token(method: str, path: str) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=GENRES)

    client = make_client(handler)
    await getattr(client, method)()

    request = requests[0]
    assert request.url.host == "api.themoviedb.org"
    assert request.url.path == path
    assert request.url.params["language"] == "tr-TR"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"


async def test_language_can_be_changed() -> None:
    languages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        languages.append(request.url.params["language"])
        return httpx.Response(200, json=GENRES)

    await make_client(handler).movie_genres(language="en-US")

    assert languages == ["en-US"]


async def test_http_error_raises_tmdb_error() -> None:
    client = make_client(answer_with({"status_message": "Invalid token"}, status=401))

    with pytest.raises(TMDbError) as exc_info:
        await client.movie_genres()

    assert "401" in str(exc_info.value)
    assert TOKEN not in str(exc_info.value)


async def test_network_error_raises_tmdb_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(TMDbError):
        await make_client(handler).movie_genres()


@pytest.mark.parametrize(
    "content",
    [b"not json", json.dumps({"genres": [{"id": "not a number"}]}).encode()],
    ids=["not_json", "wrong_shape"],
)
async def test_unexpected_answer_raises_tmdb_error(content: bytes) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=content)

    with pytest.raises(TMDbError):
        await make_client(handler).movie_genres()


def test_every_film_genre_has_tmdb_ids() -> None:
    assert set(FILM_GENRE_IDS) == set(FilmGenre)


# --- search_title and discover ---

MOVIE = {
    "id": 194,
    "title": "Amelie",
    "original_title": "Le Fabuleux Destin d'Amélie Poulain",
    "release_date": "2001-04-25",
    "overview": "Paris'te utangaç bir garson...",
    "poster_path": "/amelie.jpg",
    "vote_average": 7.9,
}
SHOW = {
    "id": 97546,
    "name": "Ted Lasso",
    "original_name": "Ted Lasso",
    "first_air_date": "2020-08-14",
    "vote_average": 8.4,
}


def results(*items: dict[str, object]) -> Handler:
    return answer_with({"results": list(items)})


async def test_search_title_returns_candidate() -> None:
    client = make_client(results(MOVIE))

    found = await client.search_title("Amelie", 2001, TitleKind.MOVIE)

    assert found is not None
    assert found.tmdb_id == 194
    assert found.title == "Amelie"
    assert found.year == 2001
    assert found.image_url == "https://image.tmdb.org/t/p/w500/amelie.jpg"
    assert found.from_llm is True


async def test_search_title_reads_tv_fields() -> None:
    found = await make_client(results(SHOW)).search_title(
        "Ted Lasso", 2020, TitleKind.TV
    )

    assert found is not None
    assert found.kind is TitleKind.TV
    assert found.original_title == "Ted Lasso"
    assert found.image_url is None  # no poster_path


async def test_search_title_sends_query_to_right_path() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": []})

    await make_client(handler).search_title("Ted Lasso", 2020, TitleKind.TV)

    assert requests[0].url.path == "/3/search/tv"
    assert requests[0].url.params["query"] == "Ted Lasso"


@pytest.mark.parametrize(("year", "found"), [(2000, True), (2002, True), (2003, False)])
async def test_search_title_allows_one_year_difference(year: int, found: bool) -> None:
    result = await make_client(results(MOVIE)).search_title(
        "Amelie", year, TitleKind.MOVIE
    )

    assert (result is not None) is found


async def test_search_title_skips_results_with_other_years() -> None:
    remake = MOVIE | {"id": 1, "release_date": "2019-01-01"}
    unknown_date = MOVIE | {"id": 2, "release_date": ""}
    client = make_client(results(remake, unknown_date, MOVIE))

    found = await client.search_title("Amelie", 2001, TitleKind.MOVIE)

    assert found is not None
    assert found.tmdb_id == 194


async def test_search_title_returns_none_when_not_found() -> None:
    client = make_client(results())

    assert await client.search_title("No Such Film", 2001, TitleKind.MOVIE) is None


async def test_discover_sends_genres_and_quality_filters() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": [MOVIE]})

    found = await make_client(handler).discover([35, 18], TitleKind.MOVIE)

    params = requests[0].url.params
    assert requests[0].url.path == "/3/discover/movie"
    assert params["with_genres"] == "35,18"  # AND: both genres
    assert params["vote_average.gte"] == "7"
    assert params["vote_count.gte"] == "500"
    assert [c.tmdb_id for c in found] == [194]
    assert found[0].from_llm is False


async def test_discover_sends_no_exclusions_or_runtime_by_default() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": []})

    await make_client(handler).discover([35], TitleKind.MOVIE)

    assert "without_genres" not in requests[0].url.params
    assert "without_keywords" not in requests[0].url.params
    assert "with_runtime.lte" not in requests[0].url.params


async def test_discover_sends_excluded_genres_and_max_runtime() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": []})

    await make_client(handler).discover(
        [35], TitleKind.TV, without_genre_ids=[80, 10768], max_runtime=60
    )

    params = requests[0].url.params
    assert params["without_genres"] == "80,10768"  # any of them is left out
    assert params["with_runtime.lte"] == "60"


async def test_genre_ids_are_read() -> None:
    client = make_client(results(MOVIE | {"genre_ids": [35, 10749]}))

    found = await client.search_title("Amelie", 2001, TitleKind.MOVIE)

    assert found is not None
    assert found.genre_ids == [35, 10749]


async def test_missing_genre_ids_mean_no_genres() -> None:
    found = await make_client(results(MOVIE)).search_title(
        "Amelie", 2001, TitleKind.MOVIE
    )

    assert found is not None
    assert found.genre_ids == []


async def test_unexpected_search_answer_raises_tmdb_error() -> None:
    client = make_client(answer_with({"results": [{"id": "not a number"}]}))

    with pytest.raises(TMDbError):
        await client.search_title("Amelie", 2001, TitleKind.MOVIE)


async def test_discover_sends_excluded_keywords() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"results": []})

    await make_client(handler).discover(
        [35], TitleKind.MOVIE, without_keyword_ids=[236, 9872]
    )

    assert requests[0].url.params["without_keywords"] == "236,9872"  # any of them


# --- keywords and title details ---


def test_every_sensitive_theme_has_keywords() -> None:
    assert set(THEME_KEYWORD_IDS) == set(SensitiveTheme)
    assert all(THEME_KEYWORD_IDS.values())


def test_no_keyword_belongs_to_two_themes() -> None:
    ids = [i for keywords in THEME_KEYWORD_IDS.values() for i in keywords]

    assert len(ids) == len(set(ids))


async def test_movie_details_read_keywords_and_runtime() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = {"runtime": 142, "keywords": {"keywords": [{"id": 236, "name": "x"}]}}
        return httpx.Response(200, json=body)

    details = await make_client(handler).title_details(13, TitleKind.MOVIE)

    assert details == TitleDetails(keyword_ids=frozenset({236}), runtime=142)
    assert requests[0].url.path == "/3/movie/13"
    assert requests[0].url.params["append_to_response"] == "keywords"


async def test_tv_details_read_keywords_and_shortest_episode() -> None:
    body = {
        "episode_run_time": [45, 30],
        "keywords": {"results": [{"id": 236, "name": "x"}, {"id": 9872, "name": "y"}]},
    }

    details = await make_client(answer_with(body)).title_details(79410, TitleKind.TV)

    assert details == TitleDetails(keyword_ids=frozenset({236, 9872}), runtime=30)


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        (TitleKind.MOVIE, {"runtime": 0, "keywords": {"keywords": []}}),
        (TitleKind.MOVIE, {"runtime": None, "keywords": {"keywords": []}}),
        (TitleKind.TV, {"episode_run_time": [], "keywords": {"results": []}}),
        (TitleKind.TV, {"keywords": {"results": []}}),
    ],
    ids=["movie_zero", "movie_null", "tv_empty", "tv_missing"],
)
async def test_unknown_runtime_is_none(kind: TitleKind, body: object) -> None:
    details = await make_client(answer_with(body)).title_details(1, kind)

    assert details.runtime is None


async def test_details_without_keywords_raise_tmdb_error() -> None:
    client = make_client(answer_with({"runtime": 100}))

    with pytest.raises(TMDbError):
        await client.title_details(1, TitleKind.MOVIE)


async def test_keyword_is_returned() -> None:
    client = make_client(answer_with({"id": 236, "name": "suicide"}))

    assert await client.keyword(236) == Keyword(id=236, name="suicide")


async def test_unknown_keyword_raises_tmdb_error() -> None:
    client = make_client(answer_with({"status_code": 34}, status=404))

    with pytest.raises(TMDbError) as exc_info:
        await client.keyword(999)

    assert "404" in str(exc_info.value)


async def test_title_in_another_alphabet_is_replaced_by_the_english_one() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        english = request.url.params["language"] == "en-US"
        doraemon = SHOW | {"id": 1, "name": "Doraemon" if english else "ドラえもん"}
        other = SHOW | {"name": "English name" if english else "Türkçe Şey 2: İğne"}
        return httpx.Response(200, json={"results": [doraemon, other]})

    found = await make_client(handler).discover([16], TitleKind.TV)

    assert [c.title for c in found] == ["Doraemon", "Türkçe Şey 2: İğne"]


async def test_original_title_is_kept_when_the_english_one_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["language"] == "en-US":
            return httpx.Response(500)
        return httpx.Response(200, json={"results": [SHOW | {"name": "ドラえもん"}]})

    found = await make_client(handler).discover([16], TitleKind.TV)

    assert [c.title for c in found] == ["ドラえもん"]


async def test_missing_overview_is_filled_in_from_english() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        english = request.url.params["language"] == "en-US"
        missing = SHOW | {"id": 1, "overview": "A coach." if english else ""}
        translated = SHOW | {"overview": "In English" if english else "Türkçe"}
        return httpx.Response(200, json={"results": [missing, translated]})

    found = await make_client(handler).discover([35], TitleKind.TV)

    assert [(c.overview, c.overview_in_english) for c in found] == [
        ("A coach.", True),
        ("Türkçe", False),
    ]
