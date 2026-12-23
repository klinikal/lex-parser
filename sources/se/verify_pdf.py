"""Check a lagen.nu artifact against the regulator's own PDF, provision by provision.

Swedish material has no structural ground truth to reconcile against -- no
CLML NumberOfProvisions, no ELI schema. What it does have is the original PDF
FI published, and lagen.nu tags every node with the `page` it came from. That
pairing is enough for a mechanical check: take each provision's words and ask
whether they actually appear on the page it claims.

This is the same "no invented words" direction as sources.uk.invariants' text
check (see that module's docstring for what a word-coverage check can and
cannot prove). It is deliberately ONE direction: it catches a provision whose
text lagen.nu's reformatter invented, moved or mangled. It does NOT prove the
PDF's full content survived into the artifact -- a provision dropped entirely
has no node here to check.

pypdf's extraction is messy by nature (hyphen-wrapped words, ligatures,
soft hyphens, table cells in reading order), so the comparison normalises hard
and scores coverage rather than demanding equality. A score below the
threshold is a lead to investigate, not a proven defect.
"""

import re
import sys
import unicodedata

from common.pdf_text import get_pdf_text
from sources.se.nodes import iter_nodes, node_text  # noqa: F401  (re-exported for tests)

# Swedish keeps å/ä/ö; \w with re.UNICODE covers them. Digits stay in (section
# numbers and cross-references are exactly where a reformatter slips).
_WORD_RE = re.compile(r"\w+", re.UNICODE)
# pypdf line-wraps mid-word as "värdepappers-\nrörelse"; join before tokenising
# or every wrapped word reads as two words that aren't on the page.
_HYPHEN_WRAP_RE = re.compile(r"(\w)[-­]\s*\n\s*(\w)")
_PAGE_BREAK = "\f"

# A provision's text can run past the page it starts on, so a word is looked
# for on its own page plus the next. Widening this further would make the
# check meaningless (every word is somewhere in a 20-page document).
PAGE_SPILL = 1
# Below this fraction of words found, report it. Chosen empirically against
# FFFS 2017:2 -- raise it and pypdf's own noise dominates, lower it and real
# corruption hides.
DEFAULT_THRESHOLD = 0.85
# Very short provisions score coarsely (one missed word in four = 0.75), so
# they are reported only when nothing at all matched.
SHORT_PROVISION_WORDS = 6


def normalise(text):
    """Lowercase, fold accents' composition, join hyphen-wrapped words."""
    text = unicodedata.normalize("NFKC", text)
    text = _HYPHEN_WRAP_RE.sub(r"\1\2", text)
    return text.lower()


def words(text):
    return _WORD_RE.findall(normalise(text))


def page_words(pdf_path):
    """PDF text as a list of per-page word sets, index 0 == printed page 1."""
    text = get_pdf_text(pdf_path)
    return [set(words(page)) for page in text.split(_PAGE_BREAK)]


def check(artifact, pdf_path, threshold=DEFAULT_THRESHOLD, spill=PAGE_SPILL):
    """Return (findings, stats). A finding is one provision worth a human look."""
    pages = page_words(pdf_path)
    findings = []
    checked = 0
    for node, page in iter_nodes(artifact.get("structure") or []):
        text = node_text(node)
        tokens = words(text)
        if not tokens:
            continue
        checked += 1
        if page is None:
            findings.append(_finding(node, text, None, 0.0, "no page attributed"))
            continue
        # pages are 1-based in the artifact, 0-based in the list
        lo = max(0, page - 1)
        hi = min(len(pages), page + spill)
        haystack = set().union(*pages[lo:hi]) if lo < hi else set()
        if not haystack:
            findings.append(_finding(node, text, page, 0.0, f"page {page} outside PDF"))
            continue
        missing = [w for w in tokens if w not in haystack]
        score = 1 - len(missing) / len(tokens)
        short = len(tokens) <= SHORT_PROVISION_WORDS
        if (score < threshold and not short) or (short and score == 0):
            findings.append(_finding(node, text, page, score, "missing: " + " ".join(missing[:8])))
    return findings, {"checked": checked, "flagged": len(findings), "pages": len(pages)}


def _finding(node, text, page, score, note):
    return {
        "id": node.get("id"),
        "type": node.get("type"),
        "page": page,
        "score": round(score, 3),
        "note": note,
        "text": text[:160],
    }


def main(argv):
    if len(argv) < 3:
        print("usage: verify_pdf.py <artifact.json> <source.pdf> [threshold]", file=sys.stderr)
        return 2
    import json

    artifact = json.loads(open(argv[1], encoding="utf-8").read())
    artifact = artifact.get("artifact", artifact)  # accept API envelope or bare artifact
    threshold = float(argv[3]) if len(argv) > 3 else DEFAULT_THRESHOLD
    findings, stats = check(artifact, argv[2], threshold)
    for f in findings:
        print(f"{f['score']:.2f}  p{f['page']}  {f['type']:<10} {f['id'] or '-':<12} {f['note']}")
        print(f"        {f['text']}")
    print(f"\n{stats['flagged']}/{stats['checked']} provisions flagged over {stats['pages']} PDF pages")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
