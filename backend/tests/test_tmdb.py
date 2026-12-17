import json
from collections.abc import Callable

import httpx
import pytest

from app.providers.tmdb import (
    FILM_GENRE_IDS,
    Genre,
    TMDbClient,
    TMDbError,
    create_http_client,
)
from app.schemas.analysis import FilmGenre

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
