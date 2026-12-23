"""The FCA's Dear CEO letter of 7 October 2024 (APP fraud reimbursement)."""

import pytest

from sources.fca_guidance.tests.conftest import built

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2024-10-07-app-fraud"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_headings_are_the_printed_ones_and_the_bullets_are_the_three_under_in_particular(letter):
    _, data, doc = letter
    assert [a["title"] for a in data["articles"]] == list(doc.declared_sections)
    lead = next(p["text"] for a in data["articles"] for p in a["paragraphs"] if "PSPs should:" in p["text"])
    assert lead.count("• ") == 3 and "PSPs should: • have effective governance" in lead
    assert len(data["footnotes"]) == 9 and data["footnotes"]["9"].startswith("Regulation 37 of the PSRs 2017")
