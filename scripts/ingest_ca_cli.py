"""Agent-facing entry point: a Canadian federal Act or regulation in, JSON on disk out.

    .venv/bin/python scripts/ingest_ca_cli.py B-1.01
    .venv/bin/python scripts/ingest_ca_cli.py SOR/2002-184 --force
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.ca.ingest import ingest  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_ca_cli.py <Act number, SOR/yyyy-n, SI/yyyy-n, C.R.C., c. n, or URL> [--force]",
              file=sys.stderr)
        return 2
    result = ingest(sys.argv[1], force="--force" in sys.argv)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
