"""Small text utilities shared by understanding, ranking and deduplication."""

import html
import re
import unicodedata
from functools import lru_cache

_TAG = re.compile(r"</?[a-zA-Z!][^>]{0,500}>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Vowel signs and other marks that belong to a letter in Indic, Thai and Arabic scripts. Python does
# not count them as word characters, which would cut words such as "தமிழ்" into pieces.
_MARK = r"\u0610-\u061a\u064b-\u065f\u0900-\u0963\u0966-\u0dff\u0e31-\u0e3a\u0e47-\u0e4e"
_LETTER = rf"(?:[^\W_]|[{_MARK}])"
_WORD = re.compile(rf"{_LETTER}+(?:[.+#][a-z0-9]+)?")
RAW_WORD = re.compile(rf"{_LETTER}(?:[\w.+#-]|[{_MARK}])*")

# fmt: off
_EUROPEAN = (
    "de", "la", "el", "en", "del", "los", "las", "da", "dos", "das", "em", "para", "por", "con", "com",
    "una", "uma", "und", "der", "von", "des", "du", "le", "les", "et",
)
# fmt: on

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "will",
        "with",
        "within",
        "between",
        "via",
        "vs",
        "versus",
        "your",
        "we",
        "i",
        "you",
        "he",
        "she",
        "they",
        "them",
        "which",
        "who",
        "how",
        "what",
        "when",
        "where",
        "why",
        "not",
        "no",
        "do",
        "does",
        "can",
        "could",
        "should",
        "would",
        "may",
        "than",
        "then",
        "there",
        "these",
        "those",
        "over",
        "under",
        "after",
        "before",
        "during",
        "about",
        "across",
        "per",
        "each",
        "both",
        "either",
        "using",
        "use",
        "used",
        "uses",
        "toward",
        "towards",
        "through",
        "against",
        "among",
        "based",
        # Small words of Spanish, Portuguese, French and German titles.
        *_EUROPEAN,
    ]
)

# Words that describe how a project is done rather than what its data is about.
METHOD_WORDS = frozenset(
    [
        "machine",
        "learning",
        "deep",
        "neural",
        "network",
        "networks",
        "model",
        "models",
        "modeling",
        "modelling",
        "algorithm",
        "algorithms",
        "approach",
        "approaches",
        "approache",
        "method",
        "methods",
        "technique",
        "techniques",
        "framework",
        "system",
        "systems",
        "analysis",
        "analyse",
        "analyze",
        "analyzing",
        "analysing",
        "study",
        "studies",
        "research",
        "project",
        "data",
        "dataset",
        "datasets",
        "data-driven",
        "ai",
        "artificial",
        "intelligence",
        "ml",
        "dl",
        "nlp",
        "predict",
        "predicting",
        "prediction",
        "predictive",
        "predictions",
        "predictor",
        "forecast",
        "forecasting",
        "forecasts",
        "classify",
        "classification",
        "classifying",
        "classifier",
        "detect",
        "detecting",
        "detection",
        "detector",
        "estimate",
        "estimating",
        "estimation",
        "recognize",
        "recognition",
        "recognizing",
        "identify",
        "identification",
        "identifying",
        "automatic",
        "automated",
        "automatically",
        "smart",
        "intelligent",
        "novel",
        "new",
        "improved",
        "improving",
        "efficient",
        "hybrid",
        "ensemble",
        "cnn",
        "rnn",
        "lstm",
        "transformer",
        "transformers",
        "bert",
        "gpt",
        "svm",
        "xgboost",
        "random",
        "forest",
        "forests",
        "regression",
        "clustering",
        "build",
        "building",
        "develop",
        "developing",
        "development",
        "design",
        "designing",
        "implementation",
        "application",
        "applications",
        "comparative",
        "comparison",
        "performance",
        "evaluation",
        "evaluating",
        "exploring",
        "investigating",
        "understanding",
        "advanced",
        "real",
        "time",
        "realtime",
        "early",
        "level",
        "levels",
        "supervised",
        "unsupervised",
        "learn",
        "explainable",
        "interpretable",
        "large",
        "small",
        "scale",
        "high",
        "low",
        "quality",
        "best",
        "better",
        "powered",
        "enabled",
    ]
) - {"performance", "quality", "forest", "time", "building"}


def clean_text(value: object, limit: int | None = None) -> str | None:
    """Plain text from provider HTML or Markdown. Returns None for empty input."""
    if value is None:
        return None
    text = html.unescape(_TAG.sub(" ", html.unescape(str(value))))
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = _CONTROL.sub(" ", text)
    text = re.sub(r"[*`#|]+|(?<![^\W_])_+|_+(?![^\W_])|^\s*>+", " ", text, flags=re.M)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"
    return text


_IRREGULAR = {
    "news": "news",
    "corpora": "corpus",
    "question": "question",
    "questions": "question",
    "analyses": "analysis",
}


def readable_name(name: str) -> str:
    """ "house_prices" becomes "House Prices" and "qm9" becomes "QM9".

    Names that already use capitals are left alone.
    """
    text = " ".join(name.replace("_", " ").split())
    if any(ch.isupper() for ch in text):
        return text

    def fix(word: str) -> str:
        acronym = len(word) <= 5 and (any(c.isdigit() for c in word) or not set(word) & set("aeiouy"))
        return word.upper() if acronym else word[:1].upper() + word[1:]

    return " ".join(fix(word) for word in text.split())


@lru_cache(maxsize=50_000)
def stem(word: str) -> str:
    """Conservative stemmer: plurals and the most common verb and noun endings."""
    if len(word) <= 3 or word.isdigit():
        return word
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sses", "shes", "ches", "xes")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    for ending, minimum in (("ing", 6), ("ed", 6)):
        if word.endswith(ending) and len(word) >= minimum:
            root = word[: -len(ending)]
            if any(ch in "aeiouy" for ch in root):
                word = root
            break
    # translation, translated and translate share a stem; so do detection and detect.
    if word.endswith("ization"):
        word = word[:-5]
    elif word.endswith(("tion", "sion")) and len(word) >= 8:
        word = word[:-3]
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


def fold(text: str) -> str:
    """Removes accents from Latin letters, so "São Paulo" and "Sao Paulo" agree."""
    if text.isascii():
        return text
    plain = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFKD", text))
    return unicodedata.normalize("NFC", plain)


def tokens(text: str | None) -> list[str]:
    if not text:
        return []
    text = fold(text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return [stem(word) for word in _WORD.findall(text.lower())]


def content_tokens(text: str | None) -> list[str]:
    return [token for token in tokens(text) if token not in _STOP_STEMS]


_STOP_STEMS = frozenset(stem(word) for word in STOPWORDS) | STOPWORDS
METHOD_STEMS = frozenset(stem(word) for word in METHOD_WORDS) | METHOD_WORDS


def contains_phrase(haystack: list[str], phrase: tuple[str, ...]) -> bool:
    size = len(phrase)
    if size == 1:
        return phrase[0] in haystack
    first = phrase[0]
    return any(
        haystack[i] == first and tuple(haystack[i : i + size]) == phrase
        for i in range(len(haystack) - size + 1)
    )


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
