"""Small text utilities shared by understanding, ranking and deduplication."""

import html
import re
from functools import lru_cache

_TAG = re.compile(r"<[^>]{0,500}>")
_WORD = re.compile(r"[a-z0-9]+(?:[.+#][a-z0-9]+)?")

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
    text = re.sub(r"[*_`#>|]{1,}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"
    return text


_IRREGULAR = {"corpora": "corpus", "question": "question", "questions": "question", "analyses": "analysis"}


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


def tokens(text: str | None) -> list[str]:
    if not text:
        return []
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
