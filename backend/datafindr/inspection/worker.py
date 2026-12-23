"""Runs in a separate process: parse one file, write its profile as JSON, exit.

The parent gives this process no secrets, a memory ceiling, a CPU limit and a wall-clock limit, so
a hostile or broken file can only end this process.
"""

import contextlib
import json
import sys
from pathlib import Path

try:
    import resource
except ImportError:  # Windows has no rlimits; the wall-clock limit still applies
    resource = None  # type: ignore[assignment]


def main() -> int:
    options = json.loads(sys.argv[1])
    if resource:
        with contextlib.suppress(ValueError, OSError):
            memory = options["memory"]
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        with contextlib.suppress(ValueError, OSError):
            cpu = options["timeout"]
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        with contextlib.suppress(ValueError, OSError):
            size = 64 * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))

    from datafindr.inspection.profile import profile_frame
    from datafindr.inspection.readers import Limits, ReadError, read_table

    out = Path(options["out"])
    try:
        table = read_table(
            Path(options["path"]), options["name"], Limits(**options["limits"]), options["truncated"]
        )
        result = profile_frame(table.frame)
        result |= {
            "level": "full" if table.complete else "partial",
            "format": table.format,
            "member": table.member,
            "warnings": table.warnings,
            # The true record count is only claimed when the whole file was read or states it.
            "verified_rows": table.total_rows,
        }
        payload = {"ok": True, "profile": result}
    except ReadError as error:
        payload = {"ok": False, "message": str(error)}
    except MemoryError:
        payload = {"ok": False, "message": "The file needs more memory than an inspection may use."}
    out.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
