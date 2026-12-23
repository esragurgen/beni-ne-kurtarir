import pytest

from app.rules.film import film_rules
from app.rules.sensitive import (
    ALWAYS_EXCLUDED,
    HEAVY,
    LIGHT_NEEDS,
    SensitiveTheme,
    excluded_themes,
)
from app.schemas.analysis import EmotionAnalysis, Need
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA


def make(need: Need) -> EmotionAnalysis:
    return EmotionAnalysis.model_validate(ANALYSIS_DATA | {"need": need})


def answers(direction: Direction) -> UserAnswers:
    return UserAnswers(direction=direction, time=TimeBudget.EVENING)


def test_every_theme_is_always_or_sometimes_excluded() -> None:
    assert ALWAYS_EXCLUDED | HEAVY == set(SensitiveTheme)
    assert not ALWAYS_EXCLUDED & HEAVY


@pytest.mark.parametrize("need", list(Need))
@pytest.mark.parametrize("direction", list(Direction))
def test_suicide_self_harm_and_eating_disorders_are_always_excluded(
    need: Need, direction: Direction
) -> None:
    assert ALWAYS_EXCLUDED <= excluded_themes(make(need), answers(direction))


@pytest.mark.parametrize("need", sorted(LIGHT_NEEDS))
def test_light_needs_exclude_heavy_themes(need: Need) -> None:
    assert excluded_themes(make(need), answers(Direction.STAY)) == set(SensitiveTheme)


@pytest.mark.parametrize("need", list(Need))
def test_leaving_excludes_heavy_themes(need: Need) -> None:
    assert excluded_themes(make(need), answers(Direction.LEAVE)) == set(SensitiveTheme)


@pytest.mark.parametrize("need", sorted(set(Need) - LIGHT_NEEDS))
def test_staying_with_other_needs_allows_heavy_themes(need: Need) -> None:
    # e.g. someone who wants to cry may watch a story about grief
    assert excluded_themes(make(need), answers(Direction.STAY)) == ALWAYS_EXCLUDED


def test_film_rules_carry_the_excluded_themes() -> None:
    analysis = make(Need.CATHARSIS)

    rules = film_rules(analysis, answers(Direction.STAY))

    assert rules.excluded_themes == ALWAYS_EXCLUDED
