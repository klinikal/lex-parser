"""Agent-facing entry point: an Irish legislation reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_ie_cli.py act/2010/6
    .venv/bin/python scripts/ingest_ie_cli.py "S.I. No. 6 of 2018"
    .venv/bin/python scripts/ingest_ie_cli.py act/2010/6@enacted
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.ie.ingest import ingest  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_ie_cli.py <irishstatutebook.ie URL, act/Y/N, si/Y/N or short title> [--force]", file=sys.stderr)
        return 2
    result = ingest(sys.argv[1], force="--force" in sys.argv)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
