"""Business rules for music.

Rules live in code, not in the LLM prompt, so they always apply and can be tested.
"""

from collections.abc import Collection, Sequence
from itertools import chain, zip_longest

from app.schemas.analysis import Emotion, EmotionAnalysis, Need
from app.schemas.answers import Direction, Origin, UserAnswers
from app.schemas.recommendation import LyricsTone, LyricsVerdict, SongSuggestion

GOOD_EMOTIONS = frozenset({Emotion.JOY, Emotion.EXCITEMENT, Emotion.CALM, Emotion.HOPE})


def allowed_songs(
    songs: Sequence[SongSuggestion], answers: UserAnswers
) -> list[SongSuggestion]:
    """Songs of the origins the user wants, Turkish and foreign in turns."""
    wanted: Collection[Origin] = answers.music_origins or list(Origin)
    turkish = [s for s in songs if s.turkish and Origin.TURKISH in wanted]
    foreign = [s for s in songs if not s.turkish and Origin.FOREIGN in wanted]
    turns = chain(*zip_longest(turkish, foreign))
    return [song for song in turns if song is not None]


def allowed_tones(
    analysis: EmotionAnalysis, answers: UserAnswers
) -> tuple[LyricsTone, ...]:
    """Lyrics that suit the user, the best first.

    Sad ones are only for people who want to stay in a bad feeling.
    """
    feels_good = (
        analysis.need is Need.CELEBRATION or analysis.primary_emotion in GOOD_EMOTIONS
    )
    if feels_good or answers.direction is Direction.LEAVE:
        return (LyricsTone.HAPPY, LyricsTone.MIXED)
    return (LyricsTone.SAD, LyricsTone.MIXED, LyricsTone.HAPPY)


def may_be_shown(
    verdict: LyricsVerdict, tones: Collection[LyricsTone], answers: UserAnswers
) -> bool:
    """Severe lyrics, for example about suicide, are left out only for leaving.

    The same rule as for films and books.
    """
    if verdict.severe and answers.direction is Direction.LEAVE:
        return False
    return verdict.tone in tones
