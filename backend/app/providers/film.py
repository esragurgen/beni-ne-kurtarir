import asyncio
import logging
from collections.abc import Awaitable, Collection, Iterable
from itertools import chain, zip_longest

from app.providers.tmdb import (
    FILM_GENRE_IDS,
    THEME_KEYWORD_IDS,
    TMDbClient,
    TMDbError,
)
from app.rules.film import FilmRules, film_rules
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import (
    EmotionAnalysis,
    FilmGenre,
    TitleKind,
    TitleSuggestion,
)
from app.schemas.answers import UserAnswers
from app.schemas.candidate import FilmCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 10

# When fewer titles have all the genres, also search the most important genre alone.
MIN_GENRE_RESULTS = 5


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
        """Return verified LLM suggestions first, then titles found by genre.

        Every candidate follows the rules for this user (see app.rules.film).
        All TMDb requests run at the same time. A failed request is skipped,
        so one TMDb problem never fails the whole list.
        """
        rules = film_rules(analysis, answers)
        suggestions = [
            _skip_errors(self._verify(t, rules))
            for t in analysis.film.titles
            if rules.movies_allowed or t.kind is TitleKind.TV
        ]
        found, movies, shows = await asyncio.gather(
            asyncio.gather(*suggestions),
            self._discover(rules, TitleKind.MOVIE),
            self._discover(rules, TitleKind.TV),
        )

        verified = [candidate for candidate in found if candidate is not None]
        # Alternate movies and shows so one kind does not fill the whole list.
        by_genre = [c for c in chain(*zip_longest(movies or [], shows or [])) if c]
        # TMDb already leaves out excluded genres when discovering, but the
        # LLM's suggestions are only checked here.
        banned = {
            kind: set(_tmdb_ids(rules.excluded_genres, kind)) for kind in TitleKind
        }
        allowed = [
            c
            for c in verified + by_genre
            if c.key not in seen and not banned[c.kind] & set(c.genre_ids)
        ]
        return _unique(allowed)[:MAX_CANDIDATES]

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

    async def _discover(
        self, rules: FilmRules, kind: TitleKind
    ) -> list[FilmCandidate] | None:
        """Find titles of one kind by genre; None if the rules or TMDb allow none."""
        if kind is TitleKind.MOVIE and not rules.movies_allowed:
            return None
        genre_ids = _tmdb_ids(rules.genres, kind)
        if not genre_ids:  # e.g. only movie genres such as romance
            return None
        return await _skip_errors(self._by_genre(genre_ids, kind, rules))

    async def _by_genre(
        self, genre_ids: list[int], kind: TitleKind, rules: FilmRules
    ) -> list[FilmCandidate]:
        """Titles with all the genres; topped up with the first genre if too few."""
        # Sorted, so the same rules always make the same URL.
        without_genres = sorted(_tmdb_ids(rules.excluded_genres, kind))
        without_keywords = sorted(_keyword_ids(rules.excluded_themes))

        def discover(ids: list[int]) -> Awaitable[list[FilmCandidate]]:
            return self._tmdb.discover(
                ids,
                kind,
                without_genre_ids=without_genres,
                without_keyword_ids=without_keywords,
                max_runtime=_max_runtime(rules, kind),
            )

        found = await discover(genre_ids)
        if len(found) < MIN_GENRE_RESULTS and len(genre_ids) > 1:
            found += await discover(genre_ids[:1])
        return found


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
