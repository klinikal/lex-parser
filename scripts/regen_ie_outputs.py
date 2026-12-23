"""Regenerate every Irish output JSON after a parser change.

Unconditional, like scripts/regen_uk_outputs.py: it re-parses the cached sources under
source_documents/ie/ and runs the gate on each. A document the gate rejects is reported and its
previous output is kept (ingest writes a rejected file so it can be inspected; a regen must not
replace a good file with one). `--only <slug>` regenerates one document, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import SOURCE_DIR  # noqa: E402
from scripts._runner import SKIP, Outcome, gated_write, regen_main  # noqa: E402
from sources.ie.export import to_json  # noqa: E402
from sources.ie.ingest import IE_OUTPUT_DIR  # noqa: E402
from sources.ie.invariants import check_ie_document  # noqa: E402

# slug -> cached source file
SOURCES = {
    "act-2010-6": "act-2010-6.revised.xml",
    "act-2018-7": "act-2018-7.revised.xml",
    "act-2013-26": "act-2013-26.revised.xml",
    "act-2021-3": "act-2021-3.enacted.xml",
    "act-2010-6@enacted": "act-2010-6.enacted.xml",
    "si-2018-6": "si-2018-6.made.html",
    "si-2011-183": "si-2011-183.made.html",
    "si-2025-80": "si-2025-80.made.html",
    "si-2025-81": "si-2025-81.made.html",
    # financial regulation: crypto-assets, investment firms and Central Bank conduct regulations
    "si-2024-607": "si-2024-607.made.html",
    "si-2024-147": "si-2024-147.made.html",
    "si-2017-375": "si-2017-375.made.html",
    "si-2017-391": "si-2017-391.made.html",
    "si-2023-10": "si-2023-10.made.html",
    "act-2023-5": "act-2023-5.enacted.xml",
}



def regenerate(slug, name):
    src = SOURCE_DIR / "ie" / name
    if not src.exists():
        return Outcome(SKIP, None, f"{src} not fetched")
    data = to_json(src)
    notes: list[str] = []
    problems = check_ie_document(src, data, notes=notes)
    if notes:
        data["parse_notes"]["pdf_differences"] = notes
    return gated_write(IE_OUTPUT_DIR / f"{slug}.json", data, problems)


def main(argv=None):
    unlisted = sorted(p.name for p in (SOURCE_DIR / "ie").glob("*.*") if p.suffix in (".xml", ".html")
                      and p.name not in SOURCES.values())
    if unlisted:
        print(f"warning: cached but not in SOURCES (left stale): {', '.join(unlisted)}", file=sys.stderr)
    return regen_main("regen_ie_outputs.py", __doc__, SOURCES, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
