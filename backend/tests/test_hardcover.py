import asyncio
import json
from typing import Any

import httpx
import pytest

from app.providers.hardcover import (
    CACHE_SECONDS,
    MAX_OVERVIEW_LENGTH,
    PAGES,
    HardcoverClient,
    HardcoverError,
    create_http_client,
)
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import BookGenre

pytestmark = pytest.mark.anyio


def book(id: int, **changes: Any) -> dict[str, Any]:
    return {
        "id": id,
        "slug": f"book-{id}",
        "title": f"Book {id}",
        "description": "A funny story.",
        "release_year": 1979,
        "compilation": False,
        "cached_tags": {"Genre": [{"tag": "Humor", "count": 10}]},
        "contributions": [{"contribution": None, "author": {"name": "Ann Author"}}],
        "book_series": [],
        "editions": [{"title": f"Kitap {id}"}],
    } | changes


class FakeHardcover:
    """Answers both GraphQL queries and records the requests."""

    def __init__(self, *books: dict[str, Any], search: object = None) -> None:
        self.books = books
        self.search = search
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if "genre" not in json.loads(request.content)["variables"]:
            return httpx.Response(200, json={"data": {"books": list(self.books)}})
        pages = {f"page{n}": {"ids": [n]} for n in range(1, PAGES + 1)}
        return httpx.Response(200, json=self.search or {"data": pages})


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def make_client(
    handler: FakeHardcover, clock: Clock | None = None, token: str = "fake-token"
) -> HardcoverClient:
    http = create_http_client(token, httpx.MockTransport(handler))
    return HardcoverClient(http, clock or Clock())


async def test_book_has_the_turkish_title_and_the_author() -> None:
    fake = FakeHardcover(book(7))

    [found] = await make_client(fake).popular_books(BookGenre.HUMOR)

    assert (found.key, found.title, found.original_title) == ("7", "Kitap 7", "Book 7")
    assert found.has_turkish_edition
    assert found.author == "Ann Author"
    assert found.overview_in_english
    assert found.url == "https://hardcover.app/books/book-7"
    search, details = (json.loads(r.content)["variables"] for r in fake.requests)
    assert search == {"genre": "Humor"}
    assert details == {"ids": [1, 2, 3, 4]}  # the books of every page


async def test_original_title_is_used_without_a_turkish_edition() -> None:
    client = make_client(FakeHardcover(book(1, editions=[])))

    [found] = await client.popular_books(BookGenre.HUMOR)

    assert found.title == "Book 1"
    assert not found.has_turkish_edition


async def test_box_sets_later_volumes_and_wrong_genres_are_left_out() -> None:
    def tagged(**votes: int) -> dict[str, Any]:
        return {"Genre": [{"tag": t, "count": c} for t, c in votes.items()]}

    fake = FakeHardcover(
        book(1),
        book(2, compilation=True),
        book(3, book_series=[{"position": 2}]),
        book(4, book_series=[{"position": 1}]),
        book(5, cached_tags=tagged(Humor=1)),  # one vote may be a mistake
        book(6, cached_tags=tagged(Fantasy=100, Humor=5)),
    )

    found = await make_client(fake).popular_books(BookGenre.HUMOR)

    assert [b.key for b in found] == ["1", "4"]


async def test_translator_is_not_the_author() -> None:
    people = [
        {"contribution": "Translator", "author": {"name": "Tom Translator"}},
        {"contribution": "", "author": {"name": "Ann Author"}},
    ]
    client = make_client(FakeHardcover(book(1, contributions=people)))

    assert (await client.popular_books(BookGenre.HUMOR))[0].author == "Ann Author"


async def test_long_description_is_cut_after_a_sentence() -> None:
    client = make_client(FakeHardcover(book(1, description="A <b>good</b> one. " * 90)))

    overview = (await client.popular_books(BookGenre.HUMOR))[0].overview

    assert len(overview) <= MAX_OVERVIEW_LENGTH
    assert overview.endswith("A good one.")


async def test_links_are_removed_from_the_description() -> None:
    text = "A funny book. --\nhttps://example.com/book/978/ Read <i>it</i>."
    client = make_client(FakeHardcover(book(1, description=text)))

    found = await client.popular_books(BookGenre.HUMOR)

    assert found[0].overview == "A funny book. Read it ."


async def test_genre_is_read_again_only_after_a_day() -> None:
    fake, clock = FakeHardcover(book(1)), Clock()
    client = make_client(fake, clock)

    await asyncio.gather(*(client.popular_books(BookGenre.HUMOR) for _ in range(3)))
    assert len(fake.requests) == 2

    clock.now = CACHE_SECONDS
    await client.popular_books(BookGenre.HUMOR)
    assert len(fake.requests) == 4


async def test_requests_wait_for_the_limit_and_give_up_when_it_is_far(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    client = make_client(FakeHardcover(book(1)))

    for genre in list(BookGenre)[:5]:  # 5 requests each, 10 are free
        await client.popular_books(genre)
    with pytest.raises(HardcoverError):
        await client.popular_books(list(BookGenre)[5])

    assert waits == [5, 10, 15]


@pytest.mark.parametrize("token", ["abc", "Bearer abc", " bearer abc\n"])
async def test_token_is_sent_once_as_bearer(token: str) -> None:
    fake = FakeHardcover(book(1))

    await make_client(fake, token=token).popular_books(BookGenre.HUMOR)

    assert fake.requests[0].headers["Authorization"] == "Bearer abc"


@pytest.mark.parametrize(
    "search",
    [
        {"errors": [{"message": "bad query"}]},
        {"data": {"page1": {"ids": None}}},
        {"data": None},
    ],
)
async def test_graphql_errors_raise(search: object) -> None:
    with pytest.raises(HardcoverError):
        await make_client(FakeHardcover(search=search)).popular_books(BookGenre.HUMOR)


async def test_http_and_network_errors_raise() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler in (refuse, lambda _: httpx.Response(429)):
        http = create_http_client("fake", httpx.MockTransport(handler))
        with pytest.raises(HardcoverError):
            await HardcoverClient(http).popular_books(BookGenre.HUMOR)


@pytest.mark.parametrize(
    ("warning", "votes", "theme", "expected"),
    [
        ("Suicide", 1, SensitiveTheme.SUICIDE, True),
        ("Grief", 1, SensitiveTheme.GRIEF, False),
        ("Grief", 2, SensitiveTheme.GRIEF, True),
        ("Violence", 50, SensitiveTheme.ABUSE, False),
    ],
)
async def test_themes_come_from_the_content_warnings(
    warning: str, votes: int, theme: SensitiveTheme, expected: bool
) -> None:
    tags = book(1)["cached_tags"] | {
        "Content Warning": [{"tag": warning, "count": votes}]
    }
    client = make_client(FakeHardcover(book(1, cached_tags=tags)))

    [found] = await client.popular_books(BookGenre.HUMOR)

    assert (theme in found.themes) is expected
