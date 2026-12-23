"""Regenerate every Australian output JSON from the cached .docx files and their metadata.

Deliberately unconditional and offline, the same contract as scripts/regen_uk_outputs.py:
it rewrites every output from `source_documents/au/<slug>.meta.json` + the .docx it names and
runs the gate on each (sources.au.ingest.ingest_files gates before it writes). Run it twice and
diff `output/au/` to prove reproducibility. `--only <slug>` regenerates one document, `--dry-run`
lists them.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._runner import SKIP, Outcome, regen_main  # noqa: E402
from sources.au import fetch  # noqa: E402
from sources.au.ingest import docx_paths, ingest_files  # noqa: E402


def regenerate(slug, meta_path):
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    paths = docx_paths(meta)
    missing = [p for p in paths if not p.exists()]
    if missing:
        return Outcome(SKIP, None, f"{missing[0]} not fetched")
    result = ingest_files(slug, paths, meta)
    return Outcome(result["status"], result["path"], result["error"])


def main(argv=None):
    metas = {mp.name[: -len(".meta.json")]: mp for mp in sorted(fetch.AU_SOURCE_DIR.glob("*.meta.json"))}
    return regen_main("regen_au_outputs.py", __doc__, metas, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
