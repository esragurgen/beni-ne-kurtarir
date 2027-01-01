import random
from typing import Any

import httpx
import pytest

from app.providers.base import ContentProvider
from app.providers.deezer import (
    MOOD_PLAYLIST_IDS,
    DeezerClient,
    DeezerError,
    create_http_client,
)
from app.providers.music import MAX_CANDIDATES, MusicProvider
from app.rules.music import EXCLUDED_WHEN_LEAVING, FALLBACK_MOOD, music_moods
from app.schemas.analysis import EmotionAnalysis, MusicMood, Need
from app.schemas.answers import Direction, Origin, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA

pytestmark = pytest.mark.anyio

STAY = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
LEAVE = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.EVENING)


def make(*moods: MusicMood, need: Need = Need.COMFORT) -> EmotionAnalysis:
    data = ANALYSIS_DATA | {"need": need, "music": {"moods": list(moods)}}
    return EmotionAnalysis.model_validate(data)


def track(id: int, artist: str = "", **changes: Any) -> dict[str, Any]:
    return {
        "id": id,
        "title": f"Song {id}",
        "link": f"https://www.deezer.com/track/{id}",
        "readable": True,
        "explicit_lyrics": False,
        "artist": {"name": artist or f"Artist {id}"},
        "album": {"cover_big": f"https://img/{id}.jpg"},
    } | changes


def make_client(playlists: dict[MusicMood, object]) -> DeezerClient:
    """A Deezer that knows only the first playlist of these moods.

    Others answer like a deleted one.
    """
    return make_client_by_id(
        {MOOD_PLAYLIST_IDS[mood][0]: body for mood, body in playlists.items()}
    )


def make_client_by_id(playlists: dict[int, object]) -> DeezerClient:
    by_path = {f"/playlist/{id}/tracks": body for id, body in playlists.items()}
    missing = {"error": {"type": "DataException", "message": "no data", "code": 800}}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=by_path.get(request.url.path, missing))

    return DeezerClient(create_http_client(httpx.MockTransport(handler)))


# --- rules ---


@pytest.mark.parametrize("sad", [MusicMood.MELANCHOLIC, MusicMood.TURKISH_ACOUSTIC])
def test_sad_music_is_only_for_staying(sad: MusicMood) -> None:
    analysis = make(sad, MusicMood.CALM)

    assert music_moods(analysis, STAY) == [sad, MusicMood.CALM]
    assert music_moods(analysis, LEAVE) == [MusicMood.CALM]


@pytest.mark.parametrize("need", list(Need))
def test_fallback_mood_is_allowed_for_every_need(need: Need) -> None:
    moods = music_moods(make(MusicMood.MELANCHOLIC, need=need), LEAVE)

    assert moods == [FALLBACK_MOOD[need]]
    assert moods[0] not in EXCLUDED_WHEN_LEAVING


def test_every_mood_has_its_own_playlist() -> None:
    assert set(MOOD_PLAYLIST_IDS) == set(MusicMood)
    ids = [id for playlist_ids in MOOD_PLAYLIST_IDS.values() for id in playlist_ids]
    assert all(MOOD_PLAYLIST_IDS.values())
    assert len(set(ids)) == len(ids)


def with_origins(answers: UserAnswers, *origins: Origin) -> UserAnswers:
    return answers.model_copy(update={"music_origins": list(origins)})


def test_origin_replaces_moods_by_the_closest_one() -> None:
    analysis = make(MusicMood.ENERGETIC, MusicMood.TURKISH_ACOUSTIC)
    turkish, foreign = Origin.TURKISH, Origin.FOREIGN

    assert music_moods(analysis, with_origins(STAY, turkish)) == [
        MusicMood.TURKISH_POP,
        MusicMood.TURKISH_ACOUSTIC,
    ]
    assert music_moods(analysis, with_origins(STAY, foreign)) == [
        MusicMood.ENERGETIC,
        MusicMood.ACOUSTIC,
    ]
    assert music_moods(analysis, with_origins(STAY, foreign, turkish)) == [
        MusicMood.TURKISH_POP,
        MusicMood.ENERGETIC,
        MusicMood.TURKISH_ACOUSTIC,
        MusicMood.ACOUSTIC,
    ]


@pytest.mark.parametrize("mood", list(MusicMood))
@pytest.mark.parametrize("origin", list(Origin))
def test_origin_filter_always_leaves_an_allowed_mood(
    mood: MusicMood, origin: Origin
) -> None:
    moods = music_moods(make(mood), with_origins(LEAVE, origin))

    assert moods
    assert not set(moods) & EXCLUDED_WHEN_LEAVING
    assert all(("turkish" in m) is (origin is Origin.TURKISH) for m in moods)


# --- client ---


async def test_track_fields_are_read() -> None:
    client = make_client({MusicMood.CALM: {"data": [track(1, "Sezen Aksu")]}})

    [song] = await client.tracks(MusicMood.CALM)

    assert (song.deezer_id, song.title, song.artist) == (1, "Song 1", "Sezen Aksu")
    assert song.url == "https://www.deezer.com/track/1"
    assert song.image_url == "https://img/1.jpg"
    assert song.mood is MusicMood.CALM


async def test_explicit_and_unplayable_tracks_are_dropped() -> None:
    tracks = [track(1, explicit_lyrics=True), track(2, readable=False), track(3)]
    client = make_client({MusicMood.CALM: {"data": tracks}})

    assert [s.deezer_id for s in await client.tracks(MusicMood.CALM)] == [3]


async def test_playlists_of_one_mood_are_joined_without_repeats() -> None:
    first, second = MOOD_PLAYLIST_IDS[MusicMood.TURKISH_POP]
    client = make_client_by_id(
        {first: {"data": [track(1), track(2)]}, second: {"data": [track(2), track(3)]}}
    )

    songs = await client.tracks(MusicMood.TURKISH_POP)

    assert [song.deezer_id for song in songs] == [1, 2, 3]


async def test_mood_works_with_one_deleted_playlist(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, second = MOOD_PLAYLIST_IDS[MusicMood.TURKISH_POP]
    client = make_client_by_id({second: {"data": [track(3)]}})

    songs = await client.tracks(MusicMood.TURKISH_POP)

    assert [song.deezer_id for song in songs] == [3]
    assert "Deezer playlist skipped" in caplog.text


async def test_error_with_status_200_raises() -> None:
    with pytest.raises(DeezerError):
        await make_client({}).tracks(MusicMood.CALM)


async def test_http_and_network_errors_raise() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        if "limit" in request.url.params:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(500)

    for transport in (
        httpx.MockTransport(fail),
        httpx.MockTransport(lambda _: httpx.Response(500)),
    ):
        with pytest.raises(DeezerError):
            await DeezerClient(create_http_client(transport)).tracks(MusicMood.CALM)


# --- provider ---


async def test_moods_take_turns_with_the_first_mood_first() -> None:
    client = make_client(
        {
            MusicMood.CALM: {"data": [track(i) for i in range(1, 30)]},
            MusicMood.LOFI: {"data": [track(i) for i in range(101, 130)]},
        }
    )
    provider: ContentProvider = MusicProvider(client)

    songs = await provider.search_candidates(make(MusicMood.CALM, MusicMood.LOFI), STAY)

    moods = [s.mood for s in songs if s.category == "music"]
    assert moods == [MusicMood.CALM, MusicMood.LOFI] * (MAX_CANDIDATES // 2)


async def test_songs_change_between_requests() -> None:
    client = make_client({MusicMood.CALM: {"data": [track(i) for i in range(50)]}})
    provider = MusicProvider(client, random.Random(1))

    first = await provider.search_candidates(make(MusicMood.CALM), STAY)
    second = await provider.search_candidates(make(MusicMood.CALM), STAY)

    assert first != second


async def test_one_song_per_artist() -> None:
    tracks = [track(1, "Duman"), track(2, "Duman"), track(3, "MFÖ")]
    provider = MusicProvider(make_client({MusicMood.CALM: {"data": tracks}}))

    songs = await provider.search_candidates(make(MusicMood.CALM), STAY)

    assert sorted(s.artist for s in songs) == ["Duman", "MFÖ"]


async def test_missing_playlist_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    provider = MusicProvider(make_client({MusicMood.LOFI: {"data": [track(1)]}}))

    songs = await provider.search_candidates(make(MusicMood.CALM, MusicMood.LOFI), STAY)

    assert [s.deezer_id for s in songs] == [1]
    assert "Deezer request skipped" in caplog.text


async def test_deezer_down_returns_empty_list() -> None:
    provider = MusicProvider(make_client({}))

    assert await provider.search_candidates(make(MusicMood.CALM), STAY) == []


async def test_seen_songs_are_left_out() -> None:
    tracks = [track(1, "Duman"), track(2, "Duman"), track(3, "MFÖ")]
    provider = MusicProvider(make_client({MusicMood.CALM: {"data": tracks}}))

    songs = await provider.search_candidates(make(MusicMood.CALM), STAY, ["1", "3"])

    assert [s.deezer_id for s in songs] == [2]  # another song by a seen artist is fine


async def test_most_songs_are_popular_ones() -> None:
    # Songs 0-29 are the most played third of the playlist.
    tracks = [track(i, rank=1000 - i) for i in range(90)]
    client = make_client({MusicMood.CALM: {"data": tracks}})
    provider = MusicProvider(client, random.Random(1))

    first = [
        (await provider.search_candidates(make(MusicMood.CALM), STAY))[0].deezer_id
        for _ in range(100)
    ]

    popular = sum(id < 30 for id in first)
    assert 65 <= popular <= 95  # about 80%: lesser known songs still appear
