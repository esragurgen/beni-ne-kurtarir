import httpx
from pydantic import BaseModel, ValidationError

BASE_URL = "https://api.themoviedb.org/3"

# Longest time to wait for one TMDb answer.
REQUEST_TIMEOUT_SECONDS = 10

DEFAULT_LANGUAGE = "tr-TR"


class TMDbError(Exception):
    """Raised when TMDb cannot return a valid answer.

    The message must never contain the access token.
    """


class Genre(BaseModel):
    """A movie or TV genre as TMDb defines it, e.g. 28 / "Aksiyon"."""

    id: int
    name: str


class _GenreList(BaseModel):
    genres: list[Genre]


def create_http_client(
    token: str, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Return an HTTP client set up for TMDb.

    Pass a transport only in tests, to answer requests without the network.
    """
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {token}"},
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    )


class TMDbClient:
    """Reads data from The Movie Database (TMDb) API."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def movie_genres(self, language: str = DEFAULT_LANGUAGE) -> list[Genre]:
        return await self._genres("/genre/movie/list", language)

    async def tv_genres(self, language: str = DEFAULT_LANGUAGE) -> list[Genre]:
        return await self._genres("/genre/tv/list", language)

    async def _genres(self, path: str, language: str) -> list[Genre]:
        body = await self._get(path, params={"language": language})
        try:
            return _GenreList.model_validate_json(body).genres
        except ValidationError as error:
            raise TMDbError(f"Unexpected answer from TMDb ({path})") from error

    async def _get(self, path: str, params: dict[str, str]) -> bytes:
        try:
            response = await self._http.get(path, params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise TMDbError(f"TMDb request failed ({status})") from error
        except httpx.HTTPError as error:  # network problems and timeouts
            raise TMDbError("Could not reach TMDb") from error
        return response.content
