"""Agent-facing entry point: a guidance reference (EBA or ESMA) in, JSON on disk out.

    .venv/bin/python scripts/ingest_guidance_cli.py "EBA/GL/2022/15" [--force]
    .venv/bin/python scripts/ingest_guidance_cli.py "ESMA35-43-3448"

The publisher is recognised from the reference by each publisher's own registry.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gateway.adapters.guidance import ingest  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_guidance_cli.py <reference, e.g. EBA/GL/2022/15 or ESMA35-43-3448> [--force]", file=sys.stderr)
        return 2
    result = ingest(sys.argv[1], force="--force" in sys.argv)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
