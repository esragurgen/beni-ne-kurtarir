import random
from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from app.providers.base import ContentProvider
from app.providers.book import MAX_PER_GENRE, MIN_CANDIDATES, BookProvider
from app.providers.google_books import GoogleBooksError, Volume
from app.providers.hardcover import HardcoverError
from app.schemas.analysis import BookGenre
from app.schemas.answers import Direction, UserAnswers
from app.schemas.candidate import AnyCandidate, BookCandidate
from tests.fakes import make_analysis, make_book, make_film

pytestmark = pytest.mark.anyio

STAY = UserAnswers(direction=Direction.STAY)
LEAVE = UserAnswers(direction=Direction.LEAVE)
COVER = Volume(image_url="https://img/1.jpg", url="https://books.google.com/1")
NO_COVER = Volume(image_url=None, url="https://books.google.com/2")


class FakeHardcover:
    def __init__(self, books: Mapping[BookGenre, Sequence[BookCandidate]]) -> None:
        self.books = books

    async def popular_books(self, genre: BookGenre) -> list[BookCandidate]:
        if genre not in self.books:
            raise HardcoverError("down")
        return list(self.books[genre])


class FakeGoogle:
    def __init__(self, volumes: Mapping[str, Volume | Exception]) -> None:
        self.volumes = volumes

    async def find(self, title: str, author: str) -> Volume | None:
        volume = self.volumes.get(title)
        if isinstance(volume, Exception):
            raise volume
        return volume


def make_provider(
    humor: Sequence[BookCandidate] | None = None,
    fantasy: Sequence[BookCandidate] | None = None,
    google: Mapping[str, Volume | Exception] | None = None,
) -> BookProvider:
    """ANALYSIS_DATA asks for humor first, then fantasy. None: the request fails."""
    genres = {BookGenre.HUMOR: humor, BookGenre.FANTASY: fantasy}
    books = {genre: found for genre, found in genres.items() if found is not None}
    hardcover: Any = FakeHardcover(books)
    return BookProvider(hardcover, FakeGoogle(google or {}), random.Random(1))  # type: ignore[arg-type]


async def titles(provider: BookProvider, answers: UserAnswers = STAY) -> list[str]:
    found = await provider.search_candidates(make_analysis(), answers)
    return [book.title for book in found]


def test_book_provider_is_a_content_provider() -> None:
    provider: ContentProvider = make_provider()  # checked by mypy
    assert provider.llm_selects


async def test_genres_take_turns_and_turkish_editions_come_first() -> None:
    provider = make_provider(
        humor=[make_book(1, has_turkish_edition=False), make_book(2)],
        fantasy=[make_book(3)],
    )

    assert await titles(provider) == ["Kitap 2", "Kitap 3", "Kitap 1"]


async def test_books_without_a_turkish_edition_only_fill_the_list() -> None:
    foreign = [make_book(n, has_turkish_edition=False) for n in range(10, 20)]
    few = make_provider(humor=[make_book(1), *foreign], fantasy=[])
    enough = make_provider(humor=[make_book(n) for n in range(5)] + foreign, fantasy=[])

    assert len(await titles(few)) == MIN_CANDIDATES
    assert len(await titles(enough)) == 5


async def test_one_book_per_author() -> None:
    same = [make_book(n, author="Same") for n in range(1, 4)]

    assert len(await titles(make_provider(humor=same, fantasy=[]))) == 1


async def test_a_genre_offers_a_few_books_that_change() -> None:
    provider = make_provider(humor=[make_book(n) for n in range(10)], fantasy=[])

    first, second = await titles(provider), await titles(provider)

    assert len(first) == len(second) == MAX_PER_GENRE
    assert set(first) != set(second)


async def test_seen_books_are_left_out() -> None:
    provider = make_provider(humor=[make_book(1), make_book(2)], fantasy=[])

    found = await provider.search_candidates(make_analysis(), STAY, ["1"])

    assert [book.key for book in found] == ["2"]


async def test_dark_books_are_left_out_only_when_leaving() -> None:
    books = [
        make_book(1),
        make_book(2, genres=["Humor", "Horror"]),
        make_book(3, themes=["suicide"]),
    ]
    provider = make_provider(humor=books, fantasy=[])

    assert await titles(provider, LEAVE) == ["Kitap 1"]
    assert sorted(await titles(provider, STAY)) == ["Kitap 1", "Kitap 2", "Kitap 3"]


async def test_failed_genre_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    assert await titles(make_provider(fantasy=[make_book(1)])) == ["Kitap 1"]
    assert await titles(make_provider()) == []
    assert "Hardcover request skipped" in caplog.text


@pytest.mark.parametrize(
    ("volumes", "image_url", "url"),
    [
        ({"Kitap 1": COVER}, COVER.image_url, COVER.url),
        # The cover of the original edition, the link of the Turkish one.
        ({"Kitap 1": NO_COVER, "Book 1": COVER}, COVER.image_url, NO_COVER.url),
        ({"Kitap 1": NO_COVER}, None, NO_COVER.url),
    ],
)
async def test_cover_and_link_come_from_google(
    volumes: dict[str, Volume], image_url: str | None, url: str
) -> None:
    [shown] = await make_provider(google=volumes).complete([make_book(1)])

    assert isinstance(shown, BookCandidate)
    assert (shown.image_url, shown.url, shown.source) == (image_url, url, "google")


@pytest.mark.parametrize("volumes", [{}, {"Kitap 1": GoogleBooksError("down")}])
async def test_book_without_a_google_page_keeps_hardcover(
    volumes: dict[str, Volume | Exception],
) -> None:
    books: list[AnyCandidate] = [make_book(1), make_film(1)]

    assert await make_provider(google=volumes).complete(books) == books
