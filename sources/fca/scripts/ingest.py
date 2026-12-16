"""Agent-facing entry point: crawl+cache one FCA Handbook chapter.

    .venv/bin/python sources/fca/scripts/ingest.py cobs4
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root

from sources.fca.crawl import InvalidChapterId, crawl_chapter  # noqa: E402
from sources.fca.fetch import FcaApiError  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: ingest.py <chapter_id, e.g. cobs4>", file=sys.stderr)
        return 2

    chapter_id = sys.argv[1]
    try:
        data = crawl_chapter(chapter_id)
    except (FcaApiError, InvalidChapterId) as error:
        print(json.dumps({"status": "error", "chapter_id": chapter_id, "error": str(error)}, indent=2))
        return 1

    print(json.dumps({"status": "ok", "chapter_id": chapter_id, **data["_meta"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
