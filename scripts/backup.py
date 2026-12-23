"""Backs up or restores a SQLite database while the app keeps running.

    python scripts/backup.py  [--database backend/datafindr.db] [--folder backups]
    python scripts/backup.py  --restore backups/datafindr-20260101-120000.db   (stop the app first)

For PostgreSQL use pg_dump and pg_restore; see docs/OPERATIONS.md.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def copy(source: Path, target: Path) -> None:
    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as old,
        closing(sqlite3.connect(target)) as new,
    ):
        old.backup(new)
        state = new.execute("PRAGMA integrity_check").fetchone()[0]
        if state != "ok":
            sys.exit(f"The copy failed its integrity check: {state}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--database", type=Path, default=ROOT / "backend" / "datafindr.db")
    parser.add_argument("--folder", type=Path, default=ROOT / "backups")
    parser.add_argument("--restore", type=Path, metavar="FILE")
    args = parser.parse_args()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    args.folder.mkdir(parents=True, exist_ok=True)
    source = args.restore or args.database
    if not source.is_file():
        sys.exit(f"{source} does not exist.")
    if args.restore:
        if args.database.exists():
            kept = args.folder / f"before-restore-{stamp}.db"
            copy(args.database, kept)
            print(f"The current database was kept as {kept}")
        copy(args.restore, args.database)
        print(f"Restored {args.database}")
    else:
        target = args.folder / f"datafindr-{stamp}.db"
        copy(args.database, target)
        print(f"Saved {target}")


if __name__ == "__main__":
    main()
