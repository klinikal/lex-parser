"""The FCA's portfolio letter of 3 February 2025 (payments priorities)."""

import pytest

from sources.fca_guidance.tests.conftest import built

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2025-02-03-payments-priorities"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_headings_are_the_printed_ones_and_the_bullets_stay_with_their_lead_in(letter):
    _, data, doc = letter
    assert [a["title"] for a in data["articles"]] == list(doc.declared_sections)
    bullets = {a["title"]: sum(p["text"].count("• ") for p in a["paragraphs"]) for a in data["articles"]}
    assert not any(p["text"].startswith("•") for a in data["articles"] for p in a["paragraphs"])
    assert bullets["Safeguarding"] == 3 and bullets["Preparing for the future"] == 2
    assert bullets["Governance, oversight and leadership to help achieve the outcomes"] == 5
    # no lead-in is served without what it introduces (the outcomes on pp 2 and 6 are listed without bullets)
    assert not any(p["text"].rstrip().endswith(":") for a in data["articles"] for p in a["paragraphs"])
