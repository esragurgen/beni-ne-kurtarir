import unicodedata
from typing import NamedTuple

import httpx
from pydantic import BaseModel, ValidationError

from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import FilmGenre, TitleKind, Topic
from app.schemas.answers import FilmType
from app.schemas.candidate import FilmCandidate

BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"
WEBSITE_URL = "https://www.themoviedb.org"

# Longest time to wait for one TMDb answer.
REQUEST_TIMEOUT_SECONDS = 10

DEFAULT_LANGUAGE = "tr-TR"
# For overviews that TMDb lacks in the default language, and for titles that it
# has only in another alphabet, e.g. Japanese.
FALLBACK_LANGUAGE = "en-US"

# A suggested year may be off by one (e.g. festival vs. cinema release).
YEAR_TOLERANCE = 1


# How many titles TMDb puts on one page.
PAGE_SIZE = 20


class Quality(NamedTuple):
    """How well-known and well-rated a title found by genre must be."""

    min_votes: int
    min_rating: float


DEFAULT_QUALITY = Quality(min_votes=500, min_rating=7)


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

# What makes a title a documentary, an anime or a K-drama on TMDb.
# The genre ids are the same for movies and TV.
TYPE_GENRE_IDS: dict[FilmType, int] = {
    FilmType.DOCUMENTARY: 99,
    FilmType.ANIME: 16,  # animation
    FilmType.KDRAMA: 18,  # drama
}
# A TV show has one of these genres: reality, talk. They are not moods, so the LLM
# cannot choose them.
TV_SHOW_GENRE_IDS = [10764, 10767]
# ...and none of these: drama and war (series with a wrong genre), news.
NOT_TV_SHOW_GENRE_IDS = [18, 10768, 10763]
TYPE_LANGUAGES: dict[FilmType, str] = {FilmType.ANIME: "ja", FilmType.KDRAMA: "ko"}

# TMDb keywords (shared by movies and TV) for each sensitive theme. Keywords are
# added by TMDb users, so a title may miss them. Names are checked with try_tmdb.
THEME_KEYWORD_IDS: dict[SensitiveTheme, frozenset[int]] = {
    SensitiveTheme.SUICIDE: frozenset(
        {236, 1252, 160035, 171411}  # suicide, ~ attempt, ~ note, teen ~
    ),
    SensitiveTheme.SELF_HARM: frozenset({233130, 157791}),  # self-harm, ~ mutilation
    SensitiveTheme.EATING_DISORDER: frozenset(
        {172383, 6438, 258066, 2324}  # eating disorder, anorexia (nervosa), bulimia
    ),
    SensitiveTheme.GRIEF: frozenset(
        {
            9872,  # grief
            9928,  # bereavement
            697,  # loss of loved one
            241364,  # death of a loved one
            253411,  # death of a child
            157213,  # death of mother
            10201,  # death of father
            208397,  # death of wife
            175421,  # death of husband
        }
    ),
    SensitiveTheme.TERMINAL_ILLNESS: frozenset(
        {6564, 223019, 10163}  # terminal illness, terminal cancer, cancer
    ),
    SensitiveTheme.ABUSE: frozenset(
        {
            739,  # sexual abuse
            516,  # child abuse
            264551,  # child sexual abuse
            570,  # rape
            190327,  # sexual assault
            11534,  # sexual violence
            11925,  # domestic violence
            10303,  # domestic abuse
        }
    ),
    SensitiveTheme.ADDICTION: frozenset(
        {
            6782,  # addiction
            1803,  # drug addiction
            176104,  # heroin addiction
            726,  # drug abuse
            2635,  # overdose
            7464,  # alcoholism
            33457,  # alcoholic
            161545,  # alcoholic father
        }
    ),
}


class Keyword(BaseModel):
    """A TMDb keyword, e.g. 236 / "suicide"."""

    id: int
    name: str


class TitleDetails(NamedTuple):
    """What the search results do not tell about a title."""

    keyword_ids: frozenset[int]
    runtime: int | None  # minutes; for TV the length of an episode; None if unknown


# TMDb keywords of each topic. They are broad ("new year's eve" is also in The
# Godfather Part II), so they are only searched together with a genre.
TOPIC_KEYWORD_IDS: dict[Topic, tuple[int, ...]] = {
    Topic.NEW_YEAR: (613, 252123),  # new year's eve, new year
    # new beginning, starting over, fresh start, second chance, new life,
    # self-discovery
    Topic.NEW_BEGINNING: (253309, 208476, 230574, 34004, 224472, 2796),
    Topic.SPECIAL_DAY: (33648, 286407, 1421, 13027),  # celebration, party, ...
    Topic.SUCCESS: (240, 3734, 3836),  # underdog, ambition, success
    Topic.FALLING_IN_LOVE: (13072, 1605),  # falling in love, new love
    Topic.BREAKUP: (14602, 34265, 15160, 1594),  # breakup, heartbreak, divorce, ex
    # workplace, office, workaholic, burnout, quitting a job
    Topic.WORK: (6282, 1438, 1022, 167506, 179173),
    # exam, university, college, student, graduation
    Topic.SCHOOL: (2866, 13160, 3616, 285902, 3687),
    Topic.FRIENDSHIP: (6054, 12392),  # friendship, best friend
    Topic.FAMILY: (10235, 970),  # family relationships, parent child relationship
    Topic.TRAVEL: (7312, 9935, 189092, 6876),  # road trip, travel, journey, vacation
    Topic.HOMESICKNESS: (1007, 2356, 155808),  # homesickness, immigrant, hometown
    Topic.MONEY: (156052, 198673, 12987),  # unemployment, unemployed, poverty
}


# --- TMDb answer shapes (only the fields we use) ---


class _Result(BaseModel):
    id: int
    overview: str = ""
    overview_in_english: bool = False  # set by us, not by TMDb
    poster_path: str | None = None
    vote_average: float = 0
    genre_ids: list[int] = []
    original_language: str = ""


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


class _MovieKeywords(BaseModel):
    keywords: list[Keyword]


class _TvKeywords(BaseModel):
    results: list[Keyword]  # TV uses another field name than movies


class _MovieDetails(BaseModel):
    runtime: int | None = None  # 0 or missing when unknown
    keywords: _MovieKeywords


class _TvDetails(BaseModel):
    episode_run_time: list[int] = []  # often empty
    keywords: _TvKeywords


def _join(ids: list[int]) -> str:
    return ",".join(str(i) for i in ids)


def _year(date: str) -> int | None:
    return int(date[:4]) if date[:4].isdigit() else None


def _title(result: _MovieResult | _TvResult) -> str:
    return result.title if isinstance(result, _MovieResult) else result.name


def _is_latin(text: str) -> bool:
    return all(
        unicodedata.name(char, "").startswith("LATIN")
        for char in text
        if char.isalpha()
    )


def _film_type(kind: TitleKind, genre_ids: list[int], language: str) -> FilmType:
    if TYPE_GENRE_IDS[FilmType.DOCUMENTARY] in genre_ids:
        return FilmType.DOCUMENTARY
    for type in (FilmType.ANIME, FilmType.KDRAMA):
        if type is FilmType.KDRAMA and kind is TitleKind.MOVIE:
            continue
        if TYPE_GENRE_IDS[type] in genre_ids and language == TYPE_LANGUAGES[type]:
            return type
    if kind is TitleKind.MOVIE:
        return FilmType.MOVIE
    is_show = not set(genre_ids).isdisjoint(TV_SHOW_GENRE_IDS)
    if is_show and set(genre_ids).isdisjoint(NOT_TV_SHOW_GENRE_IDS):
        return FilmType.TV_SHOW
    return FilmType.SERIES


def _candidate(result: _MovieResult | _TvResult, from_llm: bool) -> FilmCandidate:
    if isinstance(result, _MovieResult):
        kind, title, original = TitleKind.MOVIE, result.title, result.original_title
        year = _year(result.release_date)
    else:
        kind, title, original = TitleKind.TV, result.name, result.original_name
        year = _year(result.first_air_date)
    poster = f"{IMAGE_BASE_URL}{result.poster_path}" if result.poster_path else None
    return FilmCandidate(
        key=f"{kind}-{result.id}",  # movie and TV ids overlap
        tmdb_id=result.id,
        kind=kind,
        type=_film_type(kind, result.genre_ids, result.original_language),
        title=title,
        original_title=original,
        original_language=result.original_language,
        year=year,
        overview=result.overview,
        overview_in_english=result.overview_in_english,
        image_url=poster,
        url=f"{WEBSITE_URL}/{kind}/{result.id}",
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
        with_keyword_ids: list[int] | None = None,
        without_keyword_ids: list[int] | None = None,
        max_runtime: int | None = None,
        original_language: str | None = None,
        any_genre: bool = False,
        page: int = 1,
        quality: Quality = DEFAULT_QUALITY,
        language: str = DEFAULT_LANGUAGE,
    ) -> list[FilmCandidate]:
        """Return popular, well-rated titles that have all of the genres.

        With any_genre, one of the genres is enough. No genres means no filter.
        original_language is what the title was made in; language is only for the
        answer's texts.

        With with_keyword_ids, a title must have at least one of them. Titles with
        any of without_genre_ids or without_keyword_ids are left
        out. max_runtime is in minutes; for TV it limits the length of an episode.
        """
        params = {
            "page": str(page),
            "sort_by": "popularity.desc",
            "vote_average.gte": str(quality.min_rating),
            "vote_count.gte": str(quality.min_votes),
            "include_adult": "false",
            "language": language,
        }
        if genre_ids:
            separator = "|" if any_genre else ","  # OR / AND
            params["with_genres"] = separator.join(str(i) for i in genre_ids)
        if original_language is not None:
            params["with_original_language"] = original_language
        if without_genre_ids:
            params["without_genres"] = _join(without_genre_ids)  # any of them
        if with_keyword_ids:
            params["with_keywords"] = "|".join(str(i) for i in with_keyword_ids)
        if without_keyword_ids:
            params["without_keywords"] = _join(without_keyword_ids)  # any of them
        if max_runtime is not None:
            params["with_runtime.lte"] = str(max_runtime)
        results = await self._results(f"/discover/{kind}", params, kind)
        return [_candidate(result, from_llm=False) for result in results]

    async def title_details(self, tmdb_id: int, kind: TitleKind) -> TitleDetails:
        """Return the keywords and length of a title, in one request."""
        path = f"/{kind}/{tmdb_id}"
        body = await self._get(path, params={"append_to_response": "keywords"})
        try:
            if kind is TitleKind.MOVIE:
                movie = _MovieDetails.model_validate_json(body)
                keywords, runtime = movie.keywords.keywords, movie.runtime or None
            else:
                tv = _TvDetails.model_validate_json(body)
                keywords = tv.keywords.results
                runtime = min(tv.episode_run_time, default=None)
        except ValidationError as error:
            raise TMDbError(f"Unexpected answer from TMDb ({path})") from error
        return TitleDetails(frozenset(k.id for k in keywords), runtime)

    async def keyword(self, keyword_id: int) -> Keyword:
        path = f"/keyword/{keyword_id}"
        body = await self._get(path, params={})
        try:
            return Keyword.model_validate_json(body)
        except ValidationError as error:
            raise TMDbError(f"Unexpected answer from TMDb ({path})") from error

    async def _genres(self, path: str, language: str) -> list[Genre]:
        body = await self._get(path, params={"language": language})
        try:
            return _GenreList.model_validate_json(body).genres
        except ValidationError as error:
            raise TMDbError(f"Unexpected answer from TMDb ({path})") from error

    async def _results(
        self, path: str, params: dict[str, str], kind: TitleKind
    ) -> list[_MovieResult] | list[_TvResult]:
        """Read titles; missing translations are filled in from English.

        Without a translation, TMDb sends the original title and no overview.
        """
        results = await self._page(path, params, kind)
        if all(_is_latin(_title(r)) and r.overview for r in results):
            return results
        try:
            page = await self._page(
                path, params | {"language": FALLBACK_LANGUAGE}, kind
            )
        except TMDbError:
            return results  # an incomplete title is better than none
        english = {result.id: result for result in page}
        for result in results:
            translation = english.get(result.id)
            if translation is None:
                continue
            if not _is_latin(_title(result)):
                if isinstance(result, _MovieResult):
                    result.title = _title(translation)
                else:
                    result.name = _title(translation)
            if not result.overview and translation.overview:
                result.overview = translation.overview
                result.overview_in_english = True
        return results

    async def _page(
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
