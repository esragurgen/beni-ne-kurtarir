"""Which sensitive themes must be kept away from this user.

Each provider maps the themes to its own tags (e.g. TMDb keywords).
"""

from enum import StrEnum

from app.schemas.answers import Direction, UserAnswers


class SensitiveTheme(StrEnum):
    SUICIDE = "suicide"
    SELF_HARM = "self_harm"
    EATING_DISORDER = "eating_disorder"
    GRIEF = "grief"  # death of a loved one
    TERMINAL_ILLNESS = "terminal_illness"
    ABUSE = "abuse"  # sexual abuse, domestic violence, child abuse
    ADDICTION = "addiction"


def excluded_themes(answers: UserAnswers) -> frozenset[SensitiveTheme]:
    """Every theme for a user who wants to leave the feeling, none for the others."""
    if answers.direction is Direction.LEAVE:
        return frozenset(SensitiveTheme)
    return frozenset()
