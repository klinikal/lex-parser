"""Agent-facing entry point: a Dutch regulation reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_nl_cli.py Wft
    .venv/bin/python scripts/ingest_nl_cli.py BWBR0020368 --date 2025-01-01
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.nl.ingest import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_nl_cli.py", __doc__, ingest, "BWBR id, wetten.overheid.nl URL, abbreviation or title", dated=True, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
