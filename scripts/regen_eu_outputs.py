"""Regenerate every EU output JSON after a schema change.

Deliberately unconditional: it rewrites base, secondary and cached on-demand acts. A stable diff
across runs is itself the reproducibility proof; skipping existing files would make "no change"
indistinguishable from "did not run". One act failing does not stop the run or touch its previous
output; outputs are written atomically. `--only <id>` regenerates one document (`mica`,
`secondary/<celex>`, `ondemand/<celex>`, or the bare name), `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from scripts._runner import SKIP, Outcome, gated_write, regen_main  # noqa: E402
from sources.eu.export import to_json  # noqa: E402

BASE = ["mica", "dora", "gdpr", "psd2"]


def main(argv=None):
    documents = {}  # output key -> (source path or None, output path)
    for slug in BASE:
        documents[slug] = (SOURCE_DIR / f"{slug}.html", OUTPUT_DIR / f"{slug}.json")
    for src in sorted((SOURCE_DIR / "secondary").glob("*.html")):
        documents[f"secondary/{src.stem}"] = (src, OUTPUT_DIR / "secondary" / f"{src.stem}.json")
    for out in sorted((OUTPUT_DIR / "ondemand").glob("*.json")):
        documents[f"ondemand/{out.stem}"] = (None, out)

    celex_sources = {}  # celex -> cached capture, learnt from the base and secondary acts as they regenerate

    def regenerate(key, item):
        src, out = item
        if src is None:
            # Explicit ingests take precedence in the gateway. Leaving these untouched lets an old
            # schema hide a freshly regenerated base act's provision labels.
            src = SOURCE_DIR / f"{out.stem}.html"
            if not src.exists():
                src = celex_sources.get(out.stem)
            if src is None or not src.exists():
                raise FileNotFoundError(f"no cached HTML source for {out.stem}")
        elif not src.exists():
            return Outcome(SKIP, None, f"{src} not fetched")
        data = to_json(src)
        if data.get("celex"):
            celex_sources[data["celex"]] = src
        celex_sources.setdefault(src.stem, src)
        return gated_write(out, data)

    return regen_main("regen_eu_outputs.py", __doc__, documents, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
