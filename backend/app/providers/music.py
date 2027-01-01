import asyncio
import logging
import time
from collections.abc import Collection, Sequence

from app.llm.base import LLMError, LLMProvider
from app.providers.deezer import DeezerClient, DeezerError, song_key
from app.providers.lrclib import LrclibClient, LrclibError
from app.providers.matching import plain
from app.rules.music import allowed_songs, allowed_tones, may_be_shown
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate, MusicCandidate
from app.schemas.recommendation import LyricsVerdict, SongSuggestion

logger = logging.getLogger(__name__)

# Most songs whose lyrics are read; up to four of them are shown.
MAX_CHECKED = 10
MAX_LYRICS_LENGTH = 5000

# Seen songs the LLM is told about; older ones are only left out by code.
MAX_SEEN_IN_PROMPT = 40

# The user is waiting, so every step has its own limit.
SUGGESTION_TIMEOUT_SECONDS = 10
LYRICS_TIMEOUT_SECONDS = 7
CHECK_TIMEOUT_SECONDS = 10

# Checked songs to remember until the app restarts.
MAX_REMEMBERED = 2000

# Ask for songs once more if too few of them fit, but only if it was quick so far.
# It doubles the waiting time, so two songs are enough to stop.
MAX_ROUNDS = 2
ENOUGH_SONGS = 2
LAST_ROUND_START_SECONDS = 10


class MusicProvider:
    """ContentProvider for songs that the LLM suggests and then checks.

    The LLM often remembers the lyrics of a song wrongly, so it reads the real ones
    before a song is shown. A song that cannot be checked is left out. Deezer only
    says if a song can be played: its terms forbid giving its content to an LLM.
    """

    llm_selects = False  # the lyrics check already chose the songs

    def __init__(
        self, llm: LLMProvider, deezer: DeezerClient, lrclib: LrclibClient
    ) -> None:
        self._llm = llm
        self._deezer = deezer
        self._lrclib = lrclib
        # What the LLM said about a song, never the lyrics. It does not depend on the
        # user, so songs that were checked before need no new check.
        self._verdicts: dict[str, LyricsVerdict] = {}

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> list[MusicCandidate]:
        """Return songs whose lyrics suit the user, one per artist."""
        start = time.monotonic()
        fitting: dict[str, tuple[int, MusicCandidate]] = {}  # by artist
        tried = list(seen)
        tones = allowed_tones(analysis, answers)
        for _ in range(MAX_ROUNDS):
            suggestions = await self._suggest(analysis, answers, tried)
            found = await asyncio.gather(*(self._find(song) for song in suggestions))
            songs = _new(found, tried)
            await self._check([s for s in songs if s[1].key not in self._verdicts])
            for _, song in songs:
                verdict = self._verdicts.get(song.key)
                if verdict and may_be_shown(verdict, tones, answers):
                    rank = tones.index(verdict.tone)
                    fitting.setdefault(song.artist, (rank, song))
            tried += [song_key(song.artist, song.title) for song in suggestions]
            late = time.monotonic() - start > LAST_ROUND_START_SECONDS
            if not suggestions or len(fitting) >= ENOUGH_SONGS or late:
                break
        # sorted keeps the order of songs with the same tone.
        return [s for _, s in sorted(fitting.values(), key=lambda pair: pair[0])]

    async def _suggest(
        self, analysis: EmotionAnalysis, answers: UserAnswers, tried: Sequence[str]
    ) -> list[SongSuggestion]:
        try:
            async with asyncio.timeout(SUGGESTION_TIMEOUT_SECONDS):
                result = await self._llm.suggest_songs(
                    analysis, answers, tried[-MAX_SEEN_IN_PROMPT:]
                )
        except (LLMError, TimeoutError) as error:
            logger.warning("No song suggestions: %r", error)
            return []
        return allowed_songs(result.songs, answers)

    async def _find(
        self, song: SongSuggestion
    ) -> tuple[SongSuggestion, MusicCandidate] | None:
        try:
            candidate = await self._deezer.find(song.artist, song.title)
        except DeezerError as error:
            logger.warning("Deezer request skipped: %s", error)
            return None
        return (song, candidate) if candidate else None

    async def _with_lyrics(
        self, songs: Sequence[tuple[SongSuggestion, MusicCandidate]]
    ) -> list[tuple[MusicCandidate, str]]:
        """The first songs that LRCLIB has, with their lyrics."""
        result: list[tuple[MusicCandidate, str]] = []
        try:
            async with asyncio.timeout(LYRICS_TIMEOUT_SECONDS):
                for suggestion, candidate in songs:
                    lyrics = await self._lrclib.lyrics(
                        suggestion.artist, suggestion.title
                    )
                    if lyrics:
                        result.append((candidate, lyrics[:MAX_LYRICS_LENGTH]))
                    if len(result) == MAX_CHECKED:
                        break
        except (LrclibError, TimeoutError) as error:
            # What was read so far is enough.
            logger.warning("Lyrics request skipped: %r", error)
        return result

    async def _check(
        self, songs: Sequence[tuple[SongSuggestion, MusicCandidate]]
    ) -> None:
        """Read the lyrics of the songs and remember the verdicts."""
        checked = await self._with_lyrics(songs)
        if not checked:
            return
        try:
            async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
                result = await self._llm.check_lyrics([text for _, text in checked])
        except (LLMError, TimeoutError) as error:
            logger.warning("Lyrics check failed: %r", error)
            return
        for number, (song, _) in enumerate(checked, start=1):
            verdicts = [v for v in result.verdicts if v.number == number]
            if len(verdicts) == 1:  # none or two different ones: not safe to show
                self._verdicts[song.key] = verdicts[0]
        while len(self._verdicts) > MAX_REMEMBERED:
            del self._verdicts[next(iter(self._verdicts))]  # the oldest one

    async def complete(self, chosen: Sequence[AnyCandidate]) -> Sequence[AnyCandidate]:
        return chosen  # the candidates already have everything


def _new(
    found: Sequence[tuple[SongSuggestion, MusicCandidate] | None], tried: Sequence[str]
) -> list[tuple[SongSuggestion, MusicCandidate]]:
    """Songs that were not shown or checked before, one per artist.

    The LLM may write a song a little differently, so names are compared plainly.
    """
    tried_names = {plain(key) for key in tried}
    by_artist: dict[str, tuple[SongSuggestion, MusicCandidate]] = {}
    for pair in found:
        if pair is not None and plain(pair[1].key) not in tried_names:
            by_artist.setdefault(pair[1].artist, pair)
    return list(by_artist.values())
