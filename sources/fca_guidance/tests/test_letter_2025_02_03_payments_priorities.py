"""The FCA's portfolio letter of 3 February 2025 (payments priorities): nothing lost, nothing misplaced."""

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf
from sources.fca_guidance.tests.letter_support import leftovers

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2025-02-03-payments-priorities"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_every_word_the_pdf_prints_is_served_but_the_declared_date_salutation_and_sign_off(letter):
    """Against pdftotext -layout, less the declared date, salutation, registered-office line and everything from the
    closing to the end (the sign-off): nothing is left on either side."""
    _, data, _ = letter
    declared = (r"Registered as a Limited Company.*", r"\d{2} February 2025", r"Dear Chief Executive Officer")
    assert leftovers(data, fixture_pdf(SLUG), 1, 6, declared, after=r"Yours faithfully,") == ([], [])


def test_headings_are_the_printed_ones_and_the_bullets_stay_with_their_lead_in(letter):
    _, data, doc = letter
    assert [a["title"] for a in data["articles"]] == list(doc.declared_sections)
    bullets = {a["title"]: sum(p["text"].count("• ") for p in a["paragraphs"]) for a in data["articles"]}
    assert not any(p["text"].startswith("•") for a in data["articles"] for p in a["paragraphs"])
    assert bullets["Safeguarding"] == 3 and bullets["Preparing for the future"] == 2
    assert bullets["Governance, oversight and leadership to help achieve the outcomes"] == 5
    # no lead-in is served without what it introduces (the outcomes on pp 2 and 6 are listed without bullets)
    assert not any(p["text"].rstrip().endswith(":") for a in data["articles"] for p in a["paragraphs"])
