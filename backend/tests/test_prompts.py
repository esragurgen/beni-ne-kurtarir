import json

import pytest

from app.llm.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    SELECTION_SYSTEM_PROMPT,
    selection_content,
)
from app.schemas.analysis import (
    BookSuggestions,
    EmotionAnalysis,
    FilmSuggestions,
    MusicSuggestions,
    Need,
    TitleSuggestion,
    Topic,
)
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.recommendation import Pick, Selection
from tests.fakes import make_analysis, make_book, make_film

ALL_FIELDS = [
    *EmotionAnalysis.model_fields,
    *FilmSuggestions.model_fields,
    *TitleSuggestion.model_fields,
    *MusicSuggestions.model_fields,
    *BookSuggestions.model_fields,
]


@pytest.mark.parametrize("field", ALL_FIELDS)
def test_analysis_prompt_explains_every_field(field: str) -> None:
    assert f"{field}:" in ANALYSIS_SYSTEM_PROMPT


@pytest.mark.parametrize("need", list(Need))
def test_analysis_prompt_explains_every_need(need: Need) -> None:
    assert f"{need.value}:" in ANALYSIS_SYSTEM_PROMPT


@pytest.mark.parametrize("topic", list(Topic))
def test_analysis_prompt_explains_every_topic(topic: Topic) -> None:
    assert f"- {topic.value}:" in ANALYSIS_SYSTEM_PROMPT


def test_film_titles_avoid_always_excluded_themes() -> None:
    film_part = ANALYSIS_SYSTEM_PROMPT.split("- film:")[1]

    for theme in ["suicide", "self-harm", "eating disorders"]:
        assert theme in film_part


def selection_data() -> dict[str, object]:
    answers = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.SHORT)
    films = [make_film(1), make_film(2)]
    content = selection_content(make_analysis(), answers, films)
    data: dict[str, object] = json.loads(content)
    return data


@pytest.mark.parametrize("field", [*Selection.model_fields, *Pick.model_fields])
def test_selection_prompt_explains_every_answer_field(field: str) -> None:
    assert f"{field}:" in SELECTION_SYSTEM_PROMPT


def test_selection_prompt_explains_every_input_field() -> None:
    for field in selection_data():
        assert f"- {field}:" in SELECTION_SYSTEM_PROMPT


@pytest.mark.parametrize("value", [*Direction, *TimeBudget])
def test_selection_prompt_explains_every_answer_value(value: str) -> None:
    assert value in SELECTION_SYSTEM_PROMPT


def test_selection_content_numbers_candidates_and_hides_internal_fields() -> None:
    data = selection_data()

    assert "text" not in data  # the user's text goes to the LLM only once
    assert data["direction"] == "leave"
    assert data["candidates"] == [
        {
            "number": n,
            "title": f"Film {n}",
            "original_title": f"Original {n}",
            "year": 2000 + n,
            "kind": "movie",
            "type": "movie",
            "overview": f"Overview {n}",
        }
        for n in (1, 2)
    ]


def test_selection_content_tells_about_heavy_themes_of_books() -> None:
    answers = UserAnswers(direction=Direction.STAY)
    book = make_book(1, themes=["grief"])

    content = json.loads(selection_content(make_analysis(), answers, [book]))

    assert content["candidates"][0]["themes"] == ["grief"]


def test_selection_content_has_no_free_text_from_the_analysis() -> None:
    feelings = selection_data()["feelings"]

    assert feelings == {
        "primary_emotion": "sadness",
        "secondary_emotions": ["loneliness", "fatigue"],
        "intensity": 7,
        "energy": "low",
        "need": "comfort",
        "topics": [],
    }
