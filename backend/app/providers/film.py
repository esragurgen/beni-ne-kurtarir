import asyncio
import logging
from collections.abc import Awaitable, Collection, Iterable, Sequence
from itertools import chain, zip_longest

from app.providers.tmdb import (
    DEFAULT_QUALITY,
    FILM_GENRE_IDS,
    NOT_TV_SHOW_GENRE_IDS,
    PAGE_SIZE,
    THEME_KEYWORD_IDS,
    TOPIC_KEYWORD_IDS,
    TV_SHOW_GENRE_IDS,
    TYPE_GENRE_IDS,
    TYPE_LANGUAGES,
    Quality,
    TMDbClient,
    TMDbError,
)
from app.rules.film import FilmRules, FilmSearch, film_rules
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import (
    EmotionAnalysis,
    FilmGenre,
    TitleKind,
    TitleSuggestion,
    Topic,
)
from app.schemas.answers import FilmType, Origin, UserAnswers
from app.schemas.candidate import AnyCandidate, FilmCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 16  # the LLM chooses from these

# When a search finds fewer new titles, it is repeated with fewer genres.
MIN_GENRE_RESULTS = 5

# Titles about the user's topics. The rest of the list is left for the genres, because
# a topic says nothing about the mood.
MAX_TOPIC_RESULTS = 4

# Last page to read when the user has already seen the titles before it.
MAX_PAGE = 5

TURKISH = "tr"  # TMDb language code

# Few people vote for these on TMDb, so the default would leave almost nothing.
TURKISH_QUALITY = Quality(min_votes=20, min_rating=6.5)
TURKISH_DOCUMENTARY_QUALITY = Quality(min_votes=5, min_rating=6)
TURKISH_TV_SHOW_QUALITY = Quality(min_votes=2, min_rating=6)
TV_SHOW_QUALITY = Quality(min_votes=50, min_rating=6.5)
SPECIAL_TYPE_QUALITY = Quality(min_votes=200, min_rating=7)
TOPIC_QUALITY = Quality(min_votes=300, min_rating=6.3)


class FilmProvider:
    """ContentProvider for movies and TV shows, backed by TMDb."""

    llm_selects = True

    def __init__(self, tmdb: TMDbClient) -> None:
        self._tmdb = tmdb

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> list[FilmCandidate]:
        """Return verified LLM suggestions first, then titles by topic and by genre.

        Every candidate follows the rules for this user (see app.rules.film).
        All TMDb requests run at the same time. A failed request is skipped,
        so one TMDb problem never fails the whole list.
        """
        rules = film_rules(analysis, answers)
        suggestions = [
            _skip_errors(self._verify(t, rules))
            for t in analysis.film.titles
            if t.kind in rules.kinds
        ]
        topics = analysis.topics
        found, about_topics, discovered = await asyncio.gather(
            asyncio.gather(*suggestions),
            asyncio.gather(
                *(self._discover_topics(s, rules, topics) for s in rules.searches)
            ),
            asyncio.gather(*(self._discover(s, rules, seen) for s in rules.searches)),
        )

        verified = [candidate for candidate in found if candidate is not None]
        # Searches take turns so one of the user's choices does not fill the list.
        by_topic = [c for c in chain(*zip_longest(*about_topics)) if c]
        by_topic = [c for c in by_topic if c.key not in seen][:MAX_TOPIC_RESULTS]
        by_genre = [c for c in chain(*zip_longest(*discovered)) if c]
        # Discovered titles already follow the rules, but the LLM's suggestions
        # are only checked here.
        banned = {
            kind: set(_tmdb_ids(rules.excluded_genres, kind)) for kind in TitleKind
        }
        allowed = [
            c
            for c in verified + by_topic + by_genre
            if c.key not in seen
            and not banned[c.kind] & set(c.genre_ids)
            and any(_fits(c, search) for search in rules.searches)
        ]
        return _unique(allowed)[:MAX_CANDIDATES]

    async def complete(self, chosen: Sequence[AnyCandidate]) -> Sequence[AnyCandidate]:
        return chosen  # the candidates already have everything

    async def _verify(
        self, suggestion: TitleSuggestion, rules: FilmRules
    ) -> FilmCandidate | None:
        """Find an LLM suggestion on TMDb and check what search results lack.

        Returns None if the title does not exist, has a sensitive keyword or
        is too long. If the check fails, TMDbError drops the title too:
        a title we cannot check is not suggested.
        """
        candidate = await self._tmdb.search_title(
            suggestion.title, suggestion.year, suggestion.kind
        )
        if candidate is None:
            return None
        details = await self._tmdb.title_details(candidate.tmdb_id, candidate.kind)
        if details.keyword_ids & _keyword_ids(rules.excluded_themes):
            return None
        limit = _max_runtime(rules, candidate.kind)
        if limit is not None and (details.runtime or 0) > limit:  # unknown: kept
            return None
        return candidate

    async def _discover_topics(
        self, search: FilmSearch, rules: FilmRules, topics: Sequence[Topic]
    ) -> list[FilmCandidate]:
        """Find titles about the user's topics that also have the first genre."""
        keyword_ids = [i for topic in topics for i in TOPIC_KEYWORD_IDS[topic]]
        steps = _genre_steps(search, rules)
        if not keyword_ids or not steps or search.type is FilmType.TV_SHOW:
            return []  # talk shows and contests have no such keywords
        # The second step has only the first genre; with more, little is left.
        titles = await _skip_errors(
            self._tmdb.discover(
                steps[min(1, len(steps) - 1)],
                search.kind,
                without_genre_ids=_without_genres(search, rules),
                with_keyword_ids=keyword_ids,
                without_keyword_ids=sorted(_keyword_ids(rules.excluded_themes)),
                max_runtime=_max_runtime(rules, search.kind),
                original_language=_language(search),
                quality=min(_quality(search), TOPIC_QUALITY),
            )
        )
        return [c for c in titles or [] if _fits(c, search)]

    async def _discover(
        self, search: FilmSearch, rules: FilmRules, seen: Collection[str]
    ) -> list[FilmCandidate]:
        """Find new titles for one search.

        If there are too few, continue with fewer genres, then with more pages.
        """
        found: list[FilmCandidate] = []
        steps = _genre_steps(search, rules)
        requests = [(genre_ids, 1) for genre_ids in steps]
        requests += [(steps[-1], page) for page in range(2, MAX_PAGE + 1) if steps]
        for genre_ids, page in requests:
            titles = await _skip_errors(
                self._tmdb.discover(
                    genre_ids,
                    search.kind,
                    without_genre_ids=_without_genres(search, rules),
                    without_keyword_ids=sorted(_keyword_ids(rules.excluded_themes)),
                    max_runtime=_max_runtime(rules, search.kind),
                    original_language=_language(search),
                    any_genre=search.type is FilmType.TV_SHOW,
                    page=page,
                    quality=_quality(search),
                )
            )
            if titles is None:
                break
            found += [c for c in titles if c.key not in seen and _fits(c, search)]
            found = _unique(found)
            is_last_page = genre_ids == steps[-1] and len(titles) < PAGE_SIZE
            if len(found) >= MIN_GENRE_RESULTS or is_last_page:
                break
        return found


def _without_genres(search: FilmSearch, rules: FilmRules) -> list[int]:
    """TMDb ids to leave out, sorted so the same rules always make the same URL."""
    without = set(_tmdb_ids(rules.excluded_genres, search.kind))
    if search.type in (FilmType.MOVIE, FilmType.SERIES):
        without.add(TYPE_GENRE_IDS[FilmType.DOCUMENTARY])
    if search.type is FilmType.TV_SHOW:
        without.update(NOT_TV_SHOW_GENRE_IDS)
    return sorted(without)


def _fits(candidate: FilmCandidate, search: FilmSearch) -> bool:
    origin = (
        Origin.TURKISH if candidate.original_language == TURKISH else Origin.FOREIGN
    )
    return (
        candidate.kind is search.kind
        and search.type in (None, candidate.type)
        and search.origin in (None, origin)
    )


def _genre_steps(search: FilmSearch, rules: FilmRules) -> list[list[int]]:
    """Genre ids to try in turn: all of them, the first one, then none.

    "None" is only for a filtered search: there the user's choice still says
    what to look for. The genre that defines the type is in every step.
    """
    if search.type is FilmType.TV_SHOW:
        # Few titles, and TMDb cannot mix "one of" with "all of": the LLM looks at
        # the mood when it chooses.
        return [TV_SHOW_GENRE_IDS]
    genre_ids = _tmdb_ids(rules.genres, search.kind)
    if search.type is None and search.origin is None:
        steps = [genre_ids, genre_ids[:1]] if genre_ids else []
    else:
        type_ids = [i for t, i in TYPE_GENRE_IDS.items() if t is search.type]
        documentary = TYPE_GENRE_IDS[FilmType.DOCUMENTARY]
        genre_ids = [i for i in genre_ids if i not in (documentary, *type_ids)]
        steps = [type_ids + genre_ids, type_ids + genre_ids[:1], type_ids]
    return [step for i, step in enumerate(steps) if step not in steps[:i]]


def _language(search: FilmSearch) -> str | None:
    """The original language to ask TMDb for.

    TMDb cannot leave a language out, so foreign titles are only checked by _fits.
    """
    if search.origin is Origin.TURKISH:
        return TURKISH
    return TYPE_LANGUAGES.get(search.type) if search.type else None


def _quality(search: FilmSearch) -> Quality:
    if search.origin is Origin.TURKISH:
        if search.type is FilmType.DOCUMENTARY:
            return TURKISH_DOCUMENTARY_QUALITY
        if search.type is FilmType.TV_SHOW:
            return TURKISH_TV_SHOW_QUALITY
        return TURKISH_QUALITY
    if search.type is FilmType.TV_SHOW:
        return TV_SHOW_QUALITY
    return SPECIAL_TYPE_QUALITY if search.type in TYPE_GENRE_IDS else DEFAULT_QUALITY


def _max_runtime(rules: FilmRules, kind: TitleKind) -> int | None:
    """Longest movie, or longest TV episode, in minutes; None means no limit."""
    if kind is TitleKind.MOVIE:
        return rules.max_movie_minutes
    return rules.max_episode_minutes


def _keyword_ids(themes: Iterable[SensitiveTheme]) -> set[int]:
    return {i for theme in themes for i in THEME_KEYWORD_IDS[theme]}


def _tmdb_ids(genres: Iterable[FilmGenre], kind: TitleKind) -> list[int]:
    """TMDb ids of the genres for movies or for TV, without repeats.

    The order is kept: the first id is the most important genre. Genres that
    TV does not have (e.g. romance) are skipped.
    """
    ids = (
        FILM_GENRE_IDS[genre].movie
        if kind is TitleKind.MOVIE
        else FILM_GENRE_IDS[genre].tv
        for genre in genres
    )
    return list(dict.fromkeys(i for i in ids if i is not None))


async def _skip_errors[T](request: Awaitable[T]) -> T | None:
    """Wait for a TMDb request; return None instead of raising TMDbError."""
    try:
        return await request
    except TMDbError as error:
        logger.warning("TMDb request skipped: %s", error)
        return None


def _unique(candidates: list[FilmCandidate]) -> list[FilmCandidate]:
    """Drop repeated titles, keeping the first one (and so its from_llm)."""
    seen: set[tuple[TitleKind, int]] = set()
    unique = []
    for candidate in candidates:
        key = (candidate.kind, candidate.tmdb_id)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique
