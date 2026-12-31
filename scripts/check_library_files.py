"""Compares files that the bundled catalogue links to with the version their publisher offers today.

The catalogue is built from packages, and a package can hold an old copy. Where the publisher keeps the
same file in its own repository, this script says whether it was changed or removed, and what changed.

    python scripts/check_library_files.py            # write backend/datafindr/data/library_updates.json
    python scripts/check_library_files.py --check    # fail when that file is out of date

Needs the network, so it is run by hand and not in CI.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

DATA = Path(__file__).resolve().parents[1] / "backend" / "datafindr" / "data"
TARGET = DATA / "library_updates.json"
#: Start of the links in the catalogue -> where the publisher keeps the current files.
PUBLISHERS = {
    "https://raw.githubusercontent.com/altair-viz/vega_datasets/master/vega_datasets/_data/": (
        "https://raw.githubusercontent.com/vega/vega-datasets/main/data/"
    )
}


def fetch(url: str) -> bytes | None:
    try:
        with urlopen(url, timeout=60) as answer:  # noqa: S310  (fixed https addresses)
            return answer.read()
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def table(name: str, data: bytes) -> list[dict]:
    if name.endswith(".json"):
        return json.loads(data)
    return list(csv.DictReader(io.StringIO(data.decode())))


def same(a: object, b: object) -> bool:
    """Equal apart from how a number or a date is written."""
    try:
        return float(a) == float(b)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(a).replace("/", "-") == str(b).replace("/", "-")


def difference(name: str, old: bytes, new: bytes) -> str | None:
    before, after = table(name, old), table(name, new)
    if len(before) != len(after):
        return f"It now has {len(after):,} rows instead of {len(before):,}."
    if set(before[0]) != set(after[0]):
        added, gone = sorted(set(after[0]) - set(before[0])), sorted(set(before[0]) - set(after[0]))
        parts = [f"new columns {', '.join(added)}"] if added else []
        parts += [f"without the columns {', '.join(gone)}"] if gone else []
        return f"It has {' and '.join(parts)}, and other values."
    pairs = list(zip(before, after, strict=True))
    columns = [c for c in before[0] if any(not same(a[c], b[c]) for a, b in pairs)]
    rows = sum(any(not same(a[c], b[c]) for c in columns) for a, b in pairs)
    return f"{rows:,} of {len(pairs):,} rows have another {' or '.join(columns)}." if rows else None


def compare() -> dict[str, dict]:
    found = {}
    for entry in json.loads((DATA / "library.json").read_text(encoding="utf-8"))["datasets"]:
        link = entry.get("file") or ""
        start = next((prefix for prefix in PUBLISHERS if link.startswith(prefix)), None)
        if start is None:
            continue
        name = link.removeprefix(start)
        current = PUBLISHERS[start] + name
        old, new = fetch(link), fetch(current)
        if old is None:
            sys.exit(f"{entry['id']}: the catalogue's own link is gone: {link}")
        if new is None:
            note = "The publisher no longer offers this file. The link leads to an older copy."
            found[entry["id"]] = {"note": note}
        elif change := difference(name, old, new) if old != new else None:
            note = f"The publisher has changed this file since the linked copy was made. {change}"
            found[entry["id"]] = {
                "note": f"{note} The current file is listed too.",
                "file": current,
                "sha256": hashlib.sha256(new).hexdigest(),
            }
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    text = json.dumps(compare(), indent=2, sort_keys=True) + "\n"
    if parser.parse_args().check:
        if TARGET.read_text(encoding="utf-8") != text:
            sys.exit(f"{TARGET.name} is out of date. Run this script without --check.")
    else:
        TARGET.write_text(text, encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
