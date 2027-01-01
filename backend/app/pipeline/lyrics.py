import asyncio
import logging
from collections.abc import Sequence
from itertools import chain, zip_longest

from app.llm.base import LLMError, LLMProvider
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate, MusicCandidate

logger = logging.getLogger(__name__)

# Most songs of one answer that the LLM suggested; the others are from playlists.
MAX_SUGGESTED_SONGS = 2

# The user is waiting; songs from the playlists are better than a long wait.
CHECK_TIMEOUT_SECONDS = 10


async def keep_fitting_songs(
    candidates: Sequence[AnyCandidate],
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
) -> list[AnyCandidate]:
    """Put suggested songs first if their lyrics suit the user; drop the others.

    The LLM suggests songs from memory and is often wrong about their lyrics. A song
    that could not be checked is dropped too. Songs from playlists are not checked:
    Deezer's terms forbid giving its content to an LLM.
    """
    songs = [c for c in candidates if isinstance(c, MusicCandidate)]
    suggested = [song for song in songs if song.lyrics is not None]
    if not suggested:
        return list(candidates)
    fitting = await _fitting(suggested, analysis, answers, llm)
    return _mixed(fitting, [song for song in songs if song.lyrics is None])


async def _fitting(
    songs: Sequence[MusicCandidate],
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
) -> list[MusicCandidate]:
    lyrics = [song.lyrics or "" for song in songs]
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            result = await llm.check_lyrics(analysis, answers, lyrics)
    except (LLMError, TimeoutError) as error:
        logger.warning("Lyrics check failed, using the playlists: %r", error)
        return []
    # A song with two different verdicts is not safe to show.
    good = {verdict.number for verdict in result.verdicts if verdict.fits}
    bad = {verdict.number for verdict in result.verdicts if not verdict.fits}
    return [song for n, song in enumerate(songs, start=1) if n in good - bad]


def _mixed(
    suggested: Sequence[MusicCandidate], others: Sequence[MusicCandidate]
) -> list[AnyCandidate]:
    """Suggested songs and playlist songs in turns, one song per artist.

    The remaining suggested songs come last, in case the playlists are not enough.
    """
    first, rest = suggested[:MAX_SUGGESTED_SONGS], suggested[MAX_SUGGESTED_SONGS:]
    by_artist: dict[str, AnyCandidate] = {}
    for song in [*chain(*zip_longest(first, others)), *rest]:
        if song is not None:
            by_artist.setdefault(song.artist, song)
    return list(by_artist.values())
