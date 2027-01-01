import pytest

from app.llm.base import LLMBlockedError, LLMError
from app.pipeline.recommendation import MAX_REASON_LENGTH, run_recommendation
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.api import (
    RecommendationsResponse,
    RecommendResponse,
    SupportResponse,
)
from app.schemas.recommendation import (
    Category,
    Pick,
    Selection,
    Translation,
    Translations,
)
from tests.fakes import (
    FakeContentProvider,
    FakeLLM,
    make_analysis,
    make_film,
    make_selection,
)

pytestmark = pytest.mark.anyio

ANSWERS = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
FILMS = [make_film(number) for number in range(1, 7)]


async def recommend(
    llm: FakeLLM, provider: FakeContentProvider, risk_flag: bool = False
) -> RecommendResponse:
    return await run_recommendation(
        make_analysis(risk_flag), ANSWERS, llm, {Category.FILM: provider}
    )


def film_results(response: RecommendResponse) -> list[str]:
    assert isinstance(response, RecommendationsResponse)
    films = response.recommendations[Category.FILM]
    return [film.title for film in films]


async def test_picks_are_returned_in_order() -> None:
    llm = FakeLLM(selection=make_selection(5, 3, 6, 1))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == ["Film 5", "Film 3", "Film 6", "Film 1"]
    assert llm.offered == [FILMS]


@pytest.mark.parametrize("bad", [0, -1, 7, 99])
async def test_unknown_number_is_dropped(bad: int) -> None:
    llm = FakeLLM(selection=make_selection(bad, 2))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == ["Film 2", "Film 1", "Film 3", "Film 4"]


async def test_repeated_number_is_returned_once_and_the_list_is_filled() -> None:
    llm = FakeLLM(selection=make_selection(2, 2))

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == ["Film 2", "Film 1", "Film 3", "Film 4"]


@pytest.mark.parametrize(
    "selection",
    [
        LLMError("Gemini request failed (503)"),
        LLMBlockedError("blocked"),
        make_selection(99),
    ],
)
async def test_failed_selection_returns_first_candidates(
    selection: Selection | Exception, caplog: pytest.LogCaptureFixture
) -> None:
    llm = FakeLLM(selection=selection)

    response = await recommend(llm, FakeContentProvider(FILMS))

    assert film_results(response) == ["Film 1", "Film 2", "Film 3", "Film 4"]
    assert caplog.text  # the failure is logged


async def test_no_candidates_returns_empty_category_without_llm() -> None:
    llm = FakeLLM(selection=make_selection(1))

    response = await recommend(llm, FakeContentProvider([]))

    assert film_results(response) == []
    assert llm.offered == []


async def test_risk_flag_returns_support_before_searching() -> None:
    llm = FakeLLM(selection=make_selection(1))
    provider = FakeContentProvider(FILMS)

    response = await recommend(llm, provider, risk_flag=True)

    assert isinstance(response, SupportResponse)
    assert provider.calls == 0
    assert llm.offered == []


async def test_provider_can_keep_its_candidates_from_the_llm() -> None:
    llm = FakeLLM(selection=make_selection(3))

    response = await recommend(llm, FakeContentProvider(FILMS, llm_selects=False))

    assert film_results(response) == ["Film 1", "Film 2", "Film 3", "Film 4"]
    assert llm.offered == []


async def test_only_the_chosen_categories_are_searched() -> None:
    film, music = FakeContentProvider(FILMS), FakeContentProvider([])
    llm = FakeLLM(selection=make_selection(1))
    answers = ANSWERS.model_copy(update={"categories": [Category.MUSIC]})

    response = await run_recommendation(
        make_analysis(), answers, llm, {Category.FILM: film, Category.MUSIC: music}
    )

    assert isinstance(response, RecommendationsResponse)
    assert set(response.recommendations) == {Category.MUSIC}
    assert (film.calls, music.calls) == (0, 1)
    assert llm.offered == []


async def test_only_shown_titles_are_translated() -> None:
    films = [f.model_copy(update={"overview_in_english": True}) for f in FILMS]
    translated = Translations(translations=[Translation(number=1, text="Konu")])
    llm = FakeLLM(selection=make_selection(6, 1, 2, 3), translations=translated)

    response = await recommend(llm, FakeContentProvider(films))

    assert isinstance(response, RecommendationsResponse)
    first = response.recommendations[Category.FILM][0]
    assert first.category == "film"
    assert first.overview == "Konu"
    assert [len(texts) for texts in llm.to_translate] == [4]


async def test_only_shown_titles_are_completed() -> None:
    provider = FakeContentProvider(FILMS)

    await recommend(FakeLLM(selection=make_selection(6, 1, 2, 3)), provider)

    assert provider.completed == ["movie-6", "movie-1", "movie-2", "movie-3"]


async def test_only_chosen_titles_have_a_reason() -> None:
    response = await recommend(
        FakeLLM(selection=make_selection(5, 3)), FakeContentProvider(FILMS)
    )

    assert isinstance(response, RecommendationsResponse)
    shown = [(c.title, c.reason) for c in response.recommendations[Category.FILM]]
    assert shown == [
        ("Film 5", "Neden 5"),
        ("Film 3", "Neden 3"),
        ("Film 1", None),  # fills the list
        ("Film 2", None),
    ]


@pytest.mark.parametrize("reason", ["", "  ", "x" * (MAX_REASON_LENGTH + 1)])
async def test_unusable_reason_is_left_out_but_the_choice_is_kept(reason: str) -> None:
    selection = Selection(picks=[Pick(number=5, reason=reason)])

    response = await recommend(FakeLLM(selection=selection), FakeContentProvider(FILMS))

    assert isinstance(response, RecommendationsResponse)
    first = response.recommendations[Category.FILM][0]
    assert (first.title, first.reason) == ("Film 5", None)
