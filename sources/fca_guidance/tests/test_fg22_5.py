"""FG22/5 (Final non-Handbook Guidance for firms on the Consumer Duty, July 2022): chapters 1-11, a 118-page body."""

import collections
import subprocess


from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest

FG225_FIXTURE = fixture_pdf("fca-fg22-5")


@pytest.fixture(scope="session")
def fg225():
    """(body, data, doc) for fca-fg22-5."""
    return built("fca-fg22-5")


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_page_has_exactly_the_words_poppler_prints(fg225):
    """Page by page, the served body lines carry the same words as poppler -layout, less the running head, the page
    number and the five-line publisher box under 11.43 (declared decoration); bullets and dashes aside."""
    body, _, doc = fg225
    head = collections.Counter("FG22/5 Financial Conduct Authority Chapter FG22/5 Final non-Handbook Guidance for firms "
                               "on the Consumer Duty".split())
    box = collections.Counter(("All our publications are available to download from www.fca.org.uk. If you would like "
                               "to receive this paper in an alternative format, please call 020 7066 7948 or email: "
                               "publications_graphics@fca.org.uk or write to: Editorial and Digital team, Financial "
                               "Conduct Authority, 12 Endeavour Square, London, E20 1JN Sign up for our news and "
                               "publications alerts").split())
    skip = {"•", "–", "-", "|"}  # "|" joins the cells of the row-read table pages
    for page in range(3, 121):
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(FG225_FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout
        theirs = collections.Counter(w for w in text.split() if w not in skip)
        served = collections.Counter(w for ln, pg in zip(body.lines, body.pages) if pg == page for w in ln.split()
                                     if w not in skip)
        extra = head + (box if page == 120 else collections.Counter())
        left = (theirs - served) - extra
        # the head's chapter number and the page number (one token, or "10 0" on p100) are the only other words poppler has and the body has not
        assert sum(left.values()) <= 3 and all(w.isdigit() for w in left), (page, dict(left))
        assert not (served - theirs), (page, dict(served - theirs))


def test_the_page_number_cut_by_kerning_is_still_a_page_number(fg225):
    """p100 prints its number as "10" and "0" (two words); it is removed as furniture like every other page's."""
    body, _, _ = fg225
    assert "10 0" in body.furniture[100] and body.exclusions["page_number_lines"] == 118
    assert body.exclusions["decoration_lines"] == 5


