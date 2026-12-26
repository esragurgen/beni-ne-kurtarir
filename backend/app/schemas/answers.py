from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.analysis import TitleKind
from app.schemas.recommendation import Category


class Direction(StrEnum):
    """Whether the user wants to stay in the feeling or get out of it."""

    STAY = "stay"
    LEAVE = "leave"


class TimeBudget(StrEnum):
    """How much time the user has."""

    SHORT = "short"  # under an hour
    MEDIUM = "medium"  # 1-2 hours
    EVENING = "evening"  # the whole evening


class FilmType(StrEnum):
    """What the user can choose to watch. Every title has exactly one type."""

    MOVIE = "movie"
    SERIES = "series"
    DOCUMENTARY = "documentary"  # movie or TV
    TV_SHOW = "tv_show"  # game shows, talk shows, reality TV...
    ANIME = "anime"  # movie or TV
    KDRAMA = "kdrama"


class Origin(StrEnum):
    TURKISH = "turkish"
    FOREIGN = "foreign"


class UserAnswers(BaseModel):
    """The user's answers to the questions asked after the analysis.

    The lists are optional filters; an empty one means "no preference".
    """

    direction: Direction
    time: TimeBudget = TimeBudget.EVENING  # no limit; not asked for music only
    categories: list[Category] = Field(default=[], max_length=len(Category))
    film_types: list[FilmType] = Field(default=[], max_length=len(FilmType))
    # Not used for anime and K-dramas, whose origin is already known.
    film_origins: list[Origin] = Field(default=[], max_length=len(Origin))
    anime_kinds: list[TitleKind] = Field(default=[], max_length=len(TitleKind))
    music_origins: list[Origin] = Field(default=[], max_length=len(Origin))
