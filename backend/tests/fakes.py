"""Test helpers shared by several test files."""

from collections.abc import Collection, Sequence
from typing import Any

from app.llm.base import LLMError
from app.schemas.analysis import EmotionAnalysis, MusicMood, TitleKind
from app.schemas.answers import FilmType, UserAnswers
from app.schemas.candidate import (
    AnyCandidate,
    BookCandidate,
    Candidate,
    FilmCandidate,
    MusicCandidate,
)
from app.schemas.recommendation import LyricsVerdicts, Pick, Selection, Translations

# A valid analysis as the LLM would send it (JSON-like data).
ANALYSIS_DATA: dict[str, Any] = {
    "primary_emotion": "sadness",
    "secondary_emotions": ["loneliness", "fatigue"],
    "intensity": 7,
    "energy": "low",
    "need": "comfort",
    "topics": [],
    "summary": "Zor bir gün geçirmişsin.",
    "risk_flag": False,
    "film": {
        "genres": ["comedy", "drama"],
        "titles": [
            {"title": "Paddington 2", "year": 2017, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Amélie", "year": 2001, "kind": "movie"},
        ],
    },
    "music": {"moods": ["acoustic", "calm"], "songs": []},
    "book": {"genres": ["humor", "fantasy"]},
}


def make_analysis(risk_flag: bool = False) -> EmotionAnalysis:
    return EmotionAnalysis.model_validate(ANALYSIS_DATA | {"risk_flag": risk_flag})


def make_film(number: int) -> FilmCandidate:
    return FilmCandidate(
        key=f"movie-{number}",
        tmdb_id=number,
        kind=TitleKind.MOVIE,
        type=FilmType.MOVIE,
        title=f"Film {number}",
        original_title=f"Original {number}",
        original_language="en",
        year=2000 + number,
        overview=f"Overview {number}",
        image_url=None,
        url=f"https://www.themoviedb.org/movie/{number}",
        rating=8,
        genre_ids=[35],
        from_llm=True,
    )


def make_book(number: int, **changes: Any) -> BookCandidate:
    return BookCandidate(
        key=str(number),
        title=f"Kitap {number}",
        original_title=f"Book {number}",
        has_turkish_edition=True,
        author=f"Author {number}",
        year=2000 + number,
        genres=["Humor"],
        moods=["funny"],
        overview=f"Overview {number}",
        image_url=None,
        url=f"https://hardcover.app/books/book-{number}",
        source="hardcover",
    ).model_copy(update=changes)


def make_song(
    number: int, lyrics: str | None = None, artist: str = ""
) -> MusicCandidate:
    return MusicCandidate(
        key=str(number),
        deezer_id=number,
        title=f"Song {number}",
        artist=artist or f"Artist {number}",
        year=None,
        image_url=None,
        url=f"https://www.deezer.com/track/{number}",
        mood=None if lyrics else MusicMood.CALM,
        rank=0,
        lyrics=lyrics,
    )


def make_selection(*numbers: int) -> Selection:
    picks = [Pick(number=number, reason=f"Neden {number}") for number in numbers]
    return Selection(picks=picks)


class FakeLLM:
    """A small LLMProvider for tests: returns the results, or raises them."""

    def __init__(
        self,
        result: EmotionAnalysis | Exception | None = None,
        selection: Selection | Exception | None = None,
        translations: Translations | Exception | None = None,
        verdicts: LyricsVerdicts | Exception | None = None,
    ) -> None:
        self.result = result or make_analysis()
        self.selection = selection or LLMError("no selection in this test")
        self.translations = translations or LLMError("no translation in this test")
        self.verdicts = verdicts or LLMError("no lyrics check in this test")
        self.lyrics: list[Sequence[str]] = []  # lyrics given to check_lyrics
        self.to_translate: list[Sequence[str]] = []  # texts given to translate
        self.received: list[str] = []
        self.offered: list[Sequence[Candidate]] = []  # candidates given to select

    async def analyze(self, text: str) -> EmotionAnalysis:
        self.received.append(text)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    async def select(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        candidates: Sequence[Candidate],
    ) -> Selection:
        self.offered.append(candidates)
        if isinstance(self.selection, Exception):
            raise self.selection
        return self.selection

    async def translate(self, texts: Sequence[str]) -> Translations:
        self.to_translate.append(texts)
        if isinstance(self.translations, Exception):
            raise self.translations
        return self.translations

    async def check_lyrics(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        lyrics: Sequence[str],
    ) -> LyricsVerdicts:
        self.lyrics.append(lyrics)
        if isinstance(self.verdicts, Exception):
            raise self.verdicts
        return self.verdicts


class FakeContentProvider:
    """A ContentProvider that always finds the same candidates."""

    def __init__(
        self, candidates: Sequence[AnyCandidate], llm_selects: bool = True
    ) -> None:
        self.llm_selects = llm_selects
        self.candidates = candidates
        self.calls = 0
        self.completed: list[str] = []  # keys given to complete

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> Sequence[AnyCandidate]:
        self.calls += 1
        return [c for c in self.candidates if c.key not in seen]

    async def complete(self, chosen: Sequence[AnyCandidate]) -> Sequence[AnyCandidate]:
        self.completed = [c.key for c in chosen]
        return chosen
