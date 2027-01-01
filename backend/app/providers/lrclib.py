import asyncio
import random
import time
from collections.abc import Callable

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.providers.matching import same_artist, same_title

BASE_URL = "https://lrclib.net/api"

# LRCLIB requires the name, the version and a link of the app in every request.
USER_AGENT = "beni-ne-kurtarir v1.0 (https://beni-ne-kurtarir.onrender.com)"

# Longest time to wait for one LRCLIB answer.
REQUEST_TIMEOUT_SECONDS = 4

# LRCLIB asks clients to send requests one by one, with a short pause between them.
PAUSE_SECONDS = 0.2

# How long to send nothing after "too many requests" if LRCLIB does not say it.
DEFAULT_RETRY_SECONDS = 60
# LRCLIB asks for a random extra delay, so that clients do not all return at once.
MAX_JITTER = 0.3


class LrclibError(Exception):
    """Raised when LRCLIB cannot return a valid answer."""


class _Record(BaseModel):
    trackName: str
    artistName: str
    plainLyrics: str | None = None  # None for instrumental songs


_RECORDS = TypeAdapter(list[_Record])


def create_http_client(
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.AsyncClient:
    """Return an HTTP client set up for LRCLIB, which needs no key.

    Pass a transport only in tests, to answer requests without the network.
    """
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    )


class LrclibClient:
    """Finds the lyrics of a known song.

    Lyrics belong to their owners: they are only read to check if a song suits the
    user. Never save, log or show them.
    """

    def __init__(
        self,
        http: httpx.AsyncClient,
        pause: float = PAUSE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http
        self._pause = pause
        self._clock = clock
        self._one_by_one = asyncio.Lock()  # shared by all visitors
        self._blocked_until = 0.0  # clock time when requests are allowed again

    async def lyrics(self, artist: str, title: str) -> str | None:
        """Return the lyrics, or None if LRCLIB does not have them."""
        params = {"artist_name": artist, "track_name": title}
        async with self._one_by_one:
            if self._clock() < self._blocked_until:
                # The visitor does not wait: the song is left out instead.
                raise LrclibError("LRCLIB asked us to wait")
            try:
                response = await self._http.get("/search", params=params)
                response.raise_for_status()
            except httpx.HTTPStatusError as error:
                status = error.response.status_code
                if status == httpx.codes.TOO_MANY_REQUESTS:
                    self._blocked_until = self._clock() + _delay(error.response)
                raise LrclibError(f"LRCLIB request failed ({status})") from error
            except httpx.HTTPError as error:  # network problems and timeouts
                raise LrclibError("Could not reach LRCLIB") from error
            finally:
                await asyncio.sleep(self._pause)
        try:
            records = _RECORDS.validate_json(response.content)
        except ValidationError:
            # Not chained: the details of this error have parts of the lyrics.
            raise LrclibError("Unexpected answer from LRCLIB") from None
        for record in records:
            if (
                record.plainLyrics
                and same_title(record.trackName, title)
                and same_artist(record.artistName, artist)
            ):
                return record.plainLyrics
        return None


def _delay(response: httpx.Response) -> float:
    """Seconds to wait after "too many requests"."""
    value = response.headers.get("Retry-After", "")
    seconds = int(value) if value.isdecimal() else DEFAULT_RETRY_SECONDS
    return seconds * (1 + random.uniform(0, MAX_JITTER))
