"""Regenerate every EU output JSON after a schema change.

Deliberately unconditional: it rewrites base, secondary and cached on-demand acts. A stable diff
across runs is itself the reproducibility proof; skipping existing files would make "no change"
indistinguishable from "did not run". EU has no invariant gate, so nothing here can be rejected. One act failing does not stop the run or touch its previous
output; outputs are written atomically. `--only <id>` regenerates one document (`mica`,
`secondary/<celex>`, `ondemand/<celex>`, or the bare name), `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from common.atomic import write_json_atomic  # noqa: E402
from scripts._runner import OK, SKIP, Outcome, regen_main  # noqa: E402
from sources.eu.export import act_celex, to_json  # noqa: E402
from sources.eu.core import load  # noqa: E402

BASE = ["mica", "dora", "gdpr", "psd2"]


def main(argv=None):
    documents = {}  # output key -> (source path or None, output path)
    for slug in BASE:
        documents[slug] = (SOURCE_DIR / f"{slug}.html", OUTPUT_DIR / f"{slug}.json")
    for src in sorted((SOURCE_DIR / "secondary").glob("*.html")):
        documents[f"secondary/{src.stem}"] = (src, OUTPUT_DIR / "secondary" / f"{src.stem}.json")
    for out in sorted((OUTPUT_DIR / "ondemand").glob("*.json")):
        documents[f"ondemand/{out.stem}"] = (None, out)

    celex_sources = {}  # celex -> cached capture of a base or secondary act, built once, before any regeneration
    noted = []

    def known_sources():
        if not celex_sources:
            for key, (src, _out) in documents.items():
                if src is not None and src.exists():
                    celex = act_celex(load(src))
                    if celex:
                        celex_sources[celex] = src
                    celex_sources.setdefault(src.stem, src)
        return celex_sources

    def regenerate(key, item):
        src, out = item
        if not noted:
            noted.append(True)
            print("EU has no invariant gate: outputs are written as parsed, nothing is rejected")
        if src is None:
            # Explicit ingests take precedence in the gateway. Leaving these untouched lets an old
            # schema hide a freshly regenerated base act's provision labels.
            src = SOURCE_DIR / f"{out.stem}.html"
            if not src.exists():
                src = known_sources().get(out.stem)
            if src is None or not src.exists():
                raise FileNotFoundError(f"no cached HTML source for {out.stem}")
        elif not src.exists():
            return Outcome(SKIP, None, f"{src} not fetched")
        return Outcome(OK, str(write_json_atomic(out, to_json(src))))

    return regen_main("regen_eu_outputs.py", __doc__, documents, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
