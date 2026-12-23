"""CLI wrapper for sources.eu.ingest.ingest.

Usage: python scripts/ingest_cli.py "<EUR-Lex URL, CELEX number, or statutory reference>" [--force]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._runner import ingest_main  # noqa: E402
from sources.eu.ingest import ingest  # noqa: E402


def show(result):
    if result["status"] == "ok":
        print(f"wrote: {result['path']}   (celex={result['celex']}, qa_status={result['qa_status']})")
    else:
        print(f"{result['status']}: {result['error']}", file=sys.stderr)


def main(argv=None):
    return ingest_main("ingest_cli.py", __doc__, lambda *a, **k: ingest(*a, **k),
                       "EUR-Lex URL, CELEX number, or statutory reference", argv=argv, show=show)


if __name__ == "__main__":
    sys.exit(main())
