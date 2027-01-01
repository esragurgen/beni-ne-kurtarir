from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, Field

from app.schemas.analysis import MusicMood, TitleKind
from app.schemas.answers import FilmType


class Candidate(BaseModel):
    """Fields that every content candidate has, whatever its category."""

    # Fields the LLM sees when it chooses between candidates.
    PROMPT_FIELDS: ClassVar[set[str]] = {"title", "year"}

    key: str  # identifies the title within its category
    title: str  # in the user's language when the source has it
    year: int | None
    image_url: str | None
    url: str  # page of the title on the source's website
    reason: str | None = None  # "Why this?", written by the LLM that chose it


class FilmCandidate(Candidate):
    """A movie or TV show that exists on TMDb."""

    PROMPT_FIELDS: ClassVar[set[str]] = Candidate.PROMPT_FIELDS | {
        "original_title",
        "kind",
        "type",
        "overview",
    }

    category: Literal["film"] = "film"
    tmdb_id: int
    kind: TitleKind
    type: FilmType
    original_title: str
    original_language: str  # ISO 639-1 code, e.g. "tr"
    overview: str
    overview_in_english: bool = False  # True if there is no translation
    overview_translated: bool = False  # True if the LLM translated it
    rating: float  # TMDb average vote, 0-10
    genre_ids: list[int]  # TMDb genre ids (movie and TV ids differ)
    from_llm: bool  # True if the LLM suggested it, False if found by genre


class MusicCandidate(Candidate):
    """A song on Deezer. Never give it to an LLM: Deezer's terms forbid it."""

    category: Literal["music"] = "music"
    deezer_id: int  # for Deezer's player widget
    artist: str
    mood: MusicMood | None  # None if the LLM suggested it, not a playlist
    rank: int  # how much it is played on Deezer; higher is more
    # Only for songs the LLM suggested. Lyrics must never reach the user or the logs.
    lyrics: str | None = Field(default=None, exclude=True, repr=False)


class BookCandidate(Candidate):
    """A book that exists on Hardcover."""

    PROMPT_FIELDS: ClassVar[set[str]] = Candidate.PROMPT_FIELDS | {
        "original_title",
        "author",
        "genres",
        "moods",
        "themes",
        "overview",
    }

    category: Literal["book"] = "book"
    original_title: str
    has_turkish_edition: bool  # then title is the published Turkish title
    author: str
    genres: list[str]  # as Hardcover's readers named them
    moods: list[str]
    overview: str
    overview_in_english: bool = False  # True if there is no translation
    overview_translated: bool = False  # True if the LLM translated it
    source: Literal["hardcover", "google"]  # whose page the url is
    themes: list[str] = []  # heavy themes that readers warn about (SensitiveTheme)


# Every candidate type; add new categories here.
AnyCandidate = Annotated[
    FilmCandidate | MusicCandidate | BookCandidate, Field(discriminator="category")
]
