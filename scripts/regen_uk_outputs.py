"""Regenerate every UK output JSON after a parser change.

Deliberately unconditional — it always rewrites every file under source_documents/uk/, the same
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



def sources(src_dir=None):
    """Every fetched UK document, SIs and Acts and `<slug>@<date>` versions alike."""
    return sorted((src_dir or SOURCE_DIR / "uk").glob("*.xml"))


def regenerate(src, out_dir):
    """Write one output; mirrors sources.uk.ingest for a dated version."""
    slug = src.stem
    data = to_json(src)
    if "@" in slug:
        requested = slug.split("@", 1)[1]
        if not data["document"]["source_url"].endswith("/" + requested):
            raise RuntimeError(
                f"{src.name}: asked for the {requested} version but the source "
                f"identifies itself as {data['document']['source_url']!r}"
            )
        data["document"]["requested_date"] = requested
    out = out_dir / f"{slug}.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    out_dir = OUTPUT_DIR / "uk"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sources()
    for src in files:
        print(f"wrote {regenerate(src, out_dir)}")
    print(f"\n{len(files)} files regenerated")


if __name__ == "__main__":
    from gateway import index

    main()
    index.refresh()  # the gateway's index follows the files just written
