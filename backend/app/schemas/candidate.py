from typing import ClassVar

from pydantic import BaseModel

from app.schemas.analysis import TitleKind


class Candidate(BaseModel):
    """Fields that every content candidate has, whatever its category."""

    # Fields the LLM sees when it chooses between candidates.
    PROMPT_FIELDS: ClassVar[set[str]] = {"title", "year"}

    title: str  # in the user's language when the source has it
    year: int | None
    image_url: str | None
    url: str  # page of the title on the source's website


class FilmCandidate(Candidate):
    """A movie or TV show that exists on TMDb."""

    PROMPT_FIELDS: ClassVar[set[str]] = Candidate.PROMPT_FIELDS | {
        "original_title",
        "kind",
        "overview",
    }

    tmdb_id: int
    kind: TitleKind
    original_title: str
    overview: str
    rating: float  # TMDb average vote, 0-10
    genre_ids: list[int]  # TMDb genre ids (movie and TV ids differ)
    from_llm: bool  # True if the LLM suggested it, False if found by genre


# Every candidate type; becomes a union when a new category is added.
AnyCandidate = FilmCandidate
