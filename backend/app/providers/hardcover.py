import asyncio
import re
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Any

import httpx
from pydantic import BaseModel, RootModel, ValidationError

from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import BookGenre
from app.schemas.candidate import BookCandidate

BASE_URL = "https://api.hardcover.app"
GRAPHQL_PATH = "/v1/graphql"
WEBSITE_URL = "https://hardcover.app/books"

# Longest time to wait for one Hardcover answer.
REQUEST_TIMEOUT_SECONDS = 10

# Most read books of a genre to look at. Hardcover gives at most 25 on a page.
PAGES = 4
PAGE_SIZE = 25

# The lists change slowly, and reading one takes several requests.
CACHE_SECONDS = 24 * 60 * 60

# The free plan allows 10 requests at once and 60 a minute. Hardcover counts every
# search in a query as a request.
MAX_BURST = 10
REQUESTS_PER_SECOND = 1
MAX_WAIT_SECONDS = 15  # when many people ask at once, the category stays empty

# Readers add the genres, so one vote can be a mistake (Harry Potter: self-help).
MIN_GENRE_VOTES = 2
# ...and a book's own genres have many more votes than its side genres.
MIN_GENRE_SHARE = 0.25

MAX_OVERVIEW_LENGTH = 700

# Hardcover's names of our genres, checked with: uv run python -m scripts.try_books
GENRE_TAGS: dict[BookGenre, str] = {
    BookGenre.FANTASY: "Fantasy",
    BookGenre.SCIENCE_FICTION: "Science Fiction",
    BookGenre.ROMANCE: "Romance",
    BookGenre.MYSTERY: "Mystery",
    BookGenre.THRILLER: "Thriller",
    BookGenre.HORROR: "Horror",
    BookGenre.HUMOR: "Humor",
    BookGenre.ADVENTURE: "Adventure",
    BookGenre.CLASSICS: "Classics",
    BookGenre.HISTORICAL_FICTION: "Historical Fiction",
    BookGenre.LITERARY_FICTION: "Literary Fiction",
    BookGenre.MAGICAL_REALISM: "Magical Realism",
    BookGenre.YOUNG_ADULT: "Young Adult",
    BookGenre.POETRY: "Poetry",
    BookGenre.MEMOIR: "Memoir",
    BookGenre.HISTORY: "History",
    BookGenre.PHILOSOPHY: "Philosophy",
    BookGenre.PSYCHOLOGY: "Psychology",
    BookGenre.SELF_HELP: "Self-Help",
}

# Readers' content warnings of each theme, in lower case.
THEME_WARNINGS: dict[SensitiveTheme, frozenset[str]] = {
    SensitiveTheme.SUICIDE: frozenset(
        {"suicide", "suicide attempt", "suicidal thoughts", "suicidal ideation"}
    ),
    SensitiveTheme.SELF_HARM: frozenset({"self harm", "self-harm"}),
    SensitiveTheme.EATING_DISORDER: frozenset({"eating disorder", "eating disorders"}),
    SensitiveTheme.GRIEF: frozenset(
        {"grief", "death of parent", "child death", "death of a friend"}
        | {"death of a lover", "miscarriage"}
    ),
    SensitiveTheme.TERMINAL_ILLNESS: frozenset({"terminal illness", "cancer"}),
    SensitiveTheme.ABUSE: frozenset(
        {"rape", "sexual assault", "sexual violence", "sexual abuse", "pedophilia"}
        | {"child abuse", "domestic abuse", "domestic violence", "incest"}
    ),
    SensitiveTheme.ADDICTION: frozenset(
        {"addiction", "alcoholism", "drug abuse", "drug addiction"}
    ),
}
# One vote is enough for these. Other themes need two: single votes are often about
# a side event, and would leave out most well-known books.
SEVERE_THEMES = frozenset(
    {SensitiveTheme.SUICIDE, SensitiveTheme.SELF_HARM, SensitiveTheme.EATING_DISORDER}
)
MIN_THEME_VOTES = 2

# Hardcover's search is much faster than its database for "most read in a genre".
_SEARCH = """
  page%d: search(
    query: $genre, query_type: "Book", fields: "genres", weights: "1", typos: "0",
    sort: "users_count:desc", per_page: %d, page: %d
  ) { ids }
"""
SEARCH_QUERY = (
    "query Search($genre: String!) {"
    + "".join(_SEARCH % (page, PAGE_SIZE, page) for page in range(1, PAGES + 1))
    + "}"
)
# cached_tags has the votes for every genre and mood.
DETAILS_QUERY = """
query Details($ids: [Int!]!) {
  books(where: {id: {_in: $ids}}, order_by: {users_count: desc}) {
    id slug title description release_year compilation cached_tags
    contributions(order_by: {id: asc}) { contribution author { name } }
    book_series(where: {featured: {_eq: true}}, limit: 1) { position }
    editions(
      where: {language: {code2: {_eq: "tr"}}}, order_by: {users_count: desc}, limit: 1
    ) { title }
  }
}
"""


class HardcoverError(Exception):
    """Raised when Hardcover cannot return a valid answer."""


# --- Hardcover answer shapes (only the fields we use) ---


class _Search(BaseModel):
    ids: list[int] | None = None  # null when the search failed


class _Author(BaseModel):
    name: str


class _Contribution(BaseModel):
    contribution: str | None = None  # empty for the author, else e.g. "Illustrator"
    author: _Author | None = None


class _Series(BaseModel):
    position: float | None = None


class _Edition(BaseModel):
    title: str | None = None


class _Tag(BaseModel):
    tag: str
    count: int = 0


class _Book(BaseModel):
    id: int
    slug: str
    title: str
    description: str | None = None
    release_year: int | None = None
    compilation: bool | None = None
    cached_tags: dict[str, list[_Tag]] = {}
    contributions: list[_Contribution] = []
    book_series: list[_Series] = []
    editions: list[_Edition] = []  # the most read Turkish one, if any


class _BookData(BaseModel):
    books: list[_Book]


class _SearchData(RootModel[dict[str, _Search]]):
    """The pages by name."""


class _Answer[T](BaseModel):
    data: T  # missing when there are errors


def create_http_client(
    token: str, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Return an HTTP client set up for Hardcover.

    Pass a transport only in tests, to answer requests without the network.
    """
    token = re.sub(r"^bearer\s+", "", token.strip(), flags=re.IGNORECASE)
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {token}", "User-Agent": "beni-ne-kurtarir"},
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    )


class _Throttle:
    """Makes requests wait so that we stay below Hardcover's limits."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._free = float(MAX_BURST)  # below 0: requests already promised a turn
        self._updated = clock()

    async def wait(self, requests: int) -> None:
        now = self._clock()
        refilled = self._free + (now - self._updated) * REQUESTS_PER_SECOND
        free = min(MAX_BURST, refilled) - requests
        delay = max(0.0, -free / REQUESTS_PER_SECOND)
        if delay > MAX_WAIT_SECONDS:
            raise HardcoverError("Too many Hardcover requests at once")
        self._free, self._updated = free, now
        if delay:
            await asyncio.sleep(delay)


class HardcoverClient:
    """Reads the most read books of a genre from the Hardcover API."""

    def __init__(
        self, http: httpx.AsyncClient, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._http = http
        self._clock = clock
        self._throttle = _Throttle(clock)
        self._cache: dict[BookGenre, tuple[float, list[BookCandidate]]] = {}
        # Two people who need the same genre at once share one search.
        self._locks: defaultdict[BookGenre, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def popular_books(self, genre: BookGenre) -> list[BookCandidate]:
        """Return books that clearly belong to the genre, most read first.

        Box sets and later books of a series are left out.
        """
        async with self._locks[genre]:
            cached = self._cache.get(genre)
            if cached and self._clock() - cached[0] < CACHE_SECONDS:
                return cached[1]
            books = await self._search(GENRE_TAGS[genre])
            self._cache[genre] = (self._clock(), books)
            return books

    async def _search(self, tag: str) -> list[BookCandidate]:
        await self._throttle.wait(PAGES + 1)
        pages = await self._query(SEARCH_QUERY, {"genre": tag}, _SearchData)
        ids: list[int] = []
        for page in pages.root.values():
            if page.ids is None:
                raise HardcoverError(f"Hardcover search failed ({tag})")
            ids += page.ids
        details = await self._query(DETAILS_QUERY, {"ids": ids}, _BookData)
        return [
            _candidate(book)
            for book in details.books
            if _has_genre(book, tag) and not book.compilation and _starts_series(book)
        ]

    async def _query[T: BaseModel](
        self, query: str, variables: dict[str, Any], schema: type[T]
    ) -> T:
        try:
            response = await self._http.post(
                GRAPHQL_PATH, json={"query": query, "variables": variables}
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise HardcoverError(f"Hardcover request failed ({status})") from error
        except httpx.HTTPError as error:  # network problems and timeouts
            raise HardcoverError("Could not reach Hardcover") from error
        try:
            # GraphQL reports its errors with status 200 and no "data".
            answer = _Answer[schema].model_validate_json(response.content)  # type: ignore[valid-type]
        except ValidationError as error:
            raise HardcoverError("Unexpected answer from Hardcover") from error
        return answer.data


def _themes(book: _Book) -> list[str]:
    """Heavy themes that readers warn about. Many books have no warnings at all."""
    warnings = {
        tag.tag.lower(): tag.count
        for tag in book.cached_tags.get("Content Warning", [])
    }
    themes: list[str] = []
    for theme, names in THEME_WARNINGS.items():
        votes = sum(warnings.get(name, 0) for name in names)
        if votes >= (1 if theme in SEVERE_THEMES else MIN_THEME_VOTES):
            themes.append(theme)
    return themes


def _has_genre(book: _Book, tag: str) -> bool:
    votes = {genre.tag: genre.count for genre in book.cached_tags.get("Genre", [])}
    most = max(votes.values(), default=0)
    return votes.get(tag, 0) >= max(MIN_GENRE_VOTES, most * MIN_GENRE_SHARE)


def _starts_series(book: _Book) -> bool:
    position = book.book_series[0].position if book.book_series else None
    return position is None or position <= 1


def _candidate(book: _Book) -> BookCandidate:
    turkish = (book.editions[0].title or "").strip(" =") if book.editions else ""
    overview = _shorten(book.description or "")
    return BookCandidate(
        key=str(book.id),
        title=turkish or book.title,
        original_title=book.title,
        has_turkish_edition=bool(turkish),
        author=_author(book.contributions),
        year=book.release_year,
        genres=[tag for tag in _top_tags(book, "Genre") if _has_genre(book, tag)],
        moods=_top_tags(book, "Mood"),
        overview=overview,
        # Almost every description is in English; the LLM translates any language.
        overview_in_english=bool(overview) and not _is_turkish(overview),
        image_url=None,  # covers come from Google Books
        url=f"{WEBSITE_URL}/{book.slug}",
        source="hardcover",
        themes=_themes(book),
    )


def _author(contributions: Sequence[_Contribution]) -> str:
    people = [c for c in contributions if c.author]
    writers = [c for c in people if c.contribution in (None, "", "Author")]
    first = next(iter(writers or people), None)
    return first.author.name if first and first.author else ""


def _top_tags(book: _Book, category: str) -> list[str]:
    tags = sorted(book.cached_tags.get(category, []), key=lambda t: -t.count)
    return [tag.tag for tag in tags[:6]]


def _shorten(text: str) -> str:
    """Cut a long description after a sentence: it is translated and shown."""
    text = re.sub(r"<[^>]+>|(--\s*)?https?://\S+", " ", text)  # tags and links
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= MAX_OVERVIEW_LENGTH:
        return text
    cut = text[:MAX_OVERVIEW_LENGTH]
    end = max(cut.rfind(mark) for mark in (". ", "! ", "? "))
    return cut[: end + 1] if end > 0 else cut.rsplit(" ", 1)[0] + "…"


def _is_turkish(text: str) -> bool:
    return any(char in text for char in "ğışİĞŞ")
