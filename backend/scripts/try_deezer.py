"""Check that every mood's Deezer playlist still exists and has enough songs.

Run from the backend folder (no key needed):

    uv run python -m scripts.try_deezer
"""

import asyncio
import io
import sys

from app.providers.deezer import DeezerClient, DeezerError, create_http_client
from app.schemas.analysis import MusicMood

MIN_SONGS = 20


async def check(client: DeezerClient, mood: MusicMood) -> str:
    try:
        songs = await client.tracks(mood)
    except DeezerError as error:
        return f"PROBLEM {mood}: {error}"
    status = "OK     " if len(songs) >= MIN_SONGS else "PROBLEM"
    sample = "; ".join(f"{s.artist} - {s.title}" for s in songs[:3])
    return f"{status} {mood}: {len(songs)} songs, e.g. {sample}"


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    async with create_http_client() as http:
        client = DeezerClient(http)
        for line in await asyncio.gather(*(check(client, m) for m in MusicMood)):
            print(line)


if __name__ == "__main__":
    asyncio.run(main())
