"""The FCA's Dear CEO letter of 5 March 2024 (anti-money laundering control failings): nothing lost, nothing misplaced."""

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf
from sources.fca_guidance.tests.letter_support import leftovers

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUG = "fca-letter-2024-03-05-aml-controls"


@pytest.fixture(scope="module")
def letter():
    return built(SLUG)


def test_every_word_the_pdf_prints_is_served_but_the_declared_date_email_salutation_and_closing(letter):
    """Against pdftotext -layout, less the declared date, e-mail line, salutation and closing: on the PDF's side the four
    "1." to "4." appendix numbers (served as the headings' own numbers) and two words wrapped at a hyphen ("data-" /
    "led", "third-" / "party"), which are served joined; the author's spaced dash ("details - such") is kept."""
    _, data, _ = letter
    declared = (r"Page \d of 8", r"\d \w+ 2024", r"Email: \S+", r"Dear Chief Executive Officer,", r"Yours faithfully,")
    pdf_only, served_only = leftovers(data, fixture_pdf(SLUG), 1, 8, declared)
    assert pdf_only == ["1.", "2.", "3.", "4.", "data-", "led", "party", "third-"]
    assert served_only == ["data-led", "third-party"]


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
