"""Compare names from two sources that may write them a little differently."""

import re
import unicodedata


def plain(text: str) -> str:
    """Lower case without accents and punctuation: "İnce Memed!" -> "ince memed"."""
    text = text.replace("ı", "i").replace("İ", "i").lower()
    text = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in text if c.isalnum() or c == " ").split())


def main_title(title: str) -> str:
    """The title without a subtitle: "Dune: Roman" -> "Dune"."""
    return re.split(r":| [-–—] |\(", title)[0].strip() or title


def same_title(found: str, wanted: str) -> bool:
    """Only one of the two may have a subtitle that the other lacks.

    "The Lord of the Rings: The Two Towers" is not "The Lord of the Rings: The ...".
    """
    a, b = plain(found), plain(wanted)
    return a == b or a == plain(main_title(wanted)) or plain(main_title(found)) == b


def same_person(found: str, wanted: str) -> bool:
    """Compare last names: first names may be initials or spelled differently."""
    names, last = plain(found).split(), plain(wanted).split()[-1:]
    return bool(last) and last[0] in names


def same_artist(found: str, wanted: str) -> bool:
    """One name has all words of the other: "Bob Marley" and "Bob Marley & The Wailers".

    Stricter than same_person: band names often share their last word.
    """
    a, b = set(plain(found).split()), set(plain(wanted).split())
    return bool(a and b) and (a <= b or b <= a)
