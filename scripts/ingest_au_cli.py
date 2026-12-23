"""Agent-facing entry point: an Australian Federal Register reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_au_cli.py C2006A00169
    .venv/bin/python scripts/ingest_au_cli.py "Banking Act 1959"
    .venv/bin/python scripts/ingest_au_cli.py C2006A00169 --date 2024-06-01
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.au.ingest import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_au_cli.py", __doc__, ingest, "title id, register id, name or URL", dated=True, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
