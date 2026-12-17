"""Agent-facing entry point: an Australian Federal Register reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_au_cli.py C2006A00169
    .venv/bin/python scripts/ingest_au_cli.py "Banking Act 1959"
    .venv/bin/python scripts/ingest_au_cli.py C2006A00169 --date 2024-06-01
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.au.ingest import ingest  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_au_cli.py <title id, register id, name or URL> [--date YYYY-MM-DD] [--force]", file=sys.stderr)
        return 2
    date = None
    if "--date" in sys.argv:
        at = sys.argv.index("--date") + 1
        if at >= len(sys.argv) or sys.argv[at].startswith("--"):
            print("--date needs a YYYY-MM-DD value", file=sys.stderr)
            return 2
        date = sys.argv[at]
    result = ingest(sys.argv[1], force="--force" in sys.argv, date=date)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
