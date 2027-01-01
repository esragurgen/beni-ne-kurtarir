import httpx
from pydantic import BaseModel, ValidationError

from app.providers.matching import plain, same_artist, same_title
from app.schemas.candidate import MAX_KEY_LENGTH, MusicCandidate

BASE_URL = "https://api.deezer.com"

# Longest time to wait for one Deezer answer.
REQUEST_TIMEOUT_SECONDS = 10

MAX_SEARCH_RESULTS = 10


class DeezerError(Exception):
    """Raised when Deezer cannot return a valid answer."""


# --- Deezer answer shapes (only the fields we use) ---


class _Artist(BaseModel):
    name: str


class _Album(BaseModel):
    cover_big: str | None = None


class _Track(BaseModel):
    id: int
    title: str
    link: str
    readable: bool = False  # False when it cannot be played
    explicit_lyrics: bool = False
    artist: _Artist
    album: _Album


class _TrackPage(BaseModel):
    data: list[_Track]


def create_http_client(
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.AsyncClient:
    """Return an HTTP client set up for Deezer, which needs no key.

    Pass a transport only in tests, to answer requests without the network.
    """
    return httpx.AsyncClient(
        base_url=BASE_URL, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
    )


class DeezerClient:
    """Finds songs on Deezer, whose player plays a preview of them."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def find(self, artist: str, title: str) -> MusicCandidate | None:
        """Return the song if Deezer has it and it is playable and not explicit."""
        params = {"q": f"{artist} {title}", "limit": str(MAX_SEARCH_RESULTS)}
        tracks = [
            track
            for track in await self._search(params)
            if track.readable
            and not track.explicit_lyrics
            and same_title(track.title, title)
            and same_artist(track.artist.name, artist)
        ]
        # Prefer the original to a live version or a remix; then Deezer's order.
        best = min(tracks, key=lambda t: plain(t.title) != plain(title), default=None)
        if best is None:
            return None
        return MusicCandidate(
            key=song_key(artist, title),
            deezer_id=best.id,
            title=best.title,
            artist=best.artist.name,
            year=None,  # not in the search answer
            image_url=best.album.cover_big,
            url=best.link,
        )

    async def _search(self, params: dict[str, str]) -> list[_Track]:
        try:
            response = await self._http.get("/search", params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise DeezerError(f"Deezer request failed ({status})") from error
        except httpx.HTTPError as error:  # network problems and timeouts
            raise DeezerError("Could not reach Deezer") from error
        try:
            # Deezer reports its errors (quota) with status 200 and no "data",
            # so they end up here too.
            return _TrackPage.model_validate_json(response.content).data
        except ValidationError as error:
            raise DeezerError("Unexpected answer from Deezer") from error


def song_key(artist: str, title: str) -> str:
    """Name a song as the LLM did.

    The LLM gets the keys of seen songs, and Deezer's own data must not go to an LLM.
    """
    return f"{artist} - {title}"[:MAX_KEY_LENGTH]
