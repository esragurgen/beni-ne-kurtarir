"""Business rules for movie and TV candidates.

Rules live in code, not in the LLM prompt, so they always apply and can be tested.
"""

from dataclasses import dataclass

from app.rules.sensitive import SensitiveTheme, excluded_themes
from app.schemas.analysis import EmotionAnalysis, Energy, FilmGenre, Need
from app.schemas.answers import Direction, TimeBudget, UserAnswers

# Genres that work against a need, whatever the user answered.
EXCLUDED_BY_NEED: dict[Need, frozenset[FilmGenre]] = {
    Need.COMFORT: frozenset(
        {FilmGenre.CRIME, FilmGenre.THRILLER, FilmGenre.HORROR, FilmGenre.WAR}
    ),
    Need.RELAXATION: frozenset(
        {FilmGenre.CRIME, FilmGenre.THRILLER, FilmGenre.HORROR, FilmGenre.WAR}
    ),
    Need.LAUGHTER: frozenset({FilmGenre.HORROR, FilmGenre.WAR}),
}

# Genres that keep the user in a dark feeling they want to leave.
EXCLUDED_WHEN_LEAVING = frozenset({FilmGenre.HORROR})
EXCLUDED_WHEN_LEAVING_TIRED = frozenset(
    {FilmGenre.HORROR, FilmGenre.THRILLER, FilmGenre.WAR}
)

# Used when the rules remove every genre the LLM chose.
# Each one has a TV genre on TMDb, so it also works when only TV is allowed.
FALLBACK_GENRE: dict[Need, FilmGenre] = {
    Need.COMFORT: FilmGenre.COMEDY,
    Need.DISTRACTION: FilmGenre.COMEDY,
    Need.MOTIVATION: FilmGenre.DOCUMENTARY,
    Need.RELAXATION: FilmGenre.ANIMATION,
    Need.LAUGHTER: FilmGenre.COMEDY,
    Need.CATHARSIS: FilmGenre.DRAMA,
    Need.CONNECTION: FilmGenre.DRAMA,
    Need.INSPIRATION: FilmGenre.DOCUMENTARY,
}

MAX_EPISODE_MINUTES = 60  # "short": one episode
MAX_MOVIE_MINUTES = 130  # "1-2 hours": a movie that ends in time


@dataclass(frozen=True)
class FilmRules:
    """What the film candidates must respect for this user.

    A limit of None means "no limit".
    """

    excluded_genres: frozenset[FilmGenre]
    excluded_themes: frozenset[SensitiveTheme]
    genres: list[FilmGenre]  # genres to search, most important first
    movies_allowed: bool
    max_movie_minutes: int | None
    max_episode_minutes: int | None


def film_rules(analysis: EmotionAnalysis, answers: UserAnswers) -> FilmRules:
    """Turn the analysis and the user's answers into rules for film candidates."""
    excluded = excluded_genres(analysis, answers)
    genres = [genre for genre in analysis.film.genres if genre not in excluded]
    if not genres:
        genres = [FALLBACK_GENRE[analysis.need]]

    short = answers.time is TimeBudget.SHORT
    return FilmRules(
        excluded_genres=excluded,
        excluded_themes=excluded_themes(analysis, answers),
        genres=genres,
        movies_allowed=not short,
        max_movie_minutes=(
            MAX_MOVIE_MINUTES if answers.time is TimeBudget.MEDIUM else None
        ),
        max_episode_minutes=MAX_EPISODE_MINUTES if short else None,
    )


def excluded_genres(
    analysis: EmotionAnalysis, answers: UserAnswers
) -> frozenset[FilmGenre]:
    """Genres that must not be suggested to this user."""
    excluded = EXCLUDED_BY_NEED.get(analysis.need, frozenset())
    if answers.direction is Direction.LEAVE:
        if analysis.energy is Energy.LOW:
            excluded |= EXCLUDED_WHEN_LEAVING_TIRED
        else:
            excluded |= EXCLUDED_WHEN_LEAVING
    return excluded
