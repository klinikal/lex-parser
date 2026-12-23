"""FG26/10 (CRYPTOPRU 7 overall risk assessment guidance, September 2026): chapters 1-6 of a 28-page Word export."""

import re
import subprocess

import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

FIXTURE = fixture_pdf("fca-fg26-10")


@pytest.fixture(scope="session")
def fg10():
    return built("fca-fg26-10")


def _poppler():
    return subprocess.run(["pdftotext", "-layout", str(FIXTURE), "-"], capture_output=True, text=True,
                          check=True).stdout


def test_six_chapters_and_every_numbered_paragraph_of_the_guidance_pages(fg10):
    """Paragraph numbers counted from poppler's text of pp 1-19 (chapters 4-6 print "4.3." with a stop)."""
    _, data, _ = fg10
    assert [a["number"] for a in data["articles"] if a["type"] == "chapter"] == ["1", "2", "3", "4", "5", "6"]
    guidance = "\n".join(_poppler().split("\f")[:19])
    printed = set(re.findall(r"^[ \t]+(\d{1,2}\.\d{1,3})\.?[ \t]+\S", guidance, flags=re.M))
    served = {p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert served == printed and len(served) == 62


def test_the_feedback_statement_and_respondents_are_not_served(fg10):
    body, data, _ = fg10
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "Feedback statement" not in text and "non-confidential respondents" not in text
    assert max(body.pages) == 19


def test_the_chapter_6_group_risk_paragraphs_and_the_encumbered_asset_table_are_whole(fg10):
    _, data, _ = fg10
    units = {p["number"]: p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"]}
    assert units["6.4"].rstrip().endswith("market-making arrangements.")
    # each asset beside its own amounts (the labels used to be read down their column, apart from the figures)
    assert ("Cash & Cash equivalents | £10m | £0 | £10m Debt securities | £30m | £15M (Repo Collateral) | £15m "
            "Equity instruments | £5m | £2M (Borrowed) | £3m Total Assets | £45m | £17m | £28m") in units["4.14"]
