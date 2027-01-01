"""Business rules for movie and TV candidates.

Rules live in code, not in the LLM prompt, so they always apply and can be tested.
"""

from dataclasses import dataclass

from app.rules.sensitive import SensitiveTheme, excluded_themes
from app.schemas.analysis import (
    EmotionAnalysis,
    Energy,
    FilmGenre,
    Need,
    TitleKind,
)
from app.schemas.answers import (
    Direction,
    FilmType,
    Origin,
    TimeBudget,
    UserAnswers,
)

# Genres are left out only when the user wants to leave the feeling.
# These work against a need.
EXCLUDED_BY_NEED: dict[Need, frozenset[FilmGenre]] = {
    Need.COMFORT: frozenset(
        {FilmGenre.CRIME, FilmGenre.THRILLER, FilmGenre.HORROR, FilmGenre.WAR}
    ),
    Need.RELAXATION: frozenset(
        {FilmGenre.CRIME, FilmGenre.THRILLER, FilmGenre.HORROR, FilmGenre.WAR}
    ),
    Need.LAUGHTER: frozenset({FilmGenre.HORROR, FilmGenre.WAR}),
    Need.CELEBRATION: frozenset({FilmGenre.HORROR, FilmGenre.WAR}),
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
    Need.CELEBRATION: FilmGenre.COMEDY,
}

MAX_EPISODE_MINUTES = 60  # "short": one episode
MAX_MOVIE_MINUTES = 130  # "1-2 hours": a movie that ends in time
MAX_SHORT_MOVIE_MINUTES = 100  # "short", but the user chose only movies


@dataclass(frozen=True)
class FilmSearch:
    """One kind of title to look for. None means "any"."""

    kind: TitleKind
    type: FilmType | None = None
    origin: Origin | None = None


@dataclass(frozen=True)
class FilmRules:
    """What the film candidates must respect for this user.

    A limit of None means "no limit".
    """

    excluded_genres: frozenset[FilmGenre]
    excluded_themes: frozenset[SensitiveTheme]
    genres: list[FilmGenre]  # genres to search, most important first
    searches: list[FilmSearch]  # a title must fit one of them; never empty
    max_movie_minutes: int | None
    max_episode_minutes: int | None

    @property
    def kinds(self) -> set[TitleKind]:
        """Movies, TV or both: what may be suggested at all."""
        return {search.kind for search in self.searches}


def film_rules(analysis: EmotionAnalysis, answers: UserAnswers) -> FilmRules:
    """Turn the analysis and the user's answers into rules for film candidates."""
    excluded = excluded_genres(analysis, answers)
    genres = [genre for genre in analysis.film.genres if genre not in excluded]
    if not genres:
        genres = [FALLBACK_GENRE[analysis.need]]

    short = answers.time is TimeBudget.SHORT
    searches = film_searches(answers)
    if short:
        # A movie does not fit, unless the user chose nothing but movies.
        shows = [search for search in searches if search.kind is TitleKind.TV]
        searches = shows or searches

    movie_limits = {
        TimeBudget.SHORT: MAX_SHORT_MOVIE_MINUTES,
        TimeBudget.MEDIUM: MAX_MOVIE_MINUTES,
    }

    return FilmRules(
        excluded_genres=excluded,
        excluded_themes=excluded_themes(answers),
        genres=genres,
        searches=searches,
        max_movie_minutes=movie_limits.get(answers.time),
        max_episode_minutes=MAX_EPISODE_MINUTES if short else None,
    )


def film_searches(answers: UserAnswers) -> list[FilmSearch]:
    """Turn the user's filters into searches; each choice gets its own."""
    # Going through the enums drops repeats and keeps a fixed order.
    origins: list[Origin | None] = [o for o in Origin if o in answers.film_origins]
    origins = origins or [None]
    anime_kinds = [k for k in TitleKind if k in answers.anime_kinds] or list(TitleKind)
    types = [t for t in FilmType if t in answers.film_types]
    if not types:
        return [FilmSearch(k, origin=o) for o in origins for k in TitleKind]

    searches = []
    for type in types:
        match type:
            case FilmType.MOVIE:
                searches += [FilmSearch(TitleKind.MOVIE, type, o) for o in origins]
            case FilmType.SERIES | FilmType.TV_SHOW:
                searches += [FilmSearch(TitleKind.TV, type, o) for o in origins]
            case FilmType.DOCUMENTARY:
                searches += [FilmSearch(k, type, o) for o in origins for k in TitleKind]
            case FilmType.ANIME:
                searches += [FilmSearch(k, type) for k in anime_kinds]
            case FilmType.KDRAMA:
                searches.append(FilmSearch(TitleKind.TV, type))
    return searches


def excluded_genres(
    analysis: EmotionAnalysis, answers: UserAnswers
) -> frozenset[FilmGenre]:
    """Genres that must not be suggested; none if the user stays in the feeling."""
    if answers.direction is not Direction.LEAVE:
        return frozenset()
    tired = analysis.energy is Energy.LOW
    return EXCLUDED_BY_NEED.get(analysis.need, frozenset()) | (
        EXCLUDED_WHEN_LEAVING_TIRED if tired else EXCLUDED_WHEN_LEAVING
    )
