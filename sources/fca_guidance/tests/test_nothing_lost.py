"""Every paragraph number, and every word, that a paper prints is served, and nothing else: one test over the papers.

What each paper leaves out is declared beside it: `(first page, last page, number pattern, how many)` for the numbered papers,
and the furniture and the words left on each side for the letters and the report, which print no paragraph numbers."""

import re
import subprocess

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf
from sources.fca_guidance.tests.letter_support import leftovers

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

NUMBERS = {
    "fca-ps19-3": (3, 26, r"\s{0,3}(\d{1,2}\.\d{1,3})\s{2,}\S", 112),
    "fca-ps23-6": (3, 65, r"\s{0,8}(\d{1,2}\.\d{1,3})\s{2,}\S", 222),
    "fca-gc26-7": (4, 23, r"\s{0,8}(\d{1,2}\.\d{1,3})\s{1,3}\S", 90),
    "fca-gc26-9": (26, 54, r"\s{0,8}(\d{1,2}\.\d{1,3})\s{1,3}\S", 142),
    "fca-fg23-3": (3, 19, r"\s{0,12}(\d{1,2}\.\d{1,3})\s+\S", 87),
    "fca-fg26-10": (1, 19, r"\s+(\d{1,2}\.\d{1,3})\.?\s+\S", 62),  # chapters 4-6 print "4.3." with a stop
}


@pytest.mark.parametrize("slug", NUMBERS)
def test_every_printed_paragraph_number_is_served_in_order_and_nothing_else(slug):
    _, data, doc = built(slug)
    first, last, pattern, count = NUMBERS[slug]
    layout = subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(fixture_pdf(slug)), "-"],
                            capture_output=True, text=True, check=True).stdout.replace("\f", "\n").split("\n")
    printed = [m.group(1) for ln in layout if (m := re.match(pattern, ln))]
    served = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert served == printed and len(served) == doc.numbered_paragraphs == count


# slug -> (first page, last page, lines that are not served, the line the sign-off starts at, words only the PDF has, words only served)
WORDS = {
    # the four appendix numbers are the headings' own, and two words wrapped at a hyphen are served joined
    "fca-letter-2024-03-05-aml-controls": (
        1, 8, (r"Page \d of 8", r"\d \w+ 2024", r"Email: \S+", r"Dear Chief Executive Officer,", r"Yours faithfully,"), None,
        ["1.", "2.", "3.", "4.", "data-", "led", "party", "third-"], ["data-led", "third-party"]),
    # words that carry a footnote number in the PDF's text, and a bracket served joined to its word
    "fca-letter-2024-10-07-app-fraud": (
        1, 5, (r"\d{1,2} October 2024", r"Dear Chief Executive Officer", r"Yours faithfully,",
               r"[A-Z][a-z]+ [A-Z][a-z]+, Director, .*", r"Competition"), None,
        [")", "Document7", "Note5,", "Requirement2,", "Requirement4", "fraud8.", "issues9.", "processing"],
        ["Document", "Note,", "Requirement", "Requirement,", "fraud.", "issues.", "processing)"]),
    "fca-letter-2025-02-03-payments-priorities": (
        1, 6, (r"Registered as a Limited Company.*", r"\d{2} February 2025", r"Dear Chief Executive Officer"), r"Yours faithfully,", [], []),
    # 22 words of a pull quote on p5 that repeats a sentence above it (declared), and two wraps served joined
    "fca-rp-2026-payments": (
        3, 13, (r"Financial Conduct Authority", r"Regulatory Priorities: Payments"), None, 26, ["wind-down", "wind-down"]),
}


@pytest.mark.parametrize("slug", WORDS)
def test_every_word_the_pdf_prints_is_served_but_the_declared_ones(slug):
    first, last, furniture, after, pdf_side, served_side = WORDS[slug]
    pdf_only, served_only = leftovers(built(slug)[1], fixture_pdf(slug), first, last, furniture, after=after)
    assert (len(pdf_only) if isinstance(pdf_side, int) else pdf_only) == pdf_side and served_only == served_side
