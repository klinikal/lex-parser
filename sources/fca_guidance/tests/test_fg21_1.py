"""FG21/1 (fair treatment of vulnerable customers, February 2021): Chapters 1-5 of a 57-page InDesign PDF."""

import re
import subprocess

import pypdf
import pytest

from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

FIXTURE = fixture_pdf("fca-fg21-1")


@pytest.fixture(scope="session")
def fg1():
    return built("fca-fg21-1")


def test_the_five_chapters_and_two_appendices_are_the_outlines(fg1):
    body, data, _ = fg1
    outline = [o.title.strip().replace("\n", " ").replace("  ", " ") for o in pypdf.PdfReader(str(FIXTURE)).outline if not isinstance(o, list)]
    top = [f"{a['number']} {a['title']}" if a["type"] == "chapter" else f"Appendix {a['number']} {a['title']}"
           for a in data["articles"] if a["type"] in ("chapter", "appendix")]
    assert [t.replace(" ", "") for t in top] == [t.replace(" ", "") for t in outline[2:]]
    assert max(body.pages) == 56


def test_every_paragraph_number_poppler_prints_is_served_in_the_chapters_and_the_appendices(fg1):
    """Chapters: "1.1" at the margin on pp 3-46. Appendices: "1." at the margin on pp 47-56, restarting at each."""
    _, data, _ = fg1

    def printed(first, last, rx):
        text = subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout.replace("\f", "\n")
        return re.findall(rx, text, flags=re.M)

    allnums = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    chapters = {n for n in allnums if "." in n}
    assert chapters == set(printed(3, 46, r"^[ \t]{0,14}(\d{1,2}\.\d{1,3})[ \t]{3,}\S")) and len(chapters) == 166
    bare = [int(n) for n in allnums if "." not in n]  # the appendices' numbers, in document order
    assert bare == list(range(1, 58)) + list(range(1, 6))
    assert [int(n) for n in printed(47, 54, r"^[ \t]{0,14}(\d{1,2})\.[ \t]{3,}\S")] == list(range(1, 58))


def test_the_box_on_p21_comes_before_3_15_and_the_heading_before_3_17(fg1):
    """Poppler reads the box and the heading away from where they print; the page is read by position."""
    body, _, _ = fg1
    lines = [ln for ln, pg in zip(body.lines, body.pages) if pg == 21]
    assert lines[0].startswith("Signs and phrases to actively look out for")
    assert lines.index("Recording and accessing information about consumers’ needs") < [
        i for i, ln in enumerate(lines) if ln.startswith("3.17 ")][0]


def test_the_wide_words_of_the_bullet_lists_are_spaced(fg1):
    """The text layer prints some bullets run together; the extraction re-spaces them (paragraph 1.9)."""
    _, data, _ = fg1
    text = next(p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"] == "1.9")
    assert "ensure their staff have the right skills and capability" in text


def test_the_two_diagrams_are_declared_not_reproduced_and_their_loose_letters_are_left_out(fg1):
    """Figure 1 (pp 4-5) keeps its boxes' sentences; Figure 2 (p12) keeps only its caption. The letters printed round a circle
    and along slanted edges reach the text layer as loose letters and are counted as figure lines (15 + 20)."""
    body, data, _ = fg1
    text = {p["number"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert "Monitoring and evaluation • Implement appropriate processes" in text["1.10"]
    assert text["1.10"].count("•") == 15 and text["2.15"].endswith("Figure 2 – spectrum of vulnerability")
    assert body.exclusions["figure_lines"] == 35 and "decoration_lines" not in body.exclusions
    figures = {p["number"]: p["figures"][0] for a in data["articles"] for p in a["paragraphs"] if p.get("figures")}
    assert sorted(figures) == ["1.10", "2.15"] and figures["2.15"]["pdf_page"] == 12
    assert "Harm" in figures["2.15"]["description"] and "Harm" not in text["2.15"]
