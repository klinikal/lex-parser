"""Agent-facing entry point: an Irish legislation reference in, JSON on disk out.

    .venv/bin/python scripts/ingest_ie_cli.py act/2010/6
    .venv/bin/python scripts/ingest_ie_cli.py "S.I. No. 6 of 2018"
    .venv/bin/python scripts/ingest_ie_cli.py act/2010/6@enacted
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.ie.ingest import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_ie_cli.py", __doc__, ingest, "irishstatutebook.ie URL, act/Y/N, si/Y/N or short title", dated=False, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
