"""Propose the reviewed split-word list for a guidance document, from poppler.

A PDF that kerns words apart ("o utsourcing", "acti ons") comes out of pypdf
with the fragments separated; poppler's `pdftotext` reads the same pages with
the words whole. This lines the two word streams up and prints each place
where one poppler word is two pypdf words, as a ready-to-paste entry for
`PdfLayout.word_repairs`. It is an authoring aid: a human reads the list
(and the context printed beside each pair) before pasting it, because a pair
that is also two real words elsewhere would be joined everywhere.

    .venv/bin/python scripts/propose_guidance_repairs.py eba-gl-2021-05

Needs `pdftotext` (poppler).
"""

import collections
import difflib
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.narrative_pdf import extract_body
from common.paths import SOURCE_DIR
from sources.eba.documents import resolve


def main() -> int:
    doc = resolve(sys.argv[1])
    pdf = SOURCE_DIR / "eba" / f"{doc.slug}.pdf"
    bare = replace(doc.layout, word_repairs=frozenset(), not_splits=frozenset(), footnote_count=None)
    body = extract_body(pdf, bare)
    words = subprocess.run(
        ["pdftotext", "-f", str(doc.layout.first_page), "-l", str(doc.layout.last_page), str(pdf), "-"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    mine = " ".join(body.lines).split()
    sm = difflib.SequenceMatcher(None, words, mine, autojunk=False)
    pairs: collections.Counter = collections.Counter()
    where: dict[str, str] = {}
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "replace":
            continue
        a, b = words[i1:i2], mine[j1:j2]
        if "".join(a).replace("-", "") != "".join(b).replace("-", "") or len(b) != len(a) + 1:
            continue
        for k in range(len(b) - 1):
            x, y = b[k], b[k + 1]
            if x.endswith("-") and x[:-1] + y in a and x[-2:-1].isalpha() and y[:1].isalpha():
                pair = f"{x}~{y}"  # a word broken at the line end: join and drop the hyphen
                pairs[pair] += 1
                where.setdefault(pair, " ".join(mine[max(0, j1 - 3):j2 + 3]))
            elif b[k] + b[k + 1] in a and x[-1:].isalpha() and y[:1].isalpha():
                pair = f"{x} {y}"
                pairs[pair] += 1
                where.setdefault(pair, " ".join(mine[max(0, j1 - 3):j2 + 3]))
    print(f"{len(pairs)} candidate pairs (count, pair, context):")
    for pair, n in sorted(pairs.items()):
        print(f"  {n:3} {pair!r:28} ...{where[pair]}...")
    print("\nword_repairs=frozenset({" + ", ".join(repr(p) for p in sorted(pairs)) + "}),")
    print(f"\nstill unreviewed by the heuristic after these: {len(set(body.unreviewed_repairs) - set(pairs))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
