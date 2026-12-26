import pytest

from app.llm.base import LLMBlockedError, LLMError
from app.pipeline.recommendation import run_recommendation
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.api import (
    RecommendationsResponse,
    RecommendResponse,
    SupportResponse,
)
from app.schemas.recommendation import Category, Pick, Selection
from tests.fakes import FakeContentProvider, FakeLLM, make_analysis, make_film

pytestmark = pytest.mark.anyio

USER_TEXT = "bugün hiçbir şey yolunda gitmedi"
ANSWERS = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
FILMS = [make_film(1), make_film(2), make_film(3)]


def picks(*numbers: int) -> Selection:
    return Selection(picks=[Pick(number=n, reason=f"reason {n}") for n in numbers])


async def recommend(
    llm: FakeLLM, provider: FakeContentProvider, risk_flag: bool = False
) -> RecommendResponse:
    return await run_recommendation(
        USER_TEXT, make_analysis(risk_flag), ANSWERS, llm, {Category.FILM: provider}
    )


def film_results(response: RecommendResponse) -> list[tuple[str, str | None]]:
    assert isinstance(response, RecommendationsResponse)
    films = response.recommendations[Category.FILM]
    return [(r.item.title, r.reason) for r in films]


async def test_picks_are_returned_in_order_with_reasons() -> None:
    llm = FakeLLM(selection=picks(3, 1))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == [("Film 3", "reason 3"), ("Film 1", "reason 1")]
    assert llm.received == [USER_TEXT]
    assert llm.offered == [FILMS]


@pytest.mark.parametrize("bad", [0, -1, 4, 99])
async def test_unknown_number_is_dropped(bad: int) -> None:
    llm = FakeLLM(selection=picks(bad, 2))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == [("Film 2", "reason 2")]


async def test_repeated_number_is_returned_once() -> None:
    llm = FakeLLM(selection=picks(2, 2))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == [("Film 2", "reason 2")]


@pytest.mark.parametrize(
    "selection", [LLMError("Gemini request failed (503)"), picks(99)]
)
async def test_failed_selection_returns_first_candidates_without_reasons(
    selection: Selection | Exception, caplog: pytest.LogCaptureFixture
) -> None:
    llm = FakeLLM(selection=selection)

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == [("Film 1", None), ("Film 2", None)]
    assert caplog.text  # the failure is logged
    assert USER_TEXT not in caplog.text


async def test_no_candidates_returns_empty_category_without_llm() -> None:
    llm = FakeLLM(selection=picks(1))

    response = await recommend(llm, FakeContentProvider([]))

    assert film_results(response) == []
    assert llm.offered == []


async def test_risk_flag_returns_support_before_searching() -> None:
    llm = FakeLLM(selection=picks(1))
    provider = FakeContentProvider(FILMS)

    response = await recommend(llm, provider, risk_flag=True)

    assert isinstance(response, SupportResponse)
    assert provider.calls == 0
    assert llm.offered == []


async def test_blocked_selection_returns_support() -> None:
    llm = FakeLLM(selection=LLMBlockedError("blocked"))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert isinstance(response, SupportResponse)


async def test_provider_can_keep_its_candidates_from_the_llm() -> None:
    llm = FakeLLM(selection=picks(3))

    response = await recommend(llm, FakeContentProvider(FILMS, llm_selects=False))

    assert film_results(response) == [("Film 1", None), ("Film 2", None)]
    assert llm.offered == []
