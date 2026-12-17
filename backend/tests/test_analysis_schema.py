from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.analysis import (
    Emotion,
    EmotionAnalysis,
    Energy,
    FilmGenre,
    Need,
    TitleKind,
)
from tests.fakes import ANALYSIS_DATA

VALID_DATA: dict[str, Any] = ANALYSIS_DATA | {"summary": "private summary"}

TITLE = {"title": "Paddington 2", "year": 2017, "kind": "movie"}


def analyze(**changes: Any) -> EmotionAnalysis:
    """Validate the sample data with some fields replaced."""
    return EmotionAnalysis.model_validate(VALID_DATA | changes)


def analyze_film(**changes: Any) -> EmotionAnalysis:
    """Validate the sample data with some fields of "film" replaced."""
    return analyze(film=VALID_DATA["film"] | changes)


def test_valid_data_is_accepted() -> None:
    analysis = analyze()

    assert analysis.primary_emotion is Emotion.SADNESS
    assert analysis.secondary_emotions == [Emotion.LONELINESS, Emotion.FATIGUE]
    assert analysis.intensity == 7
    assert analysis.energy is Energy.LOW
    assert analysis.need is Need.COMFORT
    assert analysis.summary == "private summary"
    assert analysis.risk_flag is False
    assert analysis.film.genres == [FilmGenre.COMEDY, FilmGenre.DRAMA]
    assert analysis.film.titles[1].kind is TitleKind.TV


@pytest.mark.parametrize("field", ["primary_emotion", "energy", "need"])
def test_unknown_value_is_rejected(field: str) -> None:
    with pytest.raises(ValidationError):
        analyze(**{field: "unknown"})


def test_unknown_secondary_emotion_is_rejected() -> None:
    with pytest.raises(ValidationError):
        analyze(secondary_emotions=["unknown"])


@pytest.mark.parametrize("intensity", [1, 10])
def test_intensity_limits_are_accepted(intensity: int) -> None:
    assert analyze(intensity=intensity).intensity == intensity


@pytest.mark.parametrize("intensity", [0, 11, 15])
def test_intensity_out_of_range_is_rejected(intensity: int) -> None:
    with pytest.raises(ValidationError):
        analyze(intensity=intensity)


def test_too_many_secondary_emotions_are_rejected() -> None:
    with pytest.raises(ValidationError):
        analyze(secondary_emotions=["anger", "stress", "guilt", "fatigue"])


def test_empty_summary_is_rejected() -> None:
    with pytest.raises(ValidationError):
        analyze(summary="")


@pytest.mark.parametrize("field", VALID_DATA)
def test_missing_field_is_rejected(field: str) -> None:
    data = {name: value for name, value in VALID_DATA.items() if name != field}

    with pytest.raises(ValidationError):
        EmotionAnalysis.model_validate(data)


def test_secondary_emotions_are_cleaned_and_keep_order() -> None:
    # "sadness" is also the primary emotion
    analysis = analyze(secondary_emotions=["stress", "sadness", "stress"])
    assert analysis.secondary_emotions == [Emotion.STRESS]

    analysis = analyze(secondary_emotions=["stress", "anger", "stress"])
    assert analysis.secondary_emotions == [Emotion.STRESS, Emotion.ANGER]


def test_error_message_does_not_leak_summary() -> None:
    data = {name: value for name, value in VALID_DATA.items() if name != "risk_flag"}

    with pytest.raises(ValidationError) as exc_info:
        EmotionAnalysis.model_validate(data)

    message = str(exc_info.value)
    assert "risk_flag" in message
    assert "input_value" not in message
    assert "private summary" not in message


# --- film ---


@pytest.mark.parametrize("count", [1, 3])
def test_genre_count_limits_are_accepted(count: int) -> None:
    genres = ["comedy", "drama", "family"][:count]

    assert len(analyze_film(genres=genres).film.genres) == count


@pytest.mark.parametrize("count", [0, 4])
def test_genre_count_out_of_range_is_rejected(count: int) -> None:
    genres = ["comedy", "drama", "family", "action"][:count]

    with pytest.raises(ValidationError):
        analyze_film(genres=genres)


def test_unknown_genre_is_rejected() -> None:
    with pytest.raises(ValidationError):
        analyze_film(genres=["soap_opera"])


def test_duplicate_genres_are_dropped_and_keep_order() -> None:
    analysis = analyze_film(genres=["drama", "comedy", "drama"])

    assert analysis.film.genres == [FilmGenre.DRAMA, FilmGenre.COMEDY]


@pytest.mark.parametrize("count", [3, 5])
def test_title_count_limits_are_accepted(count: int) -> None:
    assert len(analyze_film(titles=[TITLE] * count).film.titles) == count


@pytest.mark.parametrize("count", [2, 6])
def test_title_count_out_of_range_is_rejected(count: int) -> None:
    with pytest.raises(ValidationError):
        analyze_film(titles=[TITLE] * count)


@pytest.mark.parametrize(
    "change",
    [{"title": ""}, {"year": 1500}, {"kind": "podcast"}],
    ids=["empty_title", "too_old", "unknown_kind"],
)
def test_invalid_title_is_rejected(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        analyze_film(titles=[TITLE | change, TITLE, TITLE])
