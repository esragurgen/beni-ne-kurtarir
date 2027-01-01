import json

import pytest

from app.llm.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    LYRICS_SYSTEM_PROMPT,
    SELECTION_SYSTEM_PROMPT,
    SONGS_SYSTEM_PROMPT,
    lyrics_content,
    selection_content,
    songs_content,
)
from app.schemas.analysis import (
    BookSuggestions,
    EmotionAnalysis,
    FilmSuggestions,
    Need,
    TitleSuggestion,
    Topic,
)
from app.schemas.answers import Direction, Origin, TimeBudget, UserAnswers
from app.schemas.recommendation import (
    LyricsTone,
    LyricsVerdict,
    LyricsVerdicts,
    Pick,
    Selection,
    SongSuggestion,
    SongSuggestions,
)
from tests.fakes import make_analysis, make_book, make_film

ALL_FIELDS = [
    *EmotionAnalysis.model_fields,
    *FilmSuggestions.model_fields,
    *TitleSuggestion.model_fields,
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


def test_songs_prompt_explains_every_field() -> None:
    answers = UserAnswers(direction=Direction.STAY, time=TimeBudget.SHORT)
    data = json.loads(songs_content(make_analysis(), answers, ["Duman - Haberin Yok"]))

    assert data["origins"] == [*Origin]  # no filter means both
    assert data["seen"] == ["Duman - Haberin Yok"]
    assert "summary" not in data["feelings"]  # free text from the client
    for field in [*data, *SongSuggestions.model_fields, *SongSuggestion.model_fields]:
        assert f"- {field}:" in SONGS_SYSTEM_PROMPT


@pytest.mark.parametrize("theme", ["suicide", "self-harm", "eating disorders"])
def test_songs_about_severe_themes_are_not_suggested(theme: str) -> None:
    assert theme in SONGS_SYSTEM_PROMPT


def test_lyrics_prompt_explains_every_field() -> None:
    data = json.loads(lyrics_content(["la la"]))

    assert data["songs"] == [{"number": 1, "lyrics": "la la"}]
    for field in [*data, *LyricsVerdicts.model_fields, *LyricsVerdict.model_fields]:
        assert f"- {field}:" in LYRICS_SYSTEM_PROMPT


@pytest.mark.parametrize("tone", list(LyricsTone))
def test_lyrics_prompt_explains_every_tone(tone: LyricsTone) -> None:
    assert f"- {tone.value}:" in LYRICS_SYSTEM_PROMPT


@pytest.mark.parametrize("theme", ["suicide", "self-harm", "eating disorder"])
def test_lyrics_about_severe_themes_are_marked(theme: str) -> None:
    severe = LYRICS_SYSTEM_PROMPT.split("- severe:")[1].split("- tone:")[0]

    assert theme in severe
