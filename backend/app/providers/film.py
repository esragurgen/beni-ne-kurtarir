import asyncio
import logging
from collections.abc import Awaitable
from itertools import chain, zip_longest

from app.providers.tmdb import FILM_GENRE_IDS, TMDbClient, TMDbError
from app.schemas.analysis import EmotionAnalysis, TitleKind
from app.schemas.candidate import FilmCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 10

# When fewer titles have all the genres, also search the most important genre alone.
MIN_GENRE_RESULTS = 5


class FilmProvider:
    """ContentProvider for movies and TV shows, backed by TMDb."""

    def __init__(self, tmdb: TMDbClient) -> None:
        self._tmdb = tmdb

    async def search_candidates(self, analysis: EmotionAnalysis) -> list[FilmCandidate]:
        """Return verified LLM suggestions first, then titles found by genre.

        All TMDb requests run at the same time. A failed request is skipped,
        so one TMDb problem never fails the whole list.
        """
        film = analysis.film
        searches = [
            _skip_errors(self._tmdb.search_title(t.title, t.year, t.kind))
            for t in film.titles
        ]
        movie_ids = [FILM_GENRE_IDS[genre].movie for genre in film.genres]
        tv_ids = [FILM_GENRE_IDS[genre].tv for genre in film.genres]
        tv_ids_known = list(dict.fromkeys(i for i in tv_ids if i is not None))

        discover_movies = _skip_errors(self._by_genre(movie_ids, TitleKind.MOVIE))
        discover_tv = (
            _skip_errors(self._by_genre(tv_ids_known, TitleKind.TV))
            if tv_ids_known
            else _nothing()
        )

        found, movies, shows = await asyncio.gather(
            asyncio.gather(*searches), discover_movies, discover_tv
        )

        verified = [candidate for candidate in found if candidate is not None]
        # Alternate movies and shows so one kind does not fill the whole list.
        by_genre = [c for c in chain(*zip_longest(movies or [], shows or [])) if c]
        return _unique(verified + by_genre)[:MAX_CANDIDATES]

    async def _by_genre(
        self, genre_ids: list[int], kind: TitleKind
    ) -> list[FilmCandidate]:
        """Titles with all the genres; topped up with the first genre if too few."""
        found = await self._tmdb.discover(genre_ids, kind)
        if len(found) < MIN_GENRE_RESULTS and len(genre_ids) > 1:
            found += await self._tmdb.discover(genre_ids[:1], kind)
        return found


async def _skip_errors[T](request: Awaitable[T]) -> T | None:
    """Wait for a TMDb request; return None instead of raising TMDbError."""
    try:
        return await request
    except TMDbError as error:
        logger.warning("TMDb request skipped: %s", error)
        return None


async def _nothing() -> None:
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
