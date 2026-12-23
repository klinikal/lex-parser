"""The FCA's Dear CEO letter of 7 October 2024 (APP fraud reimbursement): nothing lost, nothing misplaced."""

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf
from sources.fca_guidance.tests.letter_support import leftovers

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2024-10-07-app-fraud"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_every_word_the_pdf_prints_is_served_but_the_declared_date_salutation_and_sign_off(letter):
    """Against pdftotext -layout, less the declared date, salutation, closing and signatory lines: on the PDF's side only
    five words that carry a footnote number in the PDF's text, a bracket and "processing"; on the served side the same
    words without the number, and the bracket joined to "processing"."""
    _, data, _ = letter
    declared = (r"\d{1,2} October 2024", r"Dear Chief Executive Officer", r"Yours faithfully,",
                r"[A-Z][a-z]+ [A-Z][a-z]+, Director, .*", r"Competition")
    pdf_only, served_only = leftovers(data, fixture_pdf(SLUG), 1, 5, declared)
    assert pdf_only == [")", "Document7", "Note5,", "Requirement2,", "Requirement4", "fraud8.", "issues9.", "processing"]
    assert served_only == ["Document", "Note,", "Requirement", "Requirement,", "fraud.", "issues.", "processing)"]


def test_headings_are_the_printed_ones_and_the_bullets_are_the_three_under_in_particular(letter):
    _, data, doc = letter
    assert [a["title"] for a in data["articles"]] == list(doc.declared_sections)
    lead = next(p["text"] for a in data["articles"] for p in a["paragraphs"] if "PSPs should:" in p["text"])
    assert lead.count("• ") == 3 and "PSPs should: • have effective governance" in lead
    assert len(data["footnotes"]) == 9 and data["footnotes"]["9"].startswith("Regulation 37 of the PSRs 2017")
