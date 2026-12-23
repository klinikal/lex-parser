"""Shared by the tests of the FCA letters and reports: every word the PDF prints, against every word served.

The reference is `pdftotext -layout` over the served pages, which did not write the units. The comparison is by word
count, not order (order is the poppler check of `scripts/ingest_guidance.py` and test_reading_order): a word lost, or
one served that the PDF does not print, shows as a leftover on one side.
"""

import collections
import re
import subprocess


def words(text):
    return [t for t in text.split() if t not in ("•", "–", "|")]


def pdf_words(pdf, first, last, furniture=(), after=None):
    """The words of pages first..last, less the lines that are page furniture (a whole line matching a pattern in
    `furniture`), every line from the first one matching `after` to the end (a sign-off), and the bare numbers (page
    numbers, footnote numbers)."""
    out = subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    lines = out.replace("\f", "\n").split("\n")
    if after:
        lines = lines[:next((i for i, ln in enumerate(lines) if re.fullmatch(after, ln.strip())), len(lines))]
    keep = [ln for ln in lines if not any(re.fullmatch(f, ln.strip()) for f in furniture)]
    return [t for t in words(" ".join(keep)) if not t.isdigit()]


def served_words(data):
    out = []
    for a in data["articles"]:
        out += words(a["title"]) + words(a.get("trailing_text") or "")
        for p in a["paragraphs"]:
            out += words(p["text"]) + words(p.get("trailing_text") or "")
            for pt in p.get("points", []):
                out += words(pt["text"])
    for number, text in data["footnotes"].items():
        out += words(text)
    return [t for t in out if not t.isdigit()]


def leftovers(data, pdf, first, last, furniture=(), after=None):
    """(words the PDF prints that are not served, words served that the PDF does not print), as sorted lists."""
    theirs, mine = collections.Counter(pdf_words(pdf, first, last, furniture, after)), collections.Counter(served_words(data))
    return sorted((theirs - mine).elements()), sorted((mine - theirs).elements())
