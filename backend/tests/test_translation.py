import asyncio
from collections.abc import Sequence

import pytest

from app.llm.base import LLMError
from app.pipeline import translation
from app.pipeline.translation import translate_overviews
from app.schemas.candidate import FilmCandidate
from app.schemas.recommendation import Translation, Translations
from tests.fakes import FakeLLM, make_book, make_film

pytestmark = pytest.mark.anyio


def english(number: int) -> FilmCandidate:
    return make_film(number).model_copy(update={"overview_in_english": True})


def translations(*items: tuple[int, str]) -> Translations:
    return Translations(translations=[Translation(number=n, text=t) for n, t in items])


async def overviews(llm: FakeLLM, *films: FilmCandidate) -> list[tuple[str, bool]]:
    titles = await translate_overviews(films, llm)
    return [
        (t.overview, t.overview_translated)
        for t in titles
        if isinstance(t, FilmCandidate)
    ]


async def test_only_english_overviews_are_translated() -> None:
    llm = FakeLLM(translations=translations((2, "Konu 3"), (1, "Konu 1")))

    result = await overviews(llm, english(1), make_film(2), english(3))

    assert result == [("Konu 1", True), ("Overview 2", False), ("Konu 3", True)]
    assert llm.to_translate == [["Overview 1", "Overview 3"]]  # one request


async def test_nothing_to_translate_needs_no_request() -> None:
    llm = FakeLLM()

    assert await overviews(llm, make_film(1)) == [("Overview 1", False)]
    assert llm.to_translate == []


async def test_missing_and_unknown_numbers_keep_english() -> None:
    llm = FakeLLM(translations=translations((0, "x"), (2, "Konu 2"), (9, "y")))

    result = await overviews(llm, english(1), english(2))

    assert result == [("Overview 1", False), ("Konu 2", True)]


async def test_failed_translation_keeps_english() -> None:
    llm = FakeLLM(translations=LLMError("Gemini request failed (503)"))

    assert await overviews(llm, english(1)) == [("Overview 1", False)]


async def test_slow_translation_keeps_english(monkeypatch: pytest.MonkeyPatch) -> None:
    class SlowLLM(FakeLLM):
        async def translate(self, texts: Sequence[str]) -> Translations:
            await asyncio.sleep(10)
            return translations((1, "late"))

    monkeypatch.setattr(translation, "TRANSLATION_TIMEOUT_SECONDS", 0.01)

    assert await overviews(SlowLLM(), english(1)) == [("Overview 1", False)]


async def test_book_descriptions_are_translated() -> None:
    llm = FakeLLM(translations=translations((1, "Konu")))

    [book] = await translate_overviews([make_book(1, overview_in_english=True)], llm)

    assert book.category == "book"
    assert (book.overview, book.overview_translated) == ("Konu", True)
