import re
import unicodedata

import httpx
from pydantic import BaseModel, ValidationError

BASE_URL = "https://www.googleapis.com/books/v1"

# Longest time to wait for one Google Books answer.
REQUEST_TIMEOUT_SECONDS = 6

MAX_RESULTS = 20


class GoogleBooksError(Exception):
    """Raised when Google Books cannot return a valid answer."""


class Volume(BaseModel):
    """What we show from Google Books."""

    image_url: str | None
    url: str


# --- Google Books answer shapes (only the fields we use) ---


class _ImageLinks(BaseModel):
    thumbnail: str | None = None


class _VolumeInfo(BaseModel):
    title: str = ""
    authors: list[str] = []
    imageLinks: _ImageLinks = _ImageLinks()
    infoLink: str


class _Item(BaseModel):
    volumeInfo: _VolumeInfo


class _Volumes(BaseModel):
    items: list[_Item] = []  # missing when nothing is found


def create_http_client(
    api_key: str, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Return an HTTP client set up for Google Books.

    The key goes in a header, so it is never part of a logged URL.
    Pass a transport only in tests, to answer requests without the network.
    """
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"X-goog-api-key": api_key},
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    )


class GoogleBooksClient:
    """Finds the cover and the page of a known book on Google Books."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def find(self, title: str, author: str) -> Volume | None:
        """Return an edition of the book, one with a cover if possible.

        Search results also have other books, so title and author are checked.
        """
        params = {
            "q": f'intitle:"{_clean(_main_title(title))}" inauthor:"{_clean(author)}"',
            "maxResults": str(MAX_RESULTS),
            "printType": "books",
            "country": "TR",  # else Google guesses it from the server's address
        }
        try:
            response = await self._http.get("/volumes", params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise GoogleBooksError(f"Google Books request failed ({status})") from error
        except httpx.HTTPError as error:  # network problems and timeouts
            raise GoogleBooksError("Could not reach Google Books") from error
        try:
            items = _Volumes.model_validate_json(response.content).items
        except ValidationError as error:
            raise GoogleBooksError("Unexpected answer from Google Books") from error

        editions = [
            item.volumeInfo
            for item in items
            if _same_title(item.volumeInfo.title, title)
            and any(_same_person(name, author) for name in item.volumeInfo.authors)
        ]
        # min keeps Google's order between editions that are equally good.
        best = min(
            editions,
            key=lambda e: (e.imageLinks.thumbnail is None, e.title != title),
            default=None,
        )
        if best is None:
            return None
        return Volume(
            image_url=_https(best.imageLinks.thumbnail), url=_https(best.infoLink) or ""
        )


def _clean(text: str) -> str:
    return text.replace('"', " ").strip()


def _https(url: str | None) -> str | None:
    return re.sub(r"^http:", "https:", url) if url else None


def _plain(text: str) -> str:
    """Lower case without accents and punctuation: "İnce Memed!" -> "ince memed"."""
    text = text.replace("ı", "i").replace("İ", "i").lower()
    text = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in text if c.isalnum() or c == " ").split())


def _main_title(title: str) -> str:
    """The title without a subtitle: "Dune: Roman" -> "Dune"."""
    return re.split(r":| [-–—] |\(", title)[0].strip() or title


def _same_title(found: str, wanted: str) -> bool:
    """Only one of the two may have a subtitle that the other lacks.

    "The Lord of the Rings: The Two Towers" is not "The Lord of the Rings: The ...".
    """
    a, b = _plain(found), _plain(wanted)
    return a == b or a == _plain(_main_title(wanted)) or _plain(_main_title(found)) == b


def _same_person(found: str, wanted: str) -> bool:
    """Compare last names: first names may be initials or spelled differently."""
    names, last = _plain(found).split(), _plain(wanted).split()[-1:]
    return bool(last) and last[0] in names
