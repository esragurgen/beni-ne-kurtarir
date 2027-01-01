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
    EXCITEMENT = "excitement"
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
    CELEBRATION = "celebration"  # the person already feels good


class Topic(StrEnum):
    """What the text is about; see TOPIC_KEYWORD_IDS for the TMDb keywords."""

    NEW_YEAR = "new_year"
    NEW_BEGINNING = "new_beginning"
    SPECIAL_DAY = "special_day"
    SUCCESS = "success"
    FALLING_IN_LOVE = "falling_in_love"
    BREAKUP = "breakup"
    WORK = "work"
    SCHOOL = "school"
    FRIENDSHIP = "friendship"
    FAMILY = "family"
    TRAVEL = "travel"
    HOMESICKNESS = "homesickness"
    MONEY = "money"


class FilmGenre(StrEnum):
    """Hand-picked movie and TV genres; see FILM_GENRE_IDS for their TMDb ids."""

    ACTION = "action"
    ADVENTURE = "adventure"
    ANIMATION = "animation"
    COMEDY = "comedy"
    CRIME = "crime"
    DOCUMENTARY = "documentary"
    DRAMA = "drama"
    FAMILY = "family"
    FANTASY = "fantasy"
    SCIENCE_FICTION = "science_fiction"
    MYSTERY = "mystery"
    THRILLER = "thriller"
    HORROR = "horror"
    ROMANCE = "romance"
    HISTORY = "history"
    MUSIC = "music"
    WAR = "war"
    WESTERN = "western"


class TitleKind(StrEnum):
    MOVIE = "movie"
    TV = "tv"


class TitleSuggestion(BaseModel):
    """A concrete movie or TV show the LLM suggests; checked on TMDb later."""

    title: str = Field(min_length=1)  # original, untranslated title
    year: int = Field(ge=1888)  # first film ever made: 1888
    kind: TitleKind


class FilmSuggestions(BaseModel):
    """Movie and TV part of the analysis."""

    genres: list[FilmGenre] = Field(min_length=1, max_length=3)
    titles: list[TitleSuggestion] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def drop_duplicate_genres(self) -> Self:
        self.genres = list(dict.fromkeys(self.genres))
        return self


class MusicMood(StrEnum):
    """Hand-picked music moods; see MOOD_PLAYLIST_IDS for their Deezer playlists."""

    CALM = "calm"
    CALM_PIANO = "calm_piano"
    LOFI = "lofi"
    SOFT_JAZZ = "soft_jazz"
    ACOUSTIC = "acoustic"
    NOSTALGIC = "nostalgic"
    DREAMY = "dreamy"
    MELANCHOLIC = "melancholic"
    ROMANTIC = "romantic"
    FEEL_GOOD = "feel_good"
    ENERGETIC = "energetic"
    MOTIVATIONAL = "motivational"
    TURKISH_POP = "turkish_pop"
    TURKISH_ROCK = "turkish_rock"
    TURKISH_ACOUSTIC = "turkish_acoustic"


class SongSuggestion(BaseModel):
    """A concrete song the LLM suggests; found on Deezer and checked later."""

    artist: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    turkish: bool


class MusicSuggestions(BaseModel):
    """Music part of the analysis: playlists to choose from, and single songs."""

    moods: list[MusicMood] = Field(min_length=1, max_length=3)
    songs: list[SongSuggestion] = Field(max_length=15)

    @model_validator(mode="after")
    def drop_duplicate_moods(self) -> Self:
        self.moods = list(dict.fromkeys(self.moods))
        return self


class BookGenre(StrEnum):
    """Hand-picked book genres; see GENRE_TAGS for their names on Hardcover."""

    FANTASY = "fantasy"
    SCIENCE_FICTION = "science_fiction"
    ROMANCE = "romance"
    MYSTERY = "mystery"
    THRILLER = "thriller"
    HORROR = "horror"
    HUMOR = "humor"
    ADVENTURE = "adventure"
    CLASSICS = "classics"
    HISTORICAL_FICTION = "historical_fiction"
    LITERARY_FICTION = "literary_fiction"
    MAGICAL_REALISM = "magical_realism"
    YOUNG_ADULT = "young_adult"
    POETRY = "poetry"
    MEMOIR = "memoir"
    HISTORY = "history"
    PHILOSOPHY = "philosophy"
    PSYCHOLOGY = "psychology"
    SELF_HELP = "self_help"


class BookSuggestions(BaseModel):
    """Book part of the analysis. Books are found by genre, not named by the LLM."""

    genres: list[BookGenre] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def drop_duplicate_genres(self) -> Self:
        self.genres = list(dict.fromkeys(self.genres))
        return self


class EmotionAnalysis(BaseModel):
    """Structured result of analyzing the user's text."""

    model_config = ConfigDict(hide_input_in_errors=True)  # may contain user feelings

    primary_emotion: Emotion
    secondary_emotions: list[Emotion] = Field(max_length=3)
    intensity: int = Field(ge=1, le=10)
    energy: Energy
    need: Need
    topics: list[Topic] = Field(max_length=2)  # empty if none fits
    summary: str = Field(min_length=1)
    risk_flag: bool
    film: FilmSuggestions
    music: MusicSuggestions
    book: BookSuggestions

    @model_validator(mode="after")
    def clean_lists(self) -> Self:
        """Drop duplicates and the primary emotion, keeping the order."""
        unique = dict.fromkeys(self.secondary_emotions)
        self.secondary_emotions = [e for e in unique if e != self.primary_emotion]
        self.topics = list(dict.fromkeys(self.topics))
        return self
