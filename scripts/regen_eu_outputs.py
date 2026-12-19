"""Regenerate every EU output JSON after a schema change.

Deliberately unconditional — it always rewrites all 40 files. A stable diff
across runs is itself the reproducibility proof; skipping existing files
would make "no change" indistinguishable from "did not run".
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.eu.export import to_json

BASE = ["mica", "dora", "gdpr", "psd2"]


def main():
    written = 0
    for slug in BASE:
        src = SOURCE_DIR / f"{slug}.html"
        if not src.exists():
            print(f"skip {slug}: {src} not fetched")
            continue
        out = OUTPUT_DIR / f"{slug}.json"
        out.write_text(json.dumps(to_json(src), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    secondary_src = SOURCE_DIR / "secondary"
    secondary_out = OUTPUT_DIR / "secondary"
    secondary_out.mkdir(parents=True, exist_ok=True)
    for src in sorted(secondary_src.glob("*.html")):
        out = secondary_out / f"{src.stem}.json"
        out.write_text(json.dumps(to_json(src), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    print(f"\n{written} files regenerated")


if __name__ == "__main__":
    from gateway import index

    main()
    index.refresh()  # the gateway's index follows the files just written
