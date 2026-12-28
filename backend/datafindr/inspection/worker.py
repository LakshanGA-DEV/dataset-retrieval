"""Runs in a separate process: parse one file, write its profile as JSON, exit.

The parent gives this process no secrets, a memory ceiling, a CPU limit and a wall-clock limit, so
a hostile or broken file can only end this process.
"""

import json
import sys
from pathlib import Path

from datafindr.sandbox import apply_limits


def main() -> int:
    options = json.loads(sys.argv[1])
    apply_limits(options["memory"], options["timeout"])

    from datafindr.inspection.profile import one_text_column, profile_frame
    from datafindr.inspection.readers import Limits, ReadError, read_table

    out = Path(options["out"])
    try:
        table = read_table(
            Path(options["path"]), options["name"], Limits(**options["limits"]), options["truncated"]
        )
        result = profile_frame(table.frame)
        if note := one_text_column(result["columns"], table.format):
            table.warnings.append(note)
        result |= {
            "level": "full" if table.complete else "partial",
            "format": table.format,
            "member": table.member,
            "reading": table.reading,
            "warnings": table.warnings,
            # The true record count is only claimed when the whole file was read or states it.
            "verified_rows": table.total_rows,
        }
        payload = {"ok": True, "profile": result}
    except ReadError as error:
        payload = {"ok": False, "message": str(error)}
    except MemoryError:
        payload = {"ok": False, "message": "The file needs more memory than an inspection may use."}
    except Exception:
        # Libraries fail in many ways on damaged input. The file is the cause, not a limit.
        payload = {
            "ok": False,
            "message": "The file is damaged or its format is not supported.",
        }
    out.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
