from typing import Any

import httpx
import pytest

from app.providers.google_books import (
    GoogleBooksClient,
    GoogleBooksError,
    create_http_client,
)

pytestmark = pytest.mark.anyio


def volume(title: str, author: str, image: bool = True, id: str = "1") -> Any:
    links = {"thumbnail": f"http://books.google.com/{id}.jpg"} if image else {}
    info = {"title": title, "authors": [author], "imageLinks": links}
    return {"volumeInfo": info | {"infoLink": f"http://books.google.com/{id}"}}


def make_client(*volumes: Any, requests: list[httpx.Request] | None = None) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return httpx.Response(200, json={"items": volumes} if volumes else {})

    return GoogleBooksClient(create_http_client("key", httpx.MockTransport(handler)))


async def test_wrong_books_are_skipped_and_links_use_https() -> None:
    client = make_client(
        volume("İnce Memed 2", "Yaşar Kemal", id="2"),
        volume("İnce Memed", "Someone Else", id="3"),
        volume("INCE MEMED", "Kemal, Yaşar", id="4"),
    )

    found = await client.find("İnce Memed", "Yaşar Kemal")

    assert found.url == "https://books.google.com/4"
    assert found.image_url == "https://books.google.com/4.jpg"


async def test_edition_with_a_cover_is_preferred() -> None:
    client = make_client(
        volume("Dune", "Frank Herbert", image=False, id="1"),
        volume("Dune", "Frank Herbert", id="2"),
    )

    assert (await client.find("Dune", "Frank Herbert")).url.endswith("/2")


async def test_subtitle_may_be_missing_but_not_different() -> None:
    client = make_client(volume("Yüzüklerin Efendisi: İki Kule", "J.R.R. Tolkien"))

    assert await client.find("Yüzüklerin Efendisi", "J. R. R. Tolkien")
    other = "Yüzüklerin Efendisi: Yüzük Kardeşliği"
    assert await client.find(other, "J. R. R. Tolkien") is None


async def test_nothing_found_is_none() -> None:
    assert await make_client().find("Dune", "Frank Herbert") is None


async def test_key_is_in_a_header_and_not_in_the_url() -> None:
    requests: list[httpx.Request] = []

    await make_client(requests=requests).find('Bir "Kitap": Roman', "Ann Author")

    assert requests[0].headers["X-goog-api-key"] == "key"
    assert "key" not in str(requests[0].url)
    query = requests[0].url.params["q"]
    assert query == 'intitle:"Bir  Kitap" inauthor:"Ann Author"'


async def test_errors_raise() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler in (
        refuse,
        lambda _: httpx.Response(429),
        lambda _: httpx.Response(200, json={"items": "?"}),
    ):
        http = create_http_client("key", httpx.MockTransport(handler))
        with pytest.raises(GoogleBooksError):
            await GoogleBooksClient(http).find("Dune", "Frank Herbert")
