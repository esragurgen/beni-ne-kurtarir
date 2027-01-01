import asyncio
from collections.abc import Callable, Sequence
from typing import Any

import httpx
import pytest

from app.llm.base import LLMError, LLMLimitError
from app.providers import lrclib, music
from app.providers.base import ContentProvider
from app.providers.deezer import DeezerClient, DeezerError, create_http_client
from app.providers.lrclib import LrclibClient
from app.providers.music import (
    BATCH_SIZE,
    MAX_BATCHES,
    MAX_SEEN_IN_PROMPT,
    MusicProvider,
)
from app.rules.music import allowed_songs, allowed_tones, may_be_shown
from app.schemas.analysis import Emotion, EmotionAnalysis, Need
from app.schemas.answers import Direction, Origin, TimeBudget, UserAnswers
from app.schemas.candidate import MAX_KEY_LENGTH
from app.schemas.recommendation import (
    LyricsTone,
    LyricsVerdict,
    LyricsVerdicts,
    SongSuggestion,
    SongSuggestions,
)
from tests.fakes import FakeLLM, make_analysis

pytestmark = pytest.mark.anyio

STAY = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
LEAVE = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.EVENING)


def suggestion(number: int, turkish: bool = False, artist: str = "") -> SongSuggestion:
    return SongSuggestion(
        artist=artist or f"Artist {number}",
        title=f"Song {number}",
        turkish=turkish,
    )


def suggestions(*numbers: int) -> SongSuggestions:
    return SongSuggestions(songs=[suggestion(n) for n in numbers])


def verdict(number: int, fits: bool, severe: bool = False) -> LyricsVerdict:
    """A verdict for LEAVE: sad songs do not fit."""
    tone = LyricsTone.HAPPY if fits else LyricsTone.SAD
    return LyricsVerdict(number=number, darkest="", severe=severe, tone=tone)


def verdicts(*fits: bool) -> LyricsVerdicts:
    """One verdict for each song, in order."""
    return LyricsVerdicts(verdicts=[verdict(n, f) for n, f in enumerate(fits, start=1)])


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


def make_deezer(
    answer: httpx.Response | Callable[[httpx.Request], httpx.Response],
) -> DeezerClient:
    handler = answer if callable(answer) else lambda _: answer
    return DeezerClient(create_http_client(httpx.MockTransport(handler)))


def make_provider(
    llm: FakeLLM,
    tracks: Sequence[dict[str, Any]],
    without_lyrics: Sequence[str] = (),
    lrclib_down: bool = False,
) -> MusicProvider:
    def lyrics(request: httpx.Request) -> httpx.Response:
        if lrclib_down:
            return httpx.Response(503)
        title = request.url.params["track_name"]
        artist = request.url.params["artist_name"]
        text = None if title in without_lyrics else f"words of {title}"
        record = {"trackName": title, "artistName": artist, "plainLyrics": text}
        return httpx.Response(200, json=[record])

    http = lrclib.create_http_client(httpx.MockTransport(lyrics))
    deezer = make_deezer(httpx.Response(200, json={"data": list(tracks)}))
    return MusicProvider(llm, deezer, LrclibClient(http, pause=0))


@pytest.fixture(autouse=True)
def one_round(monkeypatch: pytest.MonkeyPatch) -> None:
    """Most tests look at one round; FakeLLM suggests the same songs every time."""
    monkeypatch.setattr(music, "MAX_ROUNDS", 1)


async def search(provider: ContentProvider, seen: Sequence[str] = ()) -> list[str]:
    songs = await provider.search_candidates(make_analysis(), LEAVE, seen)
    return [song.key for song in songs]


# --- rules ---


@pytest.mark.parametrize(
    ("origins", "expected"),
    [
        ([], [True, False, True, False]),
        ([Origin.TURKISH, Origin.FOREIGN], [True, False, True, False]),
        ([Origin.TURKISH], [True, True]),
        ([Origin.FOREIGN], [False, False]),
    ],
)
def test_songs_follow_the_origin_filter(
    origins: list[Origin], expected: list[bool]
) -> None:
    songs = [suggestion(n, turkish=n < 2) for n in range(4)]
    answers = STAY.model_copy(update={"music_origins": origins})

    assert [song.turkish for song in allowed_songs(songs, answers)] == expected


HAPPY, MIXED, SAD = LyricsTone.HAPPY, LyricsTone.MIXED, LyricsTone.SAD


@pytest.mark.parametrize(
    ("emotion", "need", "answers", "expected"),
    [
        (Emotion.SADNESS, Need.COMFORT, STAY, (SAD, MIXED, HAPPY)),
        (Emotion.SADNESS, Need.COMFORT, LEAVE, (HAPPY, MIXED)),
        (Emotion.JOY, Need.RELAXATION, STAY, (HAPPY, MIXED)),
        (Emotion.FATIGUE, Need.CELEBRATION, STAY, (HAPPY, MIXED)),
    ],
)
def test_tone_of_the_lyrics_follows_the_feeling(
    emotion: Emotion, need: Need, answers: UserAnswers, expected: tuple[LyricsTone, ...]
) -> None:
    analysis = make_analysis().model_copy(
        update={"primary_emotion": emotion, "need": need}
    )

    assert allowed_tones(analysis, answers) == expected


def test_severe_lyrics_are_left_out_only_for_leaving() -> None:
    severe = verdict(1, fits=False, severe=True)

    assert may_be_shown(severe, (SAD, MIXED, HAPPY), STAY)
    assert not may_be_shown(severe, (SAD, MIXED, HAPPY), LEAVE)


# --- Deezer client ---


async def test_song_fields_are_read() -> None:
    tracks = [track(1, "Ajda Pekkan", title="Gülümse"), track(2, "Sezen Aksu")]
    tracks[1]["title"] = "GÜLÜMSE"
    client = make_deezer(httpx.Response(200, json={"data": tracks}))

    song = await client.find("Sezen Aksu", "Gülümse")

    assert song is not None
    assert (song.deezer_id, song.title, song.artist) == (2, "GÜLÜMSE", "Sezen Aksu")
    assert song.url == "https://www.deezer.com/track/2"
    assert song.image_url == "https://img/2.jpg"
    assert song.key == "Sezen Aksu - Gülümse"  # the LLM's own words, not Deezer's


async def test_original_version_is_preferred() -> None:
    tracks = [track(1, "MFÖ", title="Ele Güne Karşı (Live)"), track(2, "MFÖ")]
    tracks[1]["title"] = "Ele Güne Karşı"
    client = make_deezer(httpx.Response(200, json={"data": tracks}))

    song = await client.find("MFÖ", "Ele Güne Karşı")

    assert song is not None
    assert song.deezer_id == 2


async def test_long_names_still_make_a_valid_key() -> None:
    title = "a" * 300
    tracks = [track(1, "Duman", title=title)]
    client = make_deezer(httpx.Response(200, json={"data": tracks}))

    song = await client.find("Duman", title)

    assert song is not None
    assert len(song.key) == MAX_KEY_LENGTH  # the client sends it back as seen


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(500),
        httpx.Response(200, json={"error": {"message": "Quota limit exceeded"}}),
    ],
)
async def test_bad_answers_raise(answer: httpx.Response) -> None:
    with pytest.raises(DeezerError):
        await make_deezer(answer).find("Duman", "Haberin Yok")


async def test_network_errors_raise() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(DeezerError):
        await make_deezer(refuse).find("Duman", "Haberin Yok")


# --- provider ---


async def test_only_songs_with_fitting_lyrics_are_returned() -> None:
    llm = FakeLLM(songs=suggestions(1, 2, 3), verdicts=verdicts(True, False, True))
    provider = make_provider(llm, [track(1), track(2), track(3)])

    assert await search(provider) == ["Artist 1 - Song 1", "Artist 3 - Song 3"]
    assert llm.lyrics == [["words of Song 1", "words of Song 2", "words of Song 3"]]


async def test_songs_must_be_playable_and_have_lyrics() -> None:
    tracks = [
        track(1, explicit_lyrics=True),
        track(2, readable=False),
        track(3),
        track(4),
    ]
    llm = FakeLLM(songs=suggestions(1, 2, 3, 4, 5), verdicts=verdicts(True))
    provider = make_provider(llm, tracks, without_lyrics=["Song 3"])

    assert await search(provider) == ["Artist 4 - Song 4"]  # 5 is not on Deezer
    assert llm.lyrics == [["words of Song 4"]]


async def test_seen_songs_are_left_out_and_told_to_the_llm() -> None:
    llm = FakeLLM(songs=suggestions(1, 2), verdicts=verdicts(True))
    provider = make_provider(llm, [track(1), track(2)])
    seen = [f"old {n}" for n in range(50)] + ["ARTIST 1 - Song 1!"]

    assert await search(provider, seen) == ["Artist 2 - Song 2"]
    assert llm.seen_songs == [seen[-MAX_SEEN_IN_PROMPT:]]


async def test_one_song_per_artist() -> None:
    songs = [suggestion(1, artist="Duman"), suggestion(2, artist="Duman")]
    llm = FakeLLM(songs=SongSuggestions(songs=songs), verdicts=verdicts(True, True))
    provider = make_provider(llm, [track(1, "Duman"), track(2, "Duman")])

    assert await search(provider) == ["Duman - Song 1"]


class TwoRoundsLLM(FakeLLM):
    """Suggests songs 1-2, then 2-4; only even songs fit."""

    async def suggest_songs(
        self, analysis: EmotionAnalysis, answers: UserAnswers, seen: Sequence[str]
    ) -> SongSuggestions:
        self.seen_songs.append(list(seen))
        return suggestions(1, 2) if len(self.seen_songs) == 1 else suggestions(2, 3, 4)

    async def check_lyrics(self, lyrics: Sequence[str]) -> LyricsVerdicts:
        self.lyrics.append(lyrics)
        return verdicts(*(int(text[-1]) % 2 == 0 for text in lyrics))


async def test_too_few_songs_start_one_more_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(music, "MAX_ROUNDS", 2)
    llm = TwoRoundsLLM()
    provider = make_provider(llm, [track(n) for n in range(1, 5)])

    assert await search(provider) == ["Artist 2 - Song 2", "Artist 4 - Song 4"]
    # The second round knows what was tried, and does not check a song again.
    assert llm.seen_songs == [[], ["Artist 1 - Song 1", "Artist 2 - Song 2"]]
    assert llm.lyrics[1] == ["words of Song 3", "words of Song 4"]


async def test_no_second_round_when_the_first_was_slow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(music, "MAX_ROUNDS", 2)
    monkeypatch.setattr(music, "LAST_ROUND_START_SECONDS", -1)
    llm = TwoRoundsLLM()

    await search(make_provider(llm, [track(1), track(2)]))

    assert len(llm.seen_songs) == 1


async def test_happy_songs_come_first_for_leaving() -> None:
    mixed = verdict(1, True).model_copy(update={"tone": MIXED})
    answer = LyricsVerdicts(verdicts=[mixed, verdict(2, True)])
    llm = FakeLLM(songs=suggestions(1, 2), verdicts=answer)

    keys = await search(make_provider(llm, [track(1), track(2)]))

    assert keys == ["Artist 2 - Song 2", "Artist 1 - Song 1"]


async def test_checked_songs_are_remembered(monkeypatch: pytest.MonkeyPatch) -> None:
    llm = FakeLLM(songs=suggestions(1, 2), verdicts=verdicts(True, False))
    provider = make_provider(llm, [track(1), track(2)])

    assert await search(provider) == await search(provider) == ["Artist 1 - Song 1"]
    assert len(llm.lyrics) == 1

    # The same verdicts are used for somebody who wants to stay in the feeling.
    songs = await provider.search_candidates(make_analysis(), STAY)
    assert len(songs) == 2

    monkeypatch.setattr(music, "MAX_REMEMBERED", 2)
    llm.songs, llm.verdicts = suggestions(3), verdicts(True)
    provider = make_provider(llm, [track(3)])
    provider._verdicts = {"old 1": verdict(1, True), "old 2": verdict(1, True)}
    await search(provider)
    assert list(provider._verdicts) == ["old 2", "Artist 3 - Song 3"]


async def test_checking_stops_when_enough_songs_fit() -> None:
    numbers = range(BATCH_SIZE * 2)
    llm = FakeLLM(songs=suggestions(*numbers), verdicts=verdicts(*[True] * 4))

    songs = await search(make_provider(llm, [track(n) for n in numbers]))

    assert len(songs) == 4
    assert [len(batch) for batch in llm.lyrics] == [BATCH_SIZE]


async def test_next_batch_is_checked_when_too_few_songs_fit() -> None:
    numbers = range(BATCH_SIZE * (MAX_BATCHES + 1))
    llm = FakeLLM(songs=suggestions(*numbers), verdicts=verdicts(True))

    songs = await search(make_provider(llm, [track(n) for n in numbers]))

    assert songs == ["Artist 0 - Song 0", f"Artist {BATCH_SIZE} - Song {BATCH_SIZE}"]
    assert [len(batch) for batch in llm.lyrics] == [BATCH_SIZE] * MAX_BATCHES


async def test_llm_is_told_which_songs_did_not_fit_before() -> None:
    llm = FakeLLM(songs=suggestions(1, 2), verdicts=verdicts(True, False))
    provider = make_provider(llm, [track(1), track(2)])

    await search(provider)
    await search(provider, ["old"])
    await provider.search_candidates(make_analysis(), STAY)  # sad songs fit here

    assert llm.seen_songs == [[], ["Artist 2 - Song 2", "old"], []]


@pytest.mark.parametrize(
    "answer",
    [
        LLMError("Gemini request failed (503)"),
        LLMLimitError("The daily LLM limit is reached"),
        # No songs about suicide for leaving, whatever their tone is.
        LyricsVerdicts(verdicts=[verdict(1, fits=True, severe=True)]),
        LyricsVerdicts(verdicts=[]),  # no answer for the song
        LyricsVerdicts(verdicts=[verdict(9, fits=True)]),  # unknown song
        LyricsVerdicts(verdicts=[verdict(1, fits=True), verdict(1, fits=False)]),
    ],
)
async def test_unchecked_songs_are_never_shown(
    answer: LyricsVerdicts | Exception,
) -> None:
    llm = FakeLLM(songs=suggestions(1), verdicts=answer)

    assert await search(make_provider(llm, [track(1)])) == []


async def test_failed_suggestions_give_no_songs() -> None:
    llm = FakeLLM(songs=LLMError("Gemini request failed (503)"))

    assert await search(make_provider(llm, [track(1)])) == []


async def test_no_check_without_lyrics() -> None:
    llm = FakeLLM(songs=suggestions(1), verdicts=verdicts(True))

    assert await search(make_provider(llm, [track(1)], lrclib_down=True)) == []
    assert llm.lyrics == []


@pytest.mark.parametrize(
    "limit", ["SUGGESTION_TIMEOUT_SECONDS", "CHECK_TIMEOUT_SECONDS"]
)
async def test_slow_llm_is_given_up(
    limit: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    class SlowLLM(FakeLLM):
        async def suggest_songs(
            self, analysis: EmotionAnalysis, answers: UserAnswers, seen: Sequence[str]
        ) -> SongSuggestions:
            await asyncio.sleep(0.05)
            return suggestions(1)

        async def check_lyrics(self, lyrics: Sequence[str]) -> LyricsVerdicts:
            await asyncio.sleep(0.05)
            return verdicts(True)

    provider = make_provider(SlowLLM(), [track(1)])
    assert await search(provider) == ["Artist 1 - Song 1"]

    monkeypatch.setattr(music, limit, 0.01)
    provider = make_provider(SlowLLM(), [track(1)])

    assert await search(provider) == []
