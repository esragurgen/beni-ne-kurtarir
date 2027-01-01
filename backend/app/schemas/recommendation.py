from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

# How many titles the user sees in one category.
MAX_PICKS = 4


class Category(StrEnum):
    """Kinds of content the app can recommend."""

    FILM = "film"
    MUSIC = "music"
    BOOK = "book"


class Pick(BaseModel):
    """One candidate the LLM chose, by its number in the list we sent."""

    number: int
    reason: str  # "Why this?" in Turkish; a missing one must not fail the choice


class Selection(BaseModel):
    """The LLM's choice for one category, best one first."""

    model_config = ConfigDict(hide_input_in_errors=True)  # reasons mention feelings

    picks: list[Pick] = Field(min_length=1, max_length=MAX_PICKS)


class Translation(BaseModel):
    """One translated text; the number says which text it belongs to."""

    number: int
    text: str = Field(min_length=1)


class Translations(BaseModel):
    translations: list[Translation]


class SongSuggestion(BaseModel):
    """A song the LLM suggests; found on Deezer and checked by its lyrics later."""

    artist: str = Field(min_length=1)
    title: str = Field(min_length=1)
    turkish: bool


class SongSuggestions(BaseModel):
    songs: list[SongSuggestion]


class LyricsTone(StrEnum):
    HAPPY = "happy"
    MIXED = "mixed"
    SAD = "sad"


class LyricsVerdict(BaseModel):
    """What the lyrics of one song are like; the number says which song."""

    number: int
    darkest: str  # not used: naming it first makes severe more reliable
    severe: bool  # about suicide, self-harm...; never shown
    tone: LyricsTone


class LyricsVerdicts(BaseModel):
    verdicts: list[LyricsVerdict]
