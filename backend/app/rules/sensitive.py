"""Which sensitive themes must be kept away from this user.

Themes are the same for every content category; each provider maps them to
its own tags (e.g. TMDb keywords).
"""

from enum import StrEnum

from app.schemas.analysis import EmotionAnalysis, Need
from app.schemas.answers import Direction, UserAnswers


class SensitiveTheme(StrEnum):
    SUICIDE = "suicide"
    SELF_HARM = "self_harm"
    EATING_DISORDER = "eating_disorder"
    GRIEF = "grief"  # death of a loved one
    TERMINAL_ILLNESS = "terminal_illness"
    ABUSE = "abuse"  # sexual abuse, domestic violence, child abuse
    ADDICTION = "addiction"


# Never suggested: users may feel worse than risk_flag shows.
ALWAYS_EXCLUDED = frozenset(
    {SensitiveTheme.SUICIDE, SensitiveTheme.SELF_HARM, SensitiveTheme.EATING_DISORDER}
)

# Heavy themes that can still help someone who wants to stay in the feeling
# and let it out (e.g. a grief story for catharsis).
HEAVY = frozenset(
    {
        SensitiveTheme.GRIEF,
        SensitiveTheme.TERMINAL_ILLNESS,
        SensitiveTheme.ABUSE,
        SensitiveTheme.ADDICTION,
    }
)

# Needs that heavy themes work against.
LIGHT_NEEDS = frozenset({Need.COMFORT, Need.RELAXATION, Need.LAUGHTER})


def excluded_themes(
    analysis: EmotionAnalysis, answers: UserAnswers
) -> frozenset[SensitiveTheme]:
    """Themes that must not appear in any suggestion for this user."""
    if analysis.need in LIGHT_NEEDS or answers.direction is Direction.LEAVE:
        return ALWAYS_EXCLUDED | HEAVY
    return ALWAYS_EXCLUDED
