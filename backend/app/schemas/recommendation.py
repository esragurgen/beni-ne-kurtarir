from enum import StrEnum

from pydantic import BaseModel, Field

# How many titles the user sees in one category.
MAX_PICKS = 4


class Category(StrEnum):
    """Kinds of content the app can recommend."""

    FILM = "film"
    MUSIC = "music"
    BOOK = "book"


class Selection(BaseModel):
    """The LLM's choice for one category: candidate numbers, best one first."""

    picks: list[int] = Field(min_length=1, max_length=MAX_PICKS)


class Translation(BaseModel):
    """One translated text; the number says which text it belongs to."""

    number: int
    text: str = Field(min_length=1)


class Translations(BaseModel):
    translations: list[Translation]
