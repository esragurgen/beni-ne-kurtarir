from enum import StrEnum

from pydantic import BaseModel


class Direction(StrEnum):
    """Whether the user wants to stay in the feeling or get out of it."""

    STAY = "stay"
    LEAVE = "leave"


class TimeBudget(StrEnum):
    """How much time the user has."""

    SHORT = "short"  # under an hour
    MEDIUM = "medium"  # 1-2 hours
    EVENING = "evening"  # the whole evening


class UserAnswers(BaseModel):
    """The user's answers to the questions asked after the analysis."""

    direction: Direction
    time: TimeBudget
