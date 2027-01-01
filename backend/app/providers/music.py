import asyncio
import logging
import math
import random
from collections.abc import Collection, Sequence
from itertools import chain, zip_longest

from app.providers.deezer import DeezerClient, DeezerError
from app.rules.music import music_moods
from app.schemas.analysis import EmotionAnalysis, MusicMood
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate, MusicCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 10

# Most suggestions are among the most played songs of a playlist. Measured inside
# each playlist: Turkish songs have lower ranks on Deezer than foreign ones.
POPULAR_PART = 1 / 3
POPULAR_CHANCE = 0.8


class MusicProvider:
    """ContentProvider for songs, backed by hand-picked Deezer playlists."""

    # Deezer's terms forbid giving its content to an LLM.
    llm_selects = False

    def __init__(self, deezer: DeezerClient, rng: random.Random | None = None) -> None:
        self._deezer = deezer
        self._rng = rng or random.Random()

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> list[MusicCandidate]:
        """Return mostly well-known songs for the user's moods, one per artist.

        Moods take turns, the most important one first. A playlist that cannot
        be read is skipped.
        """
        moods = music_moods(analysis, answers)
        playlists = await asyncio.gather(*(self._songs(mood, seen) for mood in moods))
        by_artist: dict[str, MusicCandidate] = {}
        for song in chain(*zip_longest(*playlists)):
            if song is not None:
                by_artist.setdefault(song.artist, song)
        return list(by_artist.values())[:MAX_CANDIDATES]

    async def complete(self, chosen: Sequence[AnyCandidate]) -> Sequence[AnyCandidate]:
        return chosen  # the candidates already have everything

    async def _songs(
        self, mood: MusicMood, seen: Collection[str]
    ) -> list[MusicCandidate]:
        try:
            songs = await self._deezer.tracks(mood)
        except DeezerError as error:
            logger.warning("Deezer request skipped: %s", error)
            return []
        return self._mostly_popular([song for song in songs if song.key not in seen])

    def _mostly_popular(self, songs: list[MusicCandidate]) -> list[MusicCandidate]:
        """Random order in which most of the first songs are popular ones."""
        ranked = sorted(songs, key=lambda song: song.rank, reverse=True)
        cut = math.ceil(len(ranked) * POPULAR_PART)
        popular, others = ranked[:cut], ranked[cut:]
        self._rng.shuffle(popular)
        self._rng.shuffle(others)
        ordered = []
        while popular and others:
            pool = popular if self._rng.random() < POPULAR_CHANCE else others
            ordered.append(pool.pop())
        return ordered + popular + others
