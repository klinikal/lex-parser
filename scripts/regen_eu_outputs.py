"""Regenerate every EU output JSON after a schema change.

Deliberately unconditional — it rewrites base, secondary and cached on-demand acts. A stable diff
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
    sources = {}
    for slug in BASE:
        src = SOURCE_DIR / f"{slug}.html"
        if not src.exists():
            print(f"skip {slug}: {src} not fetched")
            continue
        out = OUTPUT_DIR / f"{slug}.json"
        data = to_json(src)
        if data.get("celex"):
            sources[data["celex"]] = src
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    secondary_src = SOURCE_DIR / "secondary"
    secondary_out = OUTPUT_DIR / "secondary"
    secondary_out.mkdir(parents=True, exist_ok=True)
    for src in sorted(secondary_src.glob("*.html")):
        sources[src.stem] = src
        out = secondary_out / f"{src.stem}.json"
        out.write_text(json.dumps(to_json(src), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    # Explicit ingests take precedence in the gateway. Leaving these untouched
    # lets an old schema hide a freshly regenerated base act's provision labels.
    for out in sorted((OUTPUT_DIR / "ondemand").glob("*.json")):
        src = SOURCE_DIR / f"{out.stem}.html"
        if not src.exists():
            src = sources.get(out.stem)
        if src is None or not src.exists():
            raise FileNotFoundError(f"no cached HTML source for {out.stem}")
        out.write_text(json.dumps(to_json(src), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out}")
        written += 1

    print(f"\n{written} files regenerated")


if __name__ == "__main__":
    from gateway import index

    main()
    index.refresh()  # the gateway's index follows the files just written
