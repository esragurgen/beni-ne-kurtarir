from typing import NamedTuple

import httpx
from pydantic import BaseModel, ValidationError

from app.schemas.analysis import FilmGenre, TitleKind
from app.schemas.candidate import FilmCandidate

BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

# Longest time to wait for one TMDb answer.
REQUEST_TIMEOUT_SECONDS = 10

DEFAULT_LANGUAGE = "tr-TR"

# A suggested year may be off by one (e.g. festival vs. cinema release).
YEAR_TOLERANCE = 1

# Only well-known, well-rated titles are found by genre.
DISCOVER_MIN_RATING = "7"
DISCOVER_MIN_VOTES = "500"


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


# --- TMDb answer shapes (only the fields we use) ---


class _Result(BaseModel):
    id: int
    overview: str = ""
    poster_path: str | None = None
    vote_average: float = 0
    genre_ids: list[int] = []


class _MovieResult(_Result):
    title: str
    original_title: str
    release_date: str = ""  # "YYYY-MM-DD", or "" when unknown


class _TvResult(_Result):
    name: str
    original_name: str
    first_air_date: str = ""


class _MoviePage(BaseModel):
    results: list[_MovieResult]


class _TvPage(BaseModel):
    results: list[_TvResult]


def _join(ids: list[int]) -> str:
    return ",".join(str(i) for i in ids)


def _year(date: str) -> int | None:
    return int(date[:4]) if date[:4].isdigit() else None


def _candidate(result: _MovieResult | _TvResult, from_llm: bool) -> FilmCandidate:
    if isinstance(result, _MovieResult):
        kind, title, original = TitleKind.MOVIE, result.title, result.original_title
        year = _year(result.release_date)
    else:
        kind, title, original = TitleKind.TV, result.name, result.original_name
        year = _year(result.first_air_date)
    poster = f"{IMAGE_BASE_URL}{result.poster_path}" if result.poster_path else None
    return FilmCandidate(
        tmdb_id=result.id,
        kind=kind,
        title=title,
        original_title=original,
        year=year,
        overview=result.overview,
        image_url=poster,
        rating=result.vote_average,
        genre_ids=result.genre_ids,
        from_llm=from_llm,
    )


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

    async def search_title(
        self,
        title: str,
        year: int,
        kind: TitleKind,
        language: str = DEFAULT_LANGUAGE,
    ) -> FilmCandidate | None:
        """Find a suggested title on TMDb. Returns None if it does not exist.

        The first result (TMDb sorts by relevance) whose year is close enough wins.
        """
        params = {"query": title, "language": language, "include_adult": "false"}
        for result in await self._results(f"/search/{kind}", params, kind):
            found = _year(
                result.release_date
                if isinstance(result, _MovieResult)
                else result.first_air_date
            )
            if found is not None and abs(found - year) <= YEAR_TOLERANCE:
                return _candidate(result, from_llm=True)
        return None

    async def discover(
        self,
        genre_ids: list[int],
        kind: TitleKind,
        without_genre_ids: list[int] | None = None,
        max_runtime: int | None = None,
        language: str = DEFAULT_LANGUAGE,
    ) -> list[FilmCandidate]:
        """Return popular, well-rated titles that have all of the genres.

        Titles with any of without_genre_ids are left out. max_runtime is in
        minutes; for TV it limits the length of an episode.
        """
        params = {
            "with_genres": _join(genre_ids),  # AND: all of them
            "sort_by": "popularity.desc",
            "vote_average.gte": DISCOVER_MIN_RATING,
            "vote_count.gte": DISCOVER_MIN_VOTES,
            "include_adult": "false",
            "language": language,
        }
        if without_genre_ids:
            params["without_genres"] = _join(without_genre_ids)  # any of them
        if max_runtime is not None:
            params["with_runtime.lte"] = str(max_runtime)
        results = await self._results(f"/discover/{kind}", params, kind)
        return [_candidate(result, from_llm=False) for result in results]

    async def _genres(self, path: str, language: str) -> list[Genre]:
        body = await self._get(path, params={"language": language})
        try:
            return _GenreList.model_validate_json(body).genres
        except ValidationError as error:
            raise TMDbError(f"Unexpected answer from TMDb ({path})") from error

    async def _results(
        self, path: str, params: dict[str, str], kind: TitleKind
    ) -> list[_MovieResult] | list[_TvResult]:
        body = await self._get(path, params)
        try:
            if kind is TitleKind.MOVIE:
                return _MoviePage.model_validate_json(body).results
            return _TvPage.model_validate_json(body).results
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
