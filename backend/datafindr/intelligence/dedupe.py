"""Finds the same dataset on different providers without merging different versions.

Two records are duplicates when they share a DOI, a source URL or a file hash, or when both the
name and the content agree. Conflicting row counts, years, versions or places keep them apart.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from ..schemas import DatasetRecord
from ..text import content_tokens, jaccard, stem

GENERIC = {
    "dataset",
    "data",
    "set",
    "csv",
    "database",
    "uci",
    "kaggle",
    "sklearn",
    "the",
    "original",
    "collection",
    "corpus",
}
VARIANT_WORDS = """subset mini small large tiny full corrupted resized mismatch mismatched test train
training validation sample cleaned augmented balanced lite extended multilingual fewshot"""
VARIANT = {stem(word) for word in VARIANT_WORDS.split()}
_VERSION = re.compile(r"\bv(?:er(?:sion)?)?[ ._-]?(\d+(?:\.\d+)*)\b|\((\d+)\)", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


@dataclass
class DuplicateGroup:
    primary: int
    members: list[tuple[int, str]]  # (index, reason)


def _name_words(name: str) -> list[str]:
    name = _VERSION.sub(" ", name.replace("_", " ").replace("-", " "))
    return [word for word in content_tokens(name) if word not in GENERIC]


def _is_short_form(short: list[str], long: list[str]) -> bool:
    """ "lfw" for "Labeled Faces in the Wild", or "kddcup99" for "KDD Cup 99 network intrusion"."""
    if len(short) != 1 or len(short[0]) < 3 or len(long) < 3:
        return False
    word = short[0]
    if word == "".join(part[0] for part in long):
        return True
    joined = ["".join(long[:size]) for size in range(2, len(long) + 1)]
    return any(ch.isdigit() for ch in word) and word in joined


def _url(value: str) -> str:
    return re.sub(r"^https?://(www\.)?|[/#?]+$", "", value.strip().lower())


def _conflict(left: DatasetRecord, right: DatasetRecord) -> str | None:
    if left.rows and right.rows and abs(left.rows - right.rows) / max(left.rows, right.rows) > 0.02:
        return "different number of records"
    if left.feature_count and right.feature_count and abs(left.feature_count - right.feature_count) > 2:
        return "different number of columns"
    versions = [_VERSION.findall(r.name) for r in (left, right)]
    if any(versions) and versions[0] != versions[1]:
        return "different version"
    years = [set(_YEAR.findall(r.name)) for r in (left, right)]
    if years[0] != years[1] and all(years):
        return "different period"
    if left.geography and right.geography and left.geography.lower() != right.geography.lower():
        return "different place"
    if left.modalities and right.modalities and not set(left.modalities) & set(right.modalities):
        return "different data type"
    return None


def duplicate_reason(
    left: DatasetRecord, right: DatasetRecord, left_hash: str | None = None, right_hash: str | None = None
) -> str | None:
    if left_hash and left_hash == right_hash:
        return "identical file"
    if left.doi and right.doi and left.doi.lower() == right.doi.lower():
        return "same DOI"
    left_links = {_url(left.url), *map(_url, left.source_urls)}
    right_links = {_url(right.url), *map(_url, right.source_urls)}
    if _conflict(left, right):
        return None
    a, b = _name_words(left.name), _name_words(right.name)
    # One record naming the other's page is strong evidence. Two records that merely name the same
    # third page may be different extracts of it, so their names have to agree as well.
    direct = _url(left.url) in right_links or _url(right.url) in left_links
    shared = {link for link in left_links & right_links if link.count("/") >= 2}
    if shared and (direct or (a and b and (set(a) <= set(b) or set(b) <= set(a)))):
        return "same original source"
    if not a or not b:
        return None
    if set(left.modalities) & set(right.modalities) and (_is_short_form(a, b) or _is_short_form(b, a)):
        return "short form of the same name"
    only_left, only_right = set(a) - set(b), set(b) - set(a)
    # "x_mg" and "x_mh", or "x" and "x subset", are named apart on purpose.
    if (only_left and only_right) or (only_left | only_right) & VARIANT:
        return None
    ratio = SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(b))).ratio()
    text = jaccard(set(content_tokens(left.description)[:150]), set(content_tokens(right.description)[:150]))
    columns = jaccard({f.name.lower() for f in left.features}, {f.name.lower() for f in right.features})
    same_shape = bool(left.rows and left.rows == right.rows)
    if ratio >= 0.9 and (same_shape or columns >= 0.6 or text >= 0.35):
        return "same name and content"
    if ratio >= 0.6 and same_shape and columns >= 0.8:
        return "same columns and size"
    if text >= 0.8 and ratio >= 0.5:
        return "near-identical description"

    return None


def group_duplicates(
    records: list[DatasetRecord], hashes: list[str | None] | None = None
) -> list[DuplicateGroup]:
    """Groups by comparing each record with existing primaries, so chains cannot drift."""
    hashes = hashes or [None] * len(records)
    groups: list[DuplicateGroup] = []
    order = sorted(range(len(records)), key=lambda i: (-_completeness(records[i]), i))
    for index in order:
        for group in groups:
            reason = duplicate_reason(
                records[group.primary], records[index], hashes[group.primary], hashes[index]
            )
            if reason:
                group.members.append((index, reason))
                break
        else:
            groups.append(DuplicateGroup(index, []))
    return sorted(groups, key=lambda group: group.primary)


def _completeness(record: DatasetRecord) -> int:
    """The best documented copy represents the group."""
    return sum(
        bool(value)
        for value in (
            record.rows,
            record.feature_count,
            record.features,
            record.files,
            record.license.name,
            record.description,
            record.doi,
            record.citation,
            record.updated_at,
        )
    ) + (2 if record.access == "direct" else 0)
