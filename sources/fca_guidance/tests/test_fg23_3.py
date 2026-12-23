"""FG23/3 (Cryptoasset Financial Promotions guidance, November 2023): Chapters 1-2 of a 33-page InDesign PDF."""

import re
import subprocess

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

FIXTURE = fixture_pdf("fca-fg23-3")


@pytest.fixture(scope="session")
def fg3():
    return built("fca-fg23-3")


def test_the_two_chapters_are_the_outlines_and_the_annex_is_left_out(fg3):
    body, data, _ = fg3
    outline = [o.title.strip() for o in pypdf.PdfReader(str(FIXTURE)).outline if not isinstance(o, list)]
    assert "Guidance on Cryptoasset Financial Promotions" in outline and "Annex 1 \nFeedback Statement" in outline
    assert [(a["number"], a["title"]) for a in data["articles"] if a["type"] == "chapter"] == [
        ("1", "Summary"), ("2", "Guidance on Cryptoasset Financial Promotions")]
    assert max(body.pages) == 19


def test_every_paragraph_number_poppler_prints_on_pp_3_to_19_is_served(fg3):
    _, data, _ = fg3
    text = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "19", str(FIXTURE), "-"], capture_output=True,
                          text=True, check=True).stdout
    text = text.replace("\f", "\n")  # a form feed opens each page's first line
    printed = set(re.findall(r"^[ \t]{0,12}(\d{1,2}\.\d{1,3})[ \t]+\S", text, flags=re.M))
    served = {p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert served == printed and len(served) == 87


def test_the_bullets_of_2_35_stay_with_2_35_and_the_lettered_list_is_in_2_33(fg3):
    """On p10 poppler reads the "2.35" line after the bullets of 2.34 (the page is read by position)."""
    _, data, _ = fg3
    units = {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert units["2.34"]["text"].rstrip().endswith("misleading.")
    assert units["2.35"]["text"].startswith("We also remind firms of our guidance in COBS 4.2.4 G (3)")
    assert "contains sufficient information taking into account" in units["2.35"]["text"]
    assert any("Effective systems and controls" in str(pt) for pt in units["2.33"].get("points", []))
