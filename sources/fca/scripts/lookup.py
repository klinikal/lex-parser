"""Agent-facing entry point: one-call FCA Handbook citation lookup.

    .venv/bin/python sources/fca/scripts/lookup.py "COBS 4.12A.1"
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root

from sources.fca.citation import UnparsableCitation  # noqa: E402
from sources.fca.fetch import FcaApiError  # noqa: E402
from sources.fca.lookup import ProvisionNotFound, lookup  # noqa: E402


def main():
    if len(sys.argv) != 2:
        print("usage: lookup.py '<citation>'  e.g. 'COBS 4.12A.1'", file=sys.stderr)
        return 2

    try:
        provision = lookup(sys.argv[1])
    except (UnparsableCitation, ProvisionNotFound, FcaApiError) as error:
        print(json.dumps({"status": "error", "citation": sys.argv[1], "error": str(error)}, indent=2))
        return 1

    print(json.dumps(provision, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
