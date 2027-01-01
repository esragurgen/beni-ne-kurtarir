import asyncio
import logging
import random
from collections.abc import Collection, Sequence
from itertools import chain, zip_longest

from app.providers.google_books import GoogleBooksClient, GoogleBooksError, Volume
from app.providers.hardcover import GENRE_TAGS, HardcoverClient, HardcoverError
from app.rules.book import BookRules, book_rules
from app.schemas.analysis import BookGenre, EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate, BookCandidate

logger = logging.getLogger(__name__)

# Books without a Turkish edition only fill the list up to this number, because the
# LLM would otherwise choose them over Turkish ones.
MIN_CANDIDATES = 4

# Books offered from one genre at a time. Small genres such as humor would otherwise
# offer all of their books every time, and the LLM would choose the same ones.
MAX_PER_GENRE = 5

# New suggestions come from this many of the most read books not seen yet, so the
# same feeling does not always get the same books.
POOL_SIZE = 20


class BookProvider:
    """ContentProvider for books: Hardcover finds them, Google Books shows them."""

    llm_selects = True

    def __init__(
        self,
        hardcover: HardcoverClient,
        google: GoogleBooksClient,
        rng: random.Random | None = None,
    ) -> None:
        self._hardcover = hardcover
        self._google = google
        self._rng = rng or random.Random()

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> list[BookCandidate]:
        """Return well-known books of the user's genres, one per author.

        Genres take turns, the most important one first. Books without a Turkish
        edition are used only when there are too few others.
        """
        rules = book_rules(analysis, answers)
        genres = await asyncio.gather(
            *(self._books(genre, rules, seen) for genre in rules.genres)
        )
        by_author: dict[str, BookCandidate] = {}
        for turkish in (True, False):
            pools = [
                self._pool([b for b in books if b.has_turkish_edition is turkish])
                for books in genres
            ]
            for book in chain(*zip_longest(*pools)):
                if book is not None and (turkish or len(by_author) < MIN_CANDIDATES):
                    by_author.setdefault(book.author or book.key, book)
        return list(by_author.values())

    async def complete(self, chosen: Sequence[AnyCandidate]) -> list[AnyCandidate]:
        """Add the cover and the Google Books page to the books that are shown."""
        return list(await asyncio.gather(*(self._with_cover(c) for c in chosen)))

    async def _books(
        self, genre: BookGenre, rules: BookRules, seen: Collection[str]
    ) -> list[BookCandidate]:
        try:
            books = await self._hardcover.popular_books(genre)
        except HardcoverError as error:
            logger.warning("Hardcover request skipped: %s", error)
            return []
        return [b for b in books if b.key not in seen and is_allowed(b, rules)]

    def _pool(self, books: list[BookCandidate]) -> list[BookCandidate]:
        """A few of the most read books, in random order."""
        pool = books[:POOL_SIZE]
        return self._rng.sample(pool, min(MAX_PER_GENRE, len(pool)))

    async def _with_cover(self, book: AnyCandidate) -> AnyCandidate:
        """Look for the Turkish title first, then for the original one."""
        if not isinstance(book, BookCandidate):
            return book
        best: Volume | None = None
        for title in dict.fromkeys([book.title, book.original_title]):
            try:
                found = await self._google.find(title, book.author)
            except GoogleBooksError as error:
                logger.warning("Google Books request skipped: %s", error)
                break
            best = best or found
            if found and found.image_url:
                # The link stays on the Turkish edition when there is one.
                best = Volume(image_url=found.image_url, url=(best or found).url)
                break
        if best is None:
            return book  # the link stays on Hardcover
        return book.model_copy(
            update={"image_url": best.image_url, "url": best.url, "source": "google"}
        )


def is_allowed(book: BookCandidate, rules: BookRules) -> bool:
    """A book of an allowed genre can also be, for example, a horror book."""
    if any(GENRE_TAGS[genre] in book.genres for genre in rules.excluded_genres):
        return False
    return rules.excluded_themes.isdisjoint(book.themes)
