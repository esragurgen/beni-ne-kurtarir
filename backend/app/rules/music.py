"""Business rules for music.

Rules live in code, not in the LLM prompt, so they always apply and can be tested.
"""

import random
from itertools import chain, zip_longest

from app.schemas.analysis import EmotionAnalysis, MusicMood, Need, SongSuggestion
from app.schemas.answers import Direction, Origin, UserAnswers

# Moods that keep the user in a feeling they want to leave.
# The Turkish acoustic playlist is calm, but many of its songs are about breakups.
EXCLUDED_WHEN_LEAVING = frozenset({MusicMood.MELANCHOLIC, MusicMood.TURKISH_ACOUSTIC})

# Used when the rules remove every mood the LLM chose.
FALLBACK_MOOD: dict[Need, MusicMood] = {
    Need.COMFORT: MusicMood.ACOUSTIC,
    Need.DISTRACTION: MusicMood.FEEL_GOOD,
    Need.MOTIVATION: MusicMood.MOTIVATIONAL,
    Need.RELAXATION: MusicMood.CALM,
    Need.LAUGHTER: MusicMood.FEEL_GOOD,
    Need.CATHARSIS: MusicMood.CALM_PIANO,
    Need.CONNECTION: MusicMood.ACOUSTIC,
    Need.INSPIRATION: MusicMood.DREAMY,
    Need.CELEBRATION: MusicMood.FEEL_GOOD,
}


# The closest Turkish mood; the others become TURKISH_ACOUSTIC.
CLOSEST_TURKISH: dict[MusicMood, MusicMood] = {
    MusicMood.FEEL_GOOD: MusicMood.TURKISH_POP,
    MusicMood.ENERGETIC: MusicMood.TURKISH_POP,
    MusicMood.MOTIVATIONAL: MusicMood.TURKISH_ROCK,
}
# The closest foreign mood of every Turkish one.
CLOSEST_FOREIGN: dict[MusicMood, MusicMood] = {
    MusicMood.TURKISH_POP: MusicMood.FEEL_GOOD,
    MusicMood.TURKISH_ROCK: MusicMood.MOTIVATIONAL,
    MusicMood.TURKISH_ACOUSTIC: MusicMood.ACOUSTIC,
}


def music_moods(analysis: EmotionAnalysis, answers: UserAnswers) -> list[MusicMood]:
    """Moods to play for this user, most important first; never empty.

    With an origin filter, moods of the other origin are replaced by the closest
    one. If the user chose both origins, the result has moods of both.
    """
    fallback = FALLBACK_MOOD[analysis.need]
    origins = [origin for origin in Origin if origin in answers.music_origins]
    if not origins:
        return _allowed(analysis.music.moods, answers) or [fallback]

    per_origin = []
    for origin in origins:
        moods = [_closest(mood, origin) for mood in analysis.music.moods]
        # The lively Turkish mood is fine for someone who wants to leave a feeling.
        last = MusicMood.TURKISH_POP if origin is Origin.TURKISH else fallback
        per_origin.append(_allowed(moods, answers) or [last])
    turns = chain(*zip_longest(*per_origin))
    return list(dict.fromkeys(mood for mood in turns if mood is not None))


def suggested_songs(
    analysis: EmotionAnalysis, answers: UserAnswers, rng: random.Random
) -> list[SongSuggestion]:
    """The LLM's songs of the origins the user wants, Turkish and foreign in turns.

    The order is random, because the LLM names the same famous songs first.
    """
    songs = list(analysis.music.songs)
    rng.shuffle(songs)
    wanted = answers.music_origins or list(Origin)
    turkish = [s for s in songs if s.turkish and Origin.TURKISH in wanted]
    foreign = [s for s in songs if not s.turkish and Origin.FOREIGN in wanted]
    turns = chain(*zip_longest(turkish, foreign))
    return [song for song in turns if song is not None]


def _allowed(moods: list[MusicMood], answers: UserAnswers) -> list[MusicMood]:
    if answers.direction is Direction.LEAVE:
        return [mood for mood in moods if mood not in EXCLUDED_WHEN_LEAVING]
    return moods


def _closest(mood: MusicMood, origin: Origin) -> MusicMood:
    """The mood itself if it has this origin, else the closest one that does."""
    if origin is Origin.FOREIGN:
        return CLOSEST_FOREIGN.get(mood, mood)
    if mood in CLOSEST_FOREIGN:  # already Turkish
        return mood
    return CLOSEST_TURKISH.get(mood, MusicMood.TURKISH_ACOUSTIC)
