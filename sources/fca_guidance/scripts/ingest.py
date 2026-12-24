"""Agent-facing entry point: an FCA guidance reference in, JSON on disk out.

    .venv/bin/python -m sources.fca_guidance.scripts.ingest "fca-payments-approach" [--force]
"""

import json
import sys

from sources.fca_guidance.ingest import ingest


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("usage: ingest.py <reference, e.g. FG24/6> [--force]", file=sys.stderr)
        return 2
    result = ingest(argv[0], force="--force" in argv)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
