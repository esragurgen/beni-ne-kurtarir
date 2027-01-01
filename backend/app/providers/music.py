import asyncio
import logging
import math
import random
from collections.abc import Collection, Sequence
from itertools import chain, zip_longest

from app.providers.deezer import DeezerClient, DeezerError
from app.providers.lrclib import LrclibClient, LrclibError
from app.rules.music import music_moods, suggested_songs
from app.schemas.analysis import EmotionAnalysis, MusicMood, SongSuggestion
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate, MusicCandidate

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 10

# Most suggested songs whose lyrics are read; only two of them are shown.
MAX_SUGGESTED = 6
MAX_LYRICS_LENGTH = 5000

# Longest time to read lyrics for one answer. The lyrics are read one by one.
LYRICS_TIMEOUT_SECONDS = 5

# Most suggestions are among the most played songs of a playlist. Measured inside
# each playlist: Turkish songs have lower ranks on Deezer than foreign ones.
POPULAR_PART = 1 / 3
POPULAR_CHANCE = 0.8


class MusicProvider:
    """ContentProvider for songs: LLM suggestions and hand-picked Deezer playlists."""

    # Deezer's terms forbid giving its content to an LLM.
    llm_selects = False

    def __init__(
        self,
        deezer: DeezerClient,
        lrclib: LrclibClient,
        rng: random.Random | None = None,
    ) -> None:
        self._deezer = deezer
        self._lrclib = lrclib
        self._rng = rng or random.Random()

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> list[MusicCandidate]:
        """Return songs the LLM suggested, with lyrics, then songs from playlists.

        The caller must check the lyrics before it shows a suggested song.
        """
        suggested, from_playlists = await asyncio.gather(
            self._suggested(analysis, answers, seen),
            self._from_playlists(analysis, answers, seen),
        )
        return suggested + from_playlists

    async def _from_playlists(
        self, analysis: EmotionAnalysis, answers: UserAnswers, seen: Collection[str]
    ) -> list[MusicCandidate]:
        """Mostly well-known songs for the user's moods, one per artist.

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

    async def _suggested(
        self, analysis: EmotionAnalysis, answers: UserAnswers, seen: Collection[str]
    ) -> list[MusicCandidate]:
        """Suggested songs that Deezer and LRCLIB have, in a random order."""
        suggestions = suggested_songs(analysis, answers, self._rng)
        found = await asyncio.gather(*(self._find(song) for song in suggestions))
        songs: list[MusicCandidate] = []
        try:
            async with asyncio.timeout(LYRICS_TIMEOUT_SECONDS):
                for suggestion, song in zip(suggestions, found, strict=True):
                    if song is None or song.key in seen:
                        continue
                    lyrics = await self._lrclib.lyrics(
                        suggestion.artist, suggestion.title
                    )
                    if lyrics:
                        text = lyrics[:MAX_LYRICS_LENGTH]
                        songs.append(song.model_copy(update={"lyrics": text}))
                    if len(songs) == MAX_SUGGESTED:
                        break
        except (LrclibError, TimeoutError) as error:
            # What was read so far is enough.
            logger.warning("Lyrics request skipped: %r", error)
        return songs

    async def _find(self, song: SongSuggestion) -> MusicCandidate | None:
        try:
            return await self._deezer.find(song.artist, song.title)
        except DeezerError as error:
            logger.warning("Deezer request skipped: %s", error)
            return None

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
