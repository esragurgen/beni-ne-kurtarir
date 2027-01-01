import pytest

from app.providers.tmdb import FILM_GENRE_IDS
from app.rules.film import (
    FALLBACK_GENRE,
    MAX_EPISODE_MINUTES,
    MAX_MOVIE_MINUTES,
    MAX_SHORT_MOVIE_MINUTES,
    FilmSearch,
    excluded_genres,
    film_rules,
    film_searches,
)
from app.schemas.analysis import EmotionAnalysis, Energy, FilmGenre, Need, TitleKind
from app.schemas.answers import Direction, FilmType, Origin, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA

STAY = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
LEAVE = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.EVENING)


def make(
    need: Need = Need.CATHARSIS,
    energy: Energy = Energy.MEDIUM,
    genres: list[FilmGenre] | None = None,
) -> EmotionAnalysis:
    film = ANALYSIS_DATA["film"] | {"genres": genres or [FilmGenre.DRAMA]}
    data = ANALYSIS_DATA | {"need": need, "energy": energy, "film": film}
    return EmotionAnalysis.model_validate(data)


# --- excluded genres ---


@pytest.mark.parametrize("need", list(Need))
@pytest.mark.parametrize("energy", list(Energy))
def test_staying_excludes_nothing(need: Need, energy: Energy) -> None:
    assert excluded_genres(make(need, energy), STAY) == set()


@pytest.mark.parametrize("need", [Need.COMFORT, Need.RELAXATION])
def test_leaving_for_comfort_or_relaxation_excludes_dark_genres(need: Need) -> None:
    assert excluded_genres(make(need), LEAVE) == {
        FilmGenre.CRIME,
        FilmGenre.THRILLER,
        FilmGenre.HORROR,
        FilmGenre.WAR,
    }


def test_leaving_for_laughter_excludes_horror_and_war() -> None:
    assert excluded_genres(make(Need.LAUGHTER), LEAVE) == {
        FilmGenre.HORROR,
        FilmGenre.WAR,
    }


@pytest.mark.parametrize("energy", [Energy.MEDIUM, Energy.HIGH])
def test_leaving_excludes_horror(energy: Energy) -> None:
    assert excluded_genres(make(energy=energy), LEAVE) == {FilmGenre.HORROR}


def test_leaving_with_low_energy_also_excludes_tense_genres() -> None:
    assert excluded_genres(make(energy=Energy.LOW), LEAVE) == {
        FilmGenre.HORROR,
        FilmGenre.THRILLER,
        FilmGenre.WAR,
    }


def test_need_and_direction_rules_add_up() -> None:
    excluded = excluded_genres(make(Need.LAUGHTER, Energy.LOW), LEAVE)

    assert excluded == {FilmGenre.HORROR, FilmGenre.WAR, FilmGenre.THRILLER}


# --- genres to search ---


def test_excluded_genres_are_removed_and_the_order_is_kept() -> None:
    genres = [FilmGenre.THRILLER, FilmGenre.COMEDY, FilmGenre.DRAMA]

    rules = film_rules(make(Need.COMFORT, genres=genres), LEAVE)

    assert rules.genres == [FilmGenre.COMEDY, FilmGenre.DRAMA]
    assert film_rules(make(Need.COMFORT, genres=genres), STAY).genres == genres


def test_fallback_genre_is_used_when_every_genre_is_excluded() -> None:
    genres = [FilmGenre.HORROR, FilmGenre.CRIME]

    rules = film_rules(make(Need.COMFORT, genres=genres), LEAVE)

    assert rules.genres == [FilmGenre.COMEDY]


def test_every_need_has_a_fallback_genre() -> None:
    assert set(FALLBACK_GENRE) == set(Need)


@pytest.mark.parametrize("need", list(Need))
@pytest.mark.parametrize("energy", list(Energy))
@pytest.mark.parametrize("direction", list(Direction))
def test_fallback_genre_is_never_excluded(
    need: Need, energy: Energy, direction: Direction
) -> None:
    answers = UserAnswers(direction=direction, time=TimeBudget.EVENING)

    assert FALLBACK_GENRE[need] not in excluded_genres(make(need, energy), answers)


@pytest.mark.parametrize("genre", FALLBACK_GENRE.values())
def test_fallback_genres_exist_for_tv(genre: FilmGenre) -> None:
    # A short time allows only TV, so the fallback must be a TV genre too.
    assert FILM_GENRE_IDS[genre].tv is not None


# --- time ---


def test_short_time_allows_only_short_episodes() -> None:
    answers = UserAnswers(direction=Direction.STAY, time=TimeBudget.SHORT)

    rules = film_rules(make(), answers)

    assert rules.kinds == {TitleKind.TV}
    assert rules.max_episode_minutes == MAX_EPISODE_MINUTES


def test_medium_time_limits_movie_length() -> None:
    answers = UserAnswers(direction=Direction.STAY, time=TimeBudget.MEDIUM)

    rules = film_rules(make(), answers)

    assert TitleKind.MOVIE in rules.kinds
    assert rules.max_movie_minutes == MAX_MOVIE_MINUTES
    assert rules.max_episode_minutes is None


def test_whole_evening_has_no_limits() -> None:
    rules = film_rules(make(), STAY)

    assert TitleKind.MOVIE in rules.kinds
    assert rules.max_movie_minutes is None
    assert rules.max_episode_minutes is None


# --- filters ---

MOVIE, TV = TitleKind.MOVIE, TitleKind.TV


def filtered(time: TimeBudget = TimeBudget.EVENING, **filters: object) -> UserAnswers:
    return UserAnswers.model_validate(
        {"direction": Direction.STAY, "time": time} | filters
    )


def test_no_filter_searches_movies_and_tv() -> None:
    assert film_searches(STAY) == [FilmSearch(MOVIE), FilmSearch(TV)]


def test_each_type_and_origin_gets_its_own_search() -> None:
    answers = filtered(film_types=["series", "movie"], film_origins=["turkish"])

    assert film_searches(answers) == [
        FilmSearch(MOVIE, FilmType.MOVIE, Origin.TURKISH),
        FilmSearch(TV, FilmType.SERIES, Origin.TURKISH),
    ]


def test_origin_does_not_apply_to_anime_and_kdrama() -> None:
    answers = filtered(
        film_types=["anime", "kdrama"], film_origins=["turkish"], anime_kinds=["tv"]
    )

    assert film_searches(answers) == [
        FilmSearch(TV, FilmType.ANIME),
        FilmSearch(TV, FilmType.KDRAMA),
    ]


def test_anime_without_a_kind_means_both() -> None:
    assert [s.kind for s in film_searches(filtered(film_types=["anime"]))] == [
        MOVIE,
        TV,
    ]


def test_short_time_keeps_movies_only_when_nothing_else_was_chosen() -> None:
    only = filtered(TimeBudget.SHORT, film_types=["movie"])
    both = filtered(TimeBudget.SHORT, film_types=["movie", "series"])

    assert film_rules(make(), only).kinds == {MOVIE}
    assert film_rules(make(), only).max_movie_minutes == MAX_SHORT_MOVIE_MINUTES
    assert film_rules(make(), both).kinds == {TV}
