from typing import NamedTuple

import httpx
from pydantic import BaseModel, ValidationError

from app.schemas.analysis import FilmGenre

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


class GenreIds(NamedTuple):
    """TMDb genre ids of one FilmGenre. tv is None when TV has no such genre."""

    movie: int
    tv: int | None


# Checked against the live lists with: uv run python -m scripts.try_tmdb
FILM_GENRE_IDS: dict[FilmGenre, GenreIds] = {
    FilmGenre.ACTION: GenreIds(movie=28, tv=10759),  # TV: "Action & Adventure"
    FilmGenre.ADVENTURE: GenreIds(movie=12, tv=10759),
    FilmGenre.ANIMATION: GenreIds(movie=16, tv=16),
    FilmGenre.COMEDY: GenreIds(movie=35, tv=35),
    FilmGenre.CRIME: GenreIds(movie=80, tv=80),
    FilmGenre.DOCUMENTARY: GenreIds(movie=99, tv=99),
    FilmGenre.DRAMA: GenreIds(movie=18, tv=18),
    FilmGenre.FAMILY: GenreIds(movie=10751, tv=10751),
    FilmGenre.FANTASY: GenreIds(movie=14, tv=10765),  # TV: "Sci-Fi & Fantasy"
    FilmGenre.SCIENCE_FICTION: GenreIds(movie=878, tv=10765),
    FilmGenre.MYSTERY: GenreIds(movie=9648, tv=9648),
    FilmGenre.THRILLER: GenreIds(movie=53, tv=None),
    FilmGenre.HORROR: GenreIds(movie=27, tv=None),
    FilmGenre.ROMANCE: GenreIds(movie=10749, tv=None),
    FilmGenre.HISTORY: GenreIds(movie=36, tv=None),
    FilmGenre.MUSIC: GenreIds(movie=10402, tv=None),
    FilmGenre.WAR: GenreIds(movie=10752, tv=10768),  # TV: "War & Politics"
    FilmGenre.WESTERN: GenreIds(movie=37, tv=37),
}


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
