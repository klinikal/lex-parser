"""FG20/1 (Our framework: assessing adequate financial resources, June 2020): an untagged print-out with no numbered paragraphs."""

import re
import subprocess

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

FIXTURE = fixture_pdf("fca-fg20-1")


@pytest.fixture(scope="session")
def fg20():
    return built("fca-fg20-1")


def _pdftotext(first, last):
    return subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(FIXTURE), "-"],
                          capture_output=True, text=True, check=True).stdout


def test_the_chapters_are_the_ones_the_contents_page_lists_and_the_annexes_are_left_out(fg20):
    body, data, _ = fg20
    contents = _pdftotext(1, 1)
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert chapters == {"1": "The purpose of adequate financial resources and our approach",
                        "2": "What we look for from all firms",
                        "3": "Our expectations of firms to reduce potential to cause harm"}
    assert all(title in re.sub(r"\s+", " ", contents) for title in chapters.values())
    assert max(body.pages) == 27 and "Annex" not in " ".join(a["title"] for a in data["articles"])


def test_every_paragraph_of_the_foreword_is_its_own_unit_and_no_paragraph_is_numbered(fg20):
    """The foreword prints 15 blocks (the byline and 14 paragraphs, one a lead-in with a list, one opening at the top of p3)."""
    _, data, doc = fg20
    assert doc.numbered_paragraphs == 0 and all(p["number"] == "" for a in data["articles"] for p in a["paragraphs"])
    foreword = next(a for a in data["articles"] if a["title"] == "Foreword")
    blocks = [b for b in re.split(r"\n\s*\n", _pdftotext(2, 3)) if b.strip()]
    prose = [b for b in blocks if not b.lstrip().startswith(("Finalised guidance", "Financial Conduct", "Foreword", "by Megan"))]
    assert len(foreword["paragraphs"]) == 15 and len(prose) >= 16  # poppler's blocks also split each bullet of the list


def test_a_bullet_list_stays_with_its_lead_in_and_the_symbol_font_bullet_is_a_bullet(fg20):
    _, data, _ = fg20
    units = [p["text"] for a in data["articles"] for p in a["paragraphs"]]
    assert not any("\uf0b7" in u for u in units)
    lead = next(u for u in units if u.startswith("Adequacy of financial resources is designed to:"))
    assert lead.count("•") == 2 and lead.endswith("integrity of the UK financial system")
