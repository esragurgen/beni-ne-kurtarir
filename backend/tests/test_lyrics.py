import asyncio
from collections.abc import Sequence

import httpx
import pytest

from app.llm.base import LLMError, LLMLimitError
from app.pipeline import lyrics as lyrics_step
from app.pipeline.lyrics import keep_fitting_songs
from app.providers import lrclib
from app.providers.lrclib import LrclibClient, LrclibError
from app.providers.matching import same_artist
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.candidate import AnyCandidate, MusicCandidate
from app.schemas.recommendation import LyricsVerdict, LyricsVerdicts
from tests.fakes import FakeLLM, make_analysis, make_song

pytestmark = pytest.mark.anyio

ANSWERS = UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING)
PLAYLIST = [make_song(n) for n in (11, 12, 13, 14)]


def verdicts(**fits: bool) -> LyricsVerdicts:
    """verdicts(n1=True, n2=False): the first song fits, the second does not."""
    return LyricsVerdicts(
        verdicts=[LyricsVerdict(number=int(n[1:]), fits=f) for n, f in fits.items()]
    )


async def shown(candidates: Sequence[AnyCandidate], llm: FakeLLM) -> list[str]:
    result = await keep_fitting_songs(candidates, make_analysis(), ANSWERS, llm)
    return [song.key for song in result]


# --- pipeline step ---


async def test_two_fitting_songs_take_turns_with_the_playlists() -> None:
    suggested = [make_song(n, lyrics=f"words {n}") for n in (1, 2, 3, 4)]
    llm = FakeLLM(verdicts=verdicts(n1=False, n2=True, n3=True, n4=True))

    keys = await shown([*suggested, *PLAYLIST], llm)

    assert keys == ["2", "11", "3", "12", "13", "14", "4"]
    # Playlist songs are Deezer's content: the LLM never sees them.
    assert llm.lyrics == [["words 1", "words 2", "words 3", "words 4"]]


@pytest.mark.parametrize(
    "answer",
    [
        LLMError("Gemini request failed (503)"),
        LLMLimitError("The daily LLM limit is reached"),
        verdicts(),  # no answer for the song
        verdicts(n9=True),  # unknown song
        LyricsVerdicts(
            verdicts=[
                LyricsVerdict(number=1, fits=True),
                LyricsVerdict(number=1, fits=False),
            ]
        ),
    ],
)
async def test_unchecked_songs_are_never_shown(
    answer: LyricsVerdicts | Exception,
) -> None:
    llm = FakeLLM(verdicts=answer)

    keys = await shown([make_song(1, lyrics="words"), *PLAYLIST], llm)

    assert keys == ["11", "12", "13", "14"]


async def test_slow_check_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    class SlowLLM(FakeLLM):
        async def check_lyrics(
            self, analysis: EmotionAnalysis, answers: UserAnswers, lyrics: Sequence[str]
        ) -> LyricsVerdicts:
            await asyncio.sleep(5)
            return verdicts(n1=True)

    monkeypatch.setattr(lyrics_step, "CHECK_TIMEOUT_SECONDS", 0.01)

    keys = await shown([make_song(1, lyrics="words"), *PLAYLIST], SlowLLM())

    assert keys == ["11", "12", "13", "14"]


async def test_no_request_without_suggested_songs() -> None:
    llm = FakeLLM()

    assert await shown(PLAYLIST, llm) == ["11", "12", "13", "14"]
    assert llm.lyrics == []


async def test_one_song_per_artist() -> None:
    songs = [
        make_song(1, lyrics="words", artist="Duman"),
        make_song(11, artist="Duman"),
    ]

    assert await shown(songs, FakeLLM(verdicts=verdicts(n1=True))) == ["1"]


def test_lyrics_are_not_in_the_answer_or_the_logs() -> None:
    song = make_song(1, lyrics="secret words")

    assert "secret words" not in song.model_dump_json()
    assert "secret words" not in repr(song)
    assert (
        "lyrics"
        not in MusicCandidate.model_json_schema(mode="serialization")["properties"]
    )


# --- LRCLIB client ---


def record(artist: str, title: str, text: str | None) -> dict[str, object]:
    return {"trackName": title, "artistName": artist, "plainLyrics": text}


def make_client(response: httpx.Response) -> LrclibClient:
    transport = httpx.MockTransport(lambda _: response)
    return LrclibClient(lrclib.create_http_client(transport), pause=0)


async def test_only_lyrics_of_the_same_song_are_used() -> None:
    records = [
        record("Ajda Pekkan", "Kırmızı", "another artist"),
        record("Hande Yener", "Kırmızı Halı", "another song"),
        record("Hande Yener", "Kırmızı", None),
        record("HANDE YENER", "KIRMIZI (Remix)", "right"),
    ]
    client = make_client(httpx.Response(200, json=records))

    assert await client.lyrics("Hande Yener", "Kırmızı") == "right"


async def test_unknown_song_has_no_lyrics() -> None:
    client = make_client(httpx.Response(200, json=[]))

    assert await client.lyrics("Hande Yener", "Kırmızı") is None


@pytest.mark.parametrize(
    "response",
    [httpx.Response(429), httpx.Response(200, json=[{"plainLyrics": "secret words"}])],
)
async def test_lrclib_errors_raise_without_the_lyrics(response: httpx.Response) -> None:
    with pytest.raises(LrclibError) as error:
        await make_client(response).lyrics("Hande Yener", "Kırmızı")

    assert "secret" not in repr(error.value)
    assert error.value.__suppress_context__ or response.status_code == 429


async def test_requests_are_sent_one_by_one() -> None:
    running = most = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01)
        running -= 1
        return httpx.Response(200, json=[])

    http = lrclib.create_http_client(httpx.MockTransport(handler))
    client = LrclibClient(http, pause=0)

    await asyncio.gather(*(client.lyrics("A", str(n)) for n in range(3)))

    assert most == 1


def test_same_artist() -> None:
    assert same_artist("Bob Marley & The Wailers", "Bob Marley")
    assert same_artist("Sezen Aksu", "SEZEN AKSU")
    assert not same_artist("The Black Keys", "Alicia Keys")
    assert not same_artist("", "Sezen Aksu")
