import pytest

from app.llm.prompts import ANALYSIS_SYSTEM_PROMPT
from app.schemas.analysis import EmotionAnalysis, Need


@pytest.mark.parametrize("field", EmotionAnalysis.model_fields)
def test_analysis_prompt_explains_every_field(field: str) -> None:
    assert field in ANALYSIS_SYSTEM_PROMPT


@pytest.mark.parametrize("need", list(Need))
def test_analysis_prompt_explains_every_need(need: Need) -> None:
    assert f"{need.value}:" in ANALYSIS_SYSTEM_PROMPT
