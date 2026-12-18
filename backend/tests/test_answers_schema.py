import pytest
from pydantic import ValidationError

from app.schemas.answers import Direction, TimeBudget, UserAnswers


def test_valid_answers_are_accepted() -> None:
    answers = UserAnswers.model_validate({"direction": "leave", "time": "short"})

    assert answers.direction is Direction.LEAVE
    assert answers.time is TimeBudget.SHORT


@pytest.mark.parametrize(
    "data",
    [
        {"direction": "maybe", "time": "short"},
        {"direction": "stay", "time": "forever"},
        {"direction": "stay"},
        {"time": "evening"},
    ],
)
def test_invalid_answers_are_rejected(data: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        UserAnswers.model_validate(data)
