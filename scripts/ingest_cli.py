"""CLI wrapper for sources.eu.ingest.ingest.

Usage: python scripts/ingest_cli.py "<EUR-Lex URL, CELEX number, or statutory reference>"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.eu.ingest import ingest


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print('usage: python scripts/ingest_cli.py "<url, CELEX, or statutory reference>"', file=sys.stderr)
        return 2

    result = ingest(argv[0])
    if result["status"] == "ok":
        print(f"wrote: {result['path']}   (celex={result['celex']}, qa_status={result['qa_status']})")
        return 0

    print(f"{result['status']}: {result['error']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
