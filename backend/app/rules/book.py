"""Business rules for books.

Like for movies, something is left out only when the user wants to leave the feeling.
"""

from dataclasses import dataclass

from app.rules.sensitive import SensitiveTheme, excluded_themes
from app.schemas.analysis import BookGenre, EmotionAnalysis, Need
from app.schemas.answers import Direction, UserAnswers

EXCLUDED_WHEN_LEAVING = frozenset({BookGenre.HORROR, BookGenre.THRILLER})

# Used when the rules remove every genre the LLM chose.
FALLBACK_GENRE: dict[Need, BookGenre] = {
    Need.COMFORT: BookGenre.FANTASY,
    Need.DISTRACTION: BookGenre.ADVENTURE,
    Need.MOTIVATION: BookGenre.MEMOIR,
    Need.RELAXATION: BookGenre.FANTASY,
    Need.LAUGHTER: BookGenre.HUMOR,
    Need.CATHARSIS: BookGenre.LITERARY_FICTION,
    Need.CONNECTION: BookGenre.LITERARY_FICTION,
    Need.INSPIRATION: BookGenre.PHILOSOPHY,
    Need.CELEBRATION: BookGenre.ADVENTURE,
}


@dataclass(frozen=True)
class BookRules:
    """What the book candidates must respect for this user."""

    excluded_genres: frozenset[BookGenre]
    excluded_themes: frozenset[SensitiveTheme]
    genres: list[BookGenre]  # genres to search, most important first


def book_rules(analysis: EmotionAnalysis, answers: UserAnswers) -> BookRules:
    """Turn the analysis and the user's answers into rules for book candidates."""
    leaving = answers.direction is Direction.LEAVE
    excluded = EXCLUDED_WHEN_LEAVING if leaving else frozenset()
    genres = [genre for genre in analysis.book.genres if genre not in excluded]
    return BookRules(
        excluded_genres=excluded,
        excluded_themes=excluded_themes(answers),
        genres=genres or [FALLBACK_GENRE[analysis.need]],
    )
