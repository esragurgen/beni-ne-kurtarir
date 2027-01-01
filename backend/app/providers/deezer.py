import asyncio
import logging

import httpx
from pydantic import BaseModel, ValidationError

from app.providers.matching import plain, same_artist, same_title
from app.schemas.analysis import MusicMood
from app.schemas.candidate import MusicCandidate

logger = logging.getLogger(__name__)

BASE_URL = "https://api.deezer.com"

# Longest time to wait for one Deezer answer.
REQUEST_TIMEOUT_SECONDS = 10

# Most tracks to read from one playlist.
MAX_TRACKS = 200

MAX_SEARCH_RESULTS = 10

# Hand-picked playlists, checked with: uv run python -m scripts.try_deezer
MOOD_PLAYLIST_IDS: dict[MusicMood, tuple[int, ...]] = {
    # Made by Deezer's own editors
    MusicMood.CALM: (1910344822,),  # Relaxation
    MusicMood.CALM_PIANO: (4590807924,),  # Calm Piano
    MusicMood.LOFI: (3338949242,),  # chill lofi
    MusicMood.SOFT_JAZZ: (1914526462,),  # Chill Jazz
    MusicMood.ACOUSTIC: (1904124402,),  # Cozy Acoustic
    MusicMood.NOSTALGIC: (1927928822,),  # Mellow Days
    MusicMood.DREAMY: (8825964962,),  # daydream
    MusicMood.MELANCHOLIC: (1911334042,),  # sadness ++
    MusicMood.ROMANTIC: (5163340024,),  # romance <3
    MusicMood.FEEL_GOOD: (4485213484,),  # Feel Good Soul
    MusicMood.ENERGETIC: (2113355604,),  # Feel Good Dance
    MusicMood.MOTIVATIONAL: (7421024704,),  # Motivation Classics
    # Made by Deezer users: the owner may change or delete them
    MusicMood.TURKISH_POP: (
        10726924142,  # 90'lar Türkçe Pop (Hareketli)
        8854243962,  # 2010'lar Türkçe Pop Hareketli
    ),
    MusicMood.TURKISH_ROCK: (1450482795,),  # Türkçe Rock Şarkılar (Filtr Turkey)
    MusicMood.TURKISH_ACOUSTIC: (8818090902,),  # Türkçe Akustik & Sakin şarkılar
}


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
    rank: int = 0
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
    """Reads playlists and finds songs on Deezer."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def tracks(self, mood: MusicMood) -> list[MusicCandidate]:
        """Return the playable, non-explicit songs of the mood's playlists.

        One playlist that cannot be read is skipped if the mood has another one.
        """
        results = await asyncio.gather(
            *(self.playlist_tracks(number, mood) for number in MOOD_PLAYLIST_IDS[mood]),
            return_exceptions=True,
        )
        songs: dict[str, MusicCandidate] = {}
        errors: list[DeezerError] = []
        for result in results:
            if isinstance(result, DeezerError):
                errors.append(result)
            elif isinstance(result, BaseException):
                raise result
            else:
                songs.update((song.key, song) for song in result)
        if len(errors) == len(results):
            raise errors[0]
        for error in errors:
            logger.warning("Deezer playlist skipped: %s", error)
        return list(songs.values())

    async def playlist_tracks(
        self, playlist_id: int, mood: MusicMood
    ) -> list[MusicCandidate]:
        """Return the playable, non-explicit tracks of one playlist."""
        path = f"/playlist/{playlist_id}/tracks"
        return await self._songs(path, {"limit": str(MAX_TRACKS)}, mood)

    async def find(self, artist: str, title: str) -> MusicCandidate | None:
        """Return the song if Deezer has it and it is playable and not explicit."""
        params = {"q": f"{artist} {title}", "limit": str(MAX_SEARCH_RESULTS)}
        songs = [
            song
            for song in await self._songs("/search", params, mood=None)
            if same_title(song.title, title) and same_artist(song.artist, artist)
        ]
        # Prefer the original to a live version or a remix; then Deezer's order.
        return min(songs, key=lambda s: plain(s.title) != plain(title), default=None)

    async def _songs(
        self, path: str, params: dict[str, str], mood: MusicMood | None
    ) -> list[MusicCandidate]:
        try:
            response = await self._http.get(path, params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise DeezerError(f"Deezer request failed ({status})") from error
        except httpx.HTTPError as error:  # network problems and timeouts
            raise DeezerError("Could not reach Deezer") from error
        try:
            # Deezer reports its errors (quota, deleted playlist) with status 200
            # and no "data", so they end up here too.
            page = _TrackPage.model_validate_json(response.content)
        except ValidationError as error:
            raise DeezerError(f"Unexpected answer from Deezer ({path})") from error
        return [
            MusicCandidate(
                key=str(track.id),
                deezer_id=track.id,
                title=track.title,
                artist=track.artist.name,
                year=None,  # not in the playlist answer
                image_url=track.album.cover_big,
                url=track.link,
                mood=mood,
                rank=track.rank,
            )
            for track in page.data
            if track.readable and not track.explicit_lyrics
        ]
