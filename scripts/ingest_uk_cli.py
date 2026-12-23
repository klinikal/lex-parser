"""Agent-facing entry point: a UK legislation URL in, JSON on disk out.

    .venv/bin/python scripts/ingest_uk_cli.py https://www.legislation.gov.uk/uksi/2017/752
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.uk.ingest import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_uk_cli.py", __doc__, ingest, "legislation.gov.uk URL or id", dated=True, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
