"""The FCA's Dear CEO letter of 5 March 2024 (anti-money laundering control failings)."""

import pytest

from sources.fca_guidance.tests.conftest import built

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2024-03-05-aml-controls"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_the_appendix_is_served_under_its_four_numbered_parts_and_seven_underlined_headings(letter):
    _, data, doc = letter
    appendix = [a for a in data["articles"] if a["title"].startswith("APPENDIX")]
    assert len(appendix) == 1
    titles = [(f"{a['number']}. " if a["number"] else "") + a["title"] for a in data["articles"]]
    assert titles == list(doc.declared_sections)


def test_the_bullets_stay_in_one_unit_with_the_sentence_that_introduces_them(letter):
    _, data, _ = letter
    units = [p["text"] for a in data["articles"] for p in a["paragraphs"]]
    assert not any(u.startswith("•") for u in units)
    lead = next(u for u in units if "common weaknesses in the following critical areas:" in u)
    assert lead.count("• ") == 4 and "• Business Model" in lead and "• Governance, Management Information" in lead
