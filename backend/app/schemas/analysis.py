from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Emotion(StrEnum):
    SADNESS = "sadness"
    ANXIETY = "anxiety"
    ANGER = "anger"
    LONELINESS = "loneliness"
    BOREDOM = "boredom"
    FATIGUE = "fatigue"
    STRESS = "stress"
    DISAPPOINTMENT = "disappointment"
    LONGING = "longing"
    GUILT = "guilt"
    EMPTINESS = "emptiness"
    JOY = "joy"
    CALM = "calm"
    HOPE = "hope"


class Energy(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Need(StrEnum):
    COMFORT = "comfort"
    DISTRACTION = "distraction"
    MOTIVATION = "motivation"
    RELAXATION = "relaxation"
    LAUGHTER = "laughter"
    CATHARSIS = "catharsis"
    CONNECTION = "connection"
    INSPIRATION = "inspiration"


class EmotionAnalysis(BaseModel):
    """Structured result of analyzing the user's text."""

    model_config = ConfigDict(hide_input_in_errors=True)  # may contain user feelings

    primary_emotion: Emotion
    secondary_emotions: list[Emotion] = Field(max_length=3)
    intensity: int = Field(ge=1, le=10)
    energy: Energy
    need: Need
    summary: str = Field(min_length=1)
    risk_flag: bool

    @model_validator(mode="after")
    def clean_secondary_emotions(self) -> Self:
        """Drop duplicates and the primary emotion, keeping the order."""
        unique = dict.fromkeys(self.secondary_emotions)
        self.secondary_emotions = [e for e in unique if e != self.primary_emotion]
        return self
