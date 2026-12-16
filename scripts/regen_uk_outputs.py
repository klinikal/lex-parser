"""Regenerate every UK output JSON after a parser change.

Deliberately unconditional — it always rewrites all three files, the same
contract as scripts/regen_eu_outputs.py. This exists because it didn't: for
most of this build, output/uk/*.json only refreshed if a human remembered to
re-run the CLI by hand after a parser fix. It didn't happen, the on-disk
JSON silently drifted from what the current parser actually produces, and a
review session spent real effort chasing a "discrepancy" that was purely
stale data — the exact class of problem that let output/secondary/ drift
unnoticed on the EU side for months. A stable diff across runs is the
reproducibility proof; skipping existing files would make "no change"
indistinguishable from "did not run".
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.uk.export import to_json

SLUGS = ["uksi-2017-752", "uksi-2011-99", "uksi-2017-692"]


def main():
    written = 0
    out_dir = OUTPUT_DIR / "uk"
    out_dir.mkdir(parents=True, exist_ok=True)
    for slug in SLUGS:
        src = SOURCE_DIR / "uk" / f"{slug}.xml"
        if not src.exists():
            print(f"skip {slug}: {src} not fetched")
            continue
        out = out_dir / f"{slug}.json"
        out.write_text(json.dumps(to_json(src), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    print(f"\n{written} files regenerated")


if __name__ == "__main__":
    main()
