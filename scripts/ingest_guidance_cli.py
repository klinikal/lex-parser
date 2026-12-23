"""Agent-facing entry point: a guidance reference (EBA or ESMA) in, JSON on disk out.

    .venv/bin/python scripts/ingest_guidance_cli.py "EBA/GL/2022/15" [--force]
    .venv/bin/python scripts/ingest_guidance_cli.py "ESMA35-43-3448"

The publisher is recognised from the reference by each publisher's own registry.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gateway.adapters.guidance import ingest  # noqa: E402
from scripts._runner import ingest_main  # noqa: E402


def main(argv=None):
    return ingest_main("ingest_guidance_cli.py", __doc__, ingest, "reference, e.g. EBA/GL/2022/15 or ESMA35-43-3448", dated=False, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
