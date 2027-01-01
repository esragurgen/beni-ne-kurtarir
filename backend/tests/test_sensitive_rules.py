from app.rules.film import film_rules
from app.rules.sensitive import SensitiveTheme, excluded_themes
from app.schemas.answers import Direction, UserAnswers
from tests.fakes import make_analysis

STAY = UserAnswers(direction=Direction.STAY)
LEAVE = UserAnswers(direction=Direction.LEAVE)


def test_leaving_excludes_every_theme() -> None:
    assert excluded_themes(LEAVE) == set(SensitiveTheme)


def test_staying_excludes_no_theme() -> None:
    assert excluded_themes(STAY) == set()


def test_film_rules_carry_the_excluded_themes() -> None:
    assert film_rules(make_analysis(), LEAVE).excluded_themes == set(SensitiveTheme)
    assert film_rules(make_analysis(), STAY).excluded_themes == set()
