"""Regenerate every Irish output JSON after a parser change.

Unconditional, like scripts/regen_uk_outputs.py: it rewrites every file so a stable diff across
runs is the reproducibility proof. It parses the cached sources under source_documents/ie/ and
runs the gate on each; a file the gate rejects is still written (and reported), as ingest does.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import SOURCE_DIR  # noqa: E402
from sources.ie.ingest import write_document  # noqa: E402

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


def main():
    written, failed = 0, 0
    for slug, name in SOURCES.items():
        src = SOURCE_DIR / "ie" / name
        if not src.exists():
            print(f"skip {slug}: {src} not fetched")
            continue
        _data, problems, path = write_document(src, slug)
        print(f"wrote {path}" + (f"  GATE: {len(problems)} problem(s)" if problems else ""))
        for problem in problems[:5]:
            print(f"    {problem[:200]}")
        written += 1
        failed += bool(problems)
    print(f"\n{written} files regenerated, {failed} failing the gate")
    return 1 if failed else 0


if __name__ == "__main__":
    from gateway import index

    status = main()
    index.refresh()  # the gateway's index follows the files just written
    sys.exit(status)
