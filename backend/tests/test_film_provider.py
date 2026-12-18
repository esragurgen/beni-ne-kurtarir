from typing import Any

import httpx
import pytest

from app.providers.base import ContentProvider
from app.providers.film import MAX_CANDIDATES, MIN_GENRE_RESULTS, FilmProvider
from app.providers.tmdb import TMDbClient, create_http_client
from app.schemas.analysis import EmotionAnalysis
from tests.fakes import ANALYSIS_DATA, make_analysis

pytestmark = pytest.mark.anyio


def movie(id: int, title: str, year: int) -> dict[str, Any]:
    return {
        "id": id,
        "title": title,
        "original_title": title,
        "release_date": f"{year}-01-01",
    }


def show(id: int, name: str, year: int) -> dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "original_name": name,
        "first_air_date": f"{year}-01-01",
    }


# What our fake TMDb knows. ANALYSIS_DATA suggests Paddington 2, Ted Lasso and Amélie.
SEARCH = {
    "Paddington 2": [movie(346648, "Paddington 2", 2017)],
    "Ted Lasso": [show(97546, "Ted Lasso", 2020)],
    "Amélie": [movie(194, "Amélie", 2001)],
}
DISCOVER_MOVIES = [movie(1, "Movie A", 2010), movie(194, "Amélie", 2001)]
DISCOVER_SHOWS = [show(2, "Show B", 2015)]


class FakeTMDb:
    """Answers TMDb requests from the data above and records the paths asked."""

    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()  # paths that answer 500
        self.paths: list[str] = []
        self.genre_queries: list[tuple[str, str]] = []  # (path, with_genres)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/3")
        self.paths.append(path)
        if path.startswith("/discover/"):
            self.genre_queries.append((path, request.url.params["with_genres"]))
        query = request.url.params.get("query", "")
        if path in self.failing or query in self.failing:
            return httpx.Response(500)
        if path.startswith("/search/"):
            return httpx.Response(200, json={"results": SEARCH.get(query, [])})
        if path == "/discover/movie":
            return httpx.Response(200, json={"results": DISCOVER_MOVIES})
        return httpx.Response(200, json={"results": DISCOVER_SHOWS})


def make_provider(tmdb: FakeTMDb) -> FilmProvider:
    http = create_http_client("fake-token", transport=httpx.MockTransport(tmdb))
    return FilmProvider(TMDbClient(http))


def analysis_with(**film: Any) -> EmotionAnalysis:
    return EmotionAnalysis.model_validate(
        ANALYSIS_DATA | {"film": ANALYSIS_DATA["film"] | film}
    )


def test_film_provider_is_a_content_provider() -> None:
    provider: ContentProvider = make_provider(FakeTMDb())  # checked by mypy
    assert provider is not None


async def test_verified_suggestions_come_first_then_genre_titles() -> None:
    candidates = await make_provider(FakeTMDb()).search_candidates(make_analysis())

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

    candidates = await make_provider(FakeTMDb()).search_candidates(analysis)

    assert [c.title for c in candidates if c.from_llm] == ["Ted Lasso"]


async def test_tv_discover_is_skipped_when_genres_have_no_tv_id() -> None:
    tmdb = FakeTMDb()
    analysis = analysis_with(genres=["horror", "romance"])  # movie-only genres

    await make_provider(tmdb).search_candidates(analysis)

    assert "/discover/tv" not in tmdb.paths
    assert "/discover/movie" in tmdb.paths


async def test_list_is_cut_at_max_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(20)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)

    candidates = await make_provider(FakeTMDb()).search_candidates(make_analysis())

    assert len(candidates) == MAX_CANDIDATES


async def test_failed_requests_are_skipped(caplog: pytest.LogCaptureFixture) -> None:
    tmdb = FakeTMDb(failing={"Ted Lasso", "/discover/tv"})

    candidates = await make_provider(tmdb).search_candidates(make_analysis())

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

    assert await provider.search_candidates(make_analysis()) == []


async def test_few_genre_results_add_first_genre_alone() -> None:
    tmdb = FakeTMDb()  # discover answers fewer than MIN_GENRE_RESULTS titles

    await make_provider(tmdb).search_candidates(make_analysis())  # comedy, drama

    movie_queries = [g for path, g in tmdb.genre_queries if path == "/discover/movie"]
    assert movie_queries == ["35,18", "35"]


async def test_enough_genre_results_need_no_second_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [movie(100 + i, f"Movie {i}", 2000) for i in range(MIN_GENRE_RESULTS)]
    monkeypatch.setattr(f"{__name__}.DISCOVER_MOVIES", many)
    tmdb = FakeTMDb()

    await make_provider(tmdb).search_candidates(make_analysis())

    movie_queries = [g for path, g in tmdb.genre_queries if path == "/discover/movie"]
    assert movie_queries == ["35,18"]
