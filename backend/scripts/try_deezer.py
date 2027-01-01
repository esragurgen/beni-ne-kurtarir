"""Check that every Deezer playlist still exists and has enough songs.

Run from the backend folder (no key needed):

    uv run python -m scripts.try_deezer
"""

import asyncio
import io
import sys

from app.providers.deezer import (
    MOOD_PLAYLIST_IDS,
    DeezerClient,
    DeezerError,
    create_http_client,
)
from app.schemas.analysis import MusicMood

MIN_SONGS = 20


async def check(client: DeezerClient, mood: MusicMood, playlist_id: int) -> str:
    try:
        songs = await client.playlist_tracks(playlist_id, mood)
    except DeezerError as error:
        return f"PROBLEM {mood} ({playlist_id}): {error}"
    status = "OK     " if len(songs) >= MIN_SONGS else "PROBLEM"
    sample = "; ".join(f"{s.artist} - {s.title}" for s in songs[:3])
    return f"{status} {mood} ({playlist_id}): {len(songs)} songs, e.g. {sample}"


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    async with create_http_client() as http:
        client = DeezerClient(http)
        checks = [
            check(client, mood, playlist_id)
            for mood, playlist_ids in MOOD_PLAYLIST_IDS.items()
            for playlist_id in playlist_ids
        ]
        for line in await asyncio.gather(*checks):
            print(line)


if __name__ == "__main__":
    asyncio.run(main())
