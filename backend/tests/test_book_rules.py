import pytest

from app.providers.hardcover import GENRE_TAGS, THEME_WARNINGS
from app.rules.book import EXCLUDED_WHEN_LEAVING, FALLBACK_GENRE, book_rules
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import BookGenre, EmotionAnalysis, Need
from app.schemas.answers import Direction, UserAnswers
from tests.fakes import ANALYSIS_DATA

STAY = UserAnswers(direction=Direction.STAY)
LEAVE = UserAnswers(direction=Direction.LEAVE)


def make(*genres: BookGenre, need: Need = Need.COMFORT) -> EmotionAnalysis:
    data = ANALYSIS_DATA | {"need": need, "book": {"genres": list(genres)}}
    return EmotionAnalysis.model_validate(data)


def test_leaving_excludes_dark_genres_and_every_theme() -> None:
    rules = book_rules(make(BookGenre.HORROR, BookGenre.HUMOR), LEAVE)

    assert rules.genres == [BookGenre.HUMOR]
    assert rules.excluded_genres == {BookGenre.HORROR, BookGenre.THRILLER}
    assert rules.excluded_themes == set(SensitiveTheme)


def test_staying_excludes_nothing() -> None:
    rules = book_rules(make(BookGenre.HORROR, BookGenre.THRILLER), STAY)

    assert rules.genres == [BookGenre.HORROR, BookGenre.THRILLER]
    assert not rules.excluded_genres
    assert not rules.excluded_themes


@pytest.mark.parametrize("need", list(Need))
def test_every_need_has_an_allowed_fallback_genre(need: Need) -> None:
    rules = book_rules(make(BookGenre.HORROR, need=need), LEAVE)

    assert rules.genres == [FALLBACK_GENRE[need]]
    assert FALLBACK_GENRE[need] not in EXCLUDED_WHEN_LEAVING


def test_every_genre_and_theme_has_a_hardcover_name() -> None:
    assert set(GENRE_TAGS) == set(BookGenre)
    assert set(THEME_WARNINGS) == set(SensitiveTheme)


def test_repeated_genres_are_dropped() -> None:
    analysis = make(BookGenre.HUMOR, BookGenre.HUMOR)

    assert analysis.book.genres == [BookGenre.HUMOR]
