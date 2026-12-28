"""Recognises places in a text without confusing India with Indiana or Asia with Caucasian."""

import re
from collections.abc import Iterable
from functools import lru_cache

from .text import fold

# Other ways a text refers to a place: abbreviations, adjectives and older names.
ALIASES: dict[str, tuple[str, ...]] = {
    "united states": ("usa", "u.s.", "u.s.a.", "united states of america", "american"),
    "united kingdom": ("uk", "u.k.", "great britain", "britain", "british"),
    "european union": ("eu", "european"),
    "europe": ("european",),
    "india": ("indian",),
    "china": ("chinese",),
    "japan": ("japanese",),
    "south korea": ("korea", "korean"),
    "germany": ("german",),
    "france": ("french",),
    "spain": ("spanish",),
    "italy": ("italian",),
    "brazil": ("brazilian",),
    "mexico": ("mexican",),
    "canada": ("canadian",),
    "australia": ("australian",),
    "africa": ("african",),
    "sub-saharan africa": ("subsaharan africa",),
    "bangalore": ("bengaluru",),
    "bengaluru": ("bangalore",),
    "mumbai": ("bombay",),
    "chennai": ("madras",),
    "kolkata": ("calcutta",),
    "odisha": ("orissa",),
    "nigeria": ("nigerian",),
    "kenya": ("kenyan",),
    "pakistan": ("pakistani",),
    "bangladesh": ("bangladeshi",),
    "indonesia": ("indonesian",),
    "russia": ("russian",),
    "turkey": ("turkish", "türkiye"),
}
CANONICAL = {"usa": "united states", "uk": "united kingdom", "bengaluru": "bangalore"}
_NAMES = {"united states": "United States", "united kingdom": "United Kingdom"}


def canonical(place: str) -> str:
    place = " ".join(place.lower().split())
    return CANONICAL.get(place, place)


def display(place: str) -> str:
    return _NAMES.get(canonical(place), canonical(place).title())


# "US" and "UK" are only places in capitals: "help us" is not. "American Sign Language" and "German to
# English translation" name languages, and a turkey is also a bird.
_ABBREVIATION = {
    "US": "united states",
    "U.S.": "united states",
    "UK": "united kingdom",
    "EU": "european union",
}
_LANGUAGE = re.compile(
    r"\b(?:language|translat\w+|speech|speaker|accents?|tweets?|text|corpus|script|handwrit\w+|characters?|"
    r"alphabet|dictionary|poetry|news|sentences?)\b",
    re.I,
)
# Nobody speaks "Nigerian", so such words name the country even next to "news" or "speech". Only
# "Indian languages" or "American Sign Language" still name a language.
_NO_LANGUAGE = {
    "american", "british", "european", "indian", "brazilian", "mexican", "canadian", "australian", "african",
    "nigerian", "kenyan", "pakistani", "bangladeshi",
}  # fmt: skip
_AS_LANGUAGE = r"(?!\s+(?:\w+\s+)?(?:sign\s+)?(?:languages?|accents?|english|speech|scripts?)\b)"
_BIRD = re.compile(r"\bturkeys?\s+(?:breeds?|farm\w*|birds?|meat|poultry|calls?)\b", re.I)


def find_places(text: str, names: Iterable[str]) -> list[str]:
    """Places a text names, in the order they appear, each once."""
    lowered = fold(text).lower()
    found: dict[str, int] = {}

    def add(place: str, position: int) -> None:
        name = canonical(place)
        found[name] = min(position, found.get(name, position))

    for name in names:
        if name == "turkey" and _BIRD.search(lowered):
            continue
        if match := re.search(rf"\b{re.escape(name)}\b", lowered):
            add(name, match.start())
    for short, place in _ABBREVIATION.items():
        if match := re.search(rf"(?<![\w.]){re.escape(short)}(?![\w])", text):
            add(place, match.start())
    about_language = bool(_LANGUAGE.search(text))
    for place, words in ALIASES.items():
        for word in words:
            if not word.isalpha() or len(word) <= 3 or (about_language and word not in _NO_LANGUAGE):
                continue
            if match := re.search(rf"\b{word}\b{_AS_LANGUAGE if about_language else ''}", lowered):
                add(place, match.start())
    # "European" stands for the continent, and a longer name covers the shorter one inside it.
    if "europe" in found and not re.search(r"\b(?:european union|eu)\b", lowered):
        found.pop("european union", None)
    names_found = sorted(found, key=lambda place: found[place])
    return [p for p in names_found if not any(p != other and p in other.split() for other in names_found)]


@lru_cache(maxsize=512)
def _pattern(place: str) -> re.Pattern[str]:
    name = canonical(place)
    options = sorted({place.lower().strip(), name, *ALIASES.get(name, ())}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, options)) + r")(?!\w)", re.I)


def mentions(text: str, place: str) -> bool:
    """True when the text names the place as a whole word, or uses a known alternative for it."""
    return bool(place.strip()) and bool(_pattern(place).search(text))


def mentions_any(text: str, places: str) -> bool:
    """`places` is a comma-separated list, as stored in the project interpretation."""
    return any(mentions(text, part) for part in places.split(","))
