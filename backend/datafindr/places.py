"""Recognises places in a text without confusing India with Indiana or Asia with Caucasian."""

import re
from functools import lru_cache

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
