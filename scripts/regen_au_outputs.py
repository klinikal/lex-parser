"""Regenerate every Australian output JSON from the cached .docx files and their metadata.

Deliberately unconditional and offline, the same contract as scripts/regen_uk_outputs.py:
it rewrites every output from `source_documents/au/<slug>.meta.json` + the .docx it names,
runs the gate on each, and exits non-zero if any document fails. Run it twice and diff
`output/au/` to prove reproducibility (the output is a pure function of those files).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.au import fetch  # noqa: E402
from sources.au.ingest import docx_paths, ingest_files  # noqa: E402


def main():
    failed = 0
    metas = sorted(fetch.AU_SOURCE_DIR.glob("*.meta.json"))
    for mp in metas:
        slug = mp.name[: -len(".meta.json")]
        meta = json.loads(mp.read_text(encoding="utf-8"))
        paths = docx_paths(meta)
        missing = [p for p in paths if not p.exists()]
        if missing:
            print(f"skip {slug}: {missing[0]} not fetched")
            continue
        result = ingest_files(slug, paths, meta)
        print(f"{result['status']:>11}  {slug}  {result['path']}")
        if result["status"] != "ok":
            failed += 1
            print(f"             {result['error']}")
    print(f"\n{len(metas)} documents, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    from gateway import index

    status = main()
    index.refresh()  # the gateway's index follows the files just written
    sys.exit(status)
