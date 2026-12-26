import asyncio
import logging
import random
from collections.abc import Collection
from itertools import chain, zip_longest

from app.providers.deezer import DeezerClient, DeezerError
from app.rules.music import music_moods
from app.schemas.analysis import EmotionAnalysis, MusicMood
from app.schemas.answers import UserAnswers
from app.schemas.candidate import MusicCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 10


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
        """Return random songs for the user's moods, one song per artist.

        Moods take turns, the most important one first. A playlist that cannot
        be read is skipped.
        """
        moods = music_moods(analysis, answers)
        playlists = await asyncio.gather(*(self._shuffled(mood) for mood in moods))
        by_artist: dict[str, MusicCandidate] = {}
        for song in chain(*zip_longest(*playlists)):
            if song is not None and song.key not in seen:
                by_artist.setdefault(song.artist, song)
        return list(by_artist.values())[:MAX_CANDIDATES]

    async def _shuffled(self, mood: MusicMood) -> list[MusicCandidate]:
        try:
            songs = await self._deezer.tracks(mood)
        except DeezerError as error:
            logger.warning("Deezer request skipped: %s", error)
            return []
        self._rng.shuffle(songs)
        return songs
