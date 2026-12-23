import pytest

from app.llm.prompts import ANALYSIS_SYSTEM_PROMPT
from app.schemas.analysis import (
    EmotionAnalysis,
    FilmSuggestions,
    Need,
    TitleSuggestion,
)

ALL_FIELDS = [
    *EmotionAnalysis.model_fields,
    *FilmSuggestions.model_fields,
    *TitleSuggestion.model_fields,
]


@pytest.mark.parametrize("field", ALL_FIELDS)
def test_analysis_prompt_explains_every_field(field: str) -> None:
    assert f"{field}:" in ANALYSIS_SYSTEM_PROMPT


@pytest.mark.parametrize("need", list(Need))
def test_analysis_prompt_explains_every_need(need: Need) -> None:
    assert f"{need.value}:" in ANALYSIS_SYSTEM_PROMPT


def test_film_titles_avoid_always_excluded_themes() -> None:
    film_part = ANALYSIS_SYSTEM_PROMPT.split("- film:")[1]

    for theme in ["suicide", "self-harm", "eating disorders"]:
        assert theme in film_part
