from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.candidate import AnyCandidate

# How many titles the user sees in one category.
MAX_PICKS = 2


class Category(StrEnum):
    """Kinds of content the app can recommend."""

    FILM = "film"
    MUSIC = "music"


class Pick(BaseModel):
    """One candidate the LLM chose, by its number in the list we sent."""

    number: int
    reason: str = Field(min_length=1)  # "Why this?", in the user's language


class Selection(BaseModel):
    """The LLM's choice for one category."""

    model_config = ConfigDict(hide_input_in_errors=True)  # reasons mention feelings

    picks: list[Pick] = Field(min_length=1, max_length=MAX_PICKS)


class Recommendation(BaseModel):
    """A title shown to the user."""

    item: AnyCandidate = Field(discriminator="category")
    reason: str | None  # None for music, or when the LLM could not explain it
