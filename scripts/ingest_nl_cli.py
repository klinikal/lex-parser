"""Agent-facing entry point: a Dutch regulation reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_nl_cli.py Wft
    .venv/bin/python scripts/ingest_nl_cli.py BWBR0020368 --date 2025-01-01
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.nl.ingest import ingest  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_nl_cli.py <BWBR id, wetten.overheid.nl URL, abbreviation or title> [--date YYYY-MM-DD] [--force]", file=sys.stderr)
        return 2
    date = None
    if "--date" in sys.argv:
        at = sys.argv.index("--date") + 1
        if at >= len(sys.argv) or sys.argv[at].startswith("--"):
            print("--date needs a YYYY-MM-DD value", file=sys.stderr)
            return 2
        date = sys.argv[at]
    result = ingest(sys.argv[1], force="--force" in sys.argv, date=date)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
