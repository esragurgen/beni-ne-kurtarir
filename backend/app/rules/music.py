"""Business rules for music.

Rules live in code, not in the LLM prompt, so they always apply and can be tested.
"""

from app.schemas.analysis import EmotionAnalysis, MusicMood, Need
from app.schemas.answers import Direction, UserAnswers

# Moods that keep the user in a feeling they want to leave.
# The Turkish acoustic playlist is calm, but many of its songs are about breakups.
EXCLUDED_WHEN_LEAVING = frozenset({MusicMood.MELANCHOLIC, MusicMood.TURKISH_ACOUSTIC})

# Used when the rules remove every mood the LLM chose.
FALLBACK_MOOD: dict[Need, MusicMood] = {
    Need.COMFORT: MusicMood.ACOUSTIC,
    Need.DISTRACTION: MusicMood.FEEL_GOOD,
    Need.MOTIVATION: MusicMood.MOTIVATIONAL,
    Need.RELAXATION: MusicMood.CALM,
    Need.LAUGHTER: MusicMood.FEEL_GOOD,
    Need.CATHARSIS: MusicMood.CALM_PIANO,
    Need.CONNECTION: MusicMood.ACOUSTIC,
    Need.INSPIRATION: MusicMood.DREAMY,
}


def music_moods(analysis: EmotionAnalysis, answers: UserAnswers) -> list[MusicMood]:
    """Moods to play for this user, most important first; never empty."""
    moods = analysis.music.moods
    if answers.direction is Direction.LEAVE:
        moods = [mood for mood in moods if mood not in EXCLUDED_WHEN_LEAVING]
    return moods or [FALLBACK_MOOD[analysis.need]]
