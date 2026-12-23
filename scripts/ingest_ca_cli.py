"""Agent-facing entry point: a Canadian federal Act or regulation in, JSON on disk out.

    .venv/bin/python scripts/ingest_ca_cli.py B-1.01
    .venv/bin/python scripts/ingest_ca_cli.py SOR/2002-184 --force
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.ca.ingest import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_ca_cli.py", __doc__, ingest, "Act number, SOR/yyyy-n, SI/yyyy-n, C.R.C., c. n, or URL", dated=False, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
