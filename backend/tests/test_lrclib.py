import asyncio

import httpx
import pytest

from app.providers import lrclib
from app.providers.lrclib import LrclibClient, LrclibError
from app.providers.matching import same_artist

pytestmark = pytest.mark.anyio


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


async def test_requests_name_the_app() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[])

    http = lrclib.create_http_client(httpx.MockTransport(handler))
    await LrclibClient(http, pause=0).lyrics("Hande Yener", "Kırmızı")

    assert requests[0].headers["User-Agent"] == lrclib.USER_AGENT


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


@pytest.mark.parametrize(
    ("headers", "seconds"),
    [
        ({"Retry-After": "20"}, 20),
        ({}, lrclib.DEFAULT_RETRY_SECONDS),
        ({"Retry-After": "soon"}, lrclib.DEFAULT_RETRY_SECONDS),
    ],
)
async def test_nothing_is_sent_while_lrclib_asks_to_wait(
    headers: dict[str, str], seconds: int
) -> None:
    now = 1000.0
    answers = [
        httpx.Response(429, headers=headers),
        httpx.Response(200, json=[record("Hande Yener", "Kırmızı", "words")]),
    ]
    http = lrclib.create_http_client(httpx.MockTransport(lambda _: answers.pop(0)))
    client = LrclibClient(http, pause=0, clock=lambda: now)

    with pytest.raises(LrclibError):
        await client.lyrics("Hande Yener", "Kırmızı")
    now += seconds - 1
    with pytest.raises(LrclibError, match="wait"):
        await client.lyrics("Hande Yener", "Kırmızı")
    assert len(answers) == 1  # the second request was not sent

    now += 1 + seconds * lrclib.MAX_JITTER
    assert await client.lyrics("Hande Yener", "Kırmızı") == "words"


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
