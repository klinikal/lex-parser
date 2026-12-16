"""FG25/3 (The treatment of politically exposed persons for anti-money laundering purposes, revised 15 July 2025)."""

import collections
import difflib
import re
import subprocess
import unicodedata

import pypdf

from common.sections import check_document_sections
from sources.fca_guidance.tests.conftest import FG25_FIXTURE



def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_numbers_are_the_ones_poppler_prints_and_2_15_is_printed_twice(fg25):
    """The source prints "2.15" twice (the feedback paragraph and, under "Response", the response to it). Both are
    served: the first as paragraph 2.15, the second, which cannot share its number, as the first unit of the Response
    article (`s-10.u4`, its "2.15" kept in the text); the gate and the poppler token check below show every word of both is there, in order."""
    _, data, _ = fg25
    layout = subprocess.run(["pdftotext", "-layout", str(FG25_FIXTURE), "-"], capture_output=True, text=True, check=True).stdout
    printed = [m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s+\S", ln))]
    assert collections.Counter(printed)["2.15"] == 2 and set(printed) == set(_paras(data)) and len(printed) == 38
    units = {p["id"]: p["text"] for a in data["articles"] for p in a["paragraphs"]}
    assert units["p2.15"].startswith("Respondents generally supported our proposed changes")
    assert units["s-10.u4"].startswith("2.15 We understand the challenges that firms may face when operating across multiple")


def test_the_top_level_sections_and_the_unnumbered_guidance_under_them(fg25):
    _, data, _ = fg25
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert chapters == {"1": "Summary", "2": "Feedback statement"}
    titles = [a["title"] for a in data["articles"] if a["type"] != "chapter"]
    assert titles[-3:] == ["Final Guidance", "Summary of the Guidance", "Guidance"]
    guidance = next(a for a in data["articles"] if a["title"] == "Guidance")
    # the finalised guidance itself (pp 8-19) carries no numbers: each block is an unnumbered unit
    assert len(guidance["paragraphs"]) == 52 and all(not p["number"] for p in guidance["paragraphs"])
    assert len(titles) == 17


def test_there_is_no_independent_list_of_sections_and_the_check_says_so(fg25):
    body, _, doc = fg25
    res = check_document_sections(FG25_FIXTURE, body, doc.scheme, doc.layout.first_page, doc.layout.last_page)
    assert res.source is None and res.problems == []  # NOT PROVED: no outline, no contents page
    assert pypdf.PdfReader(str(FG25_FIXTURE)).outline == []


def test_the_cover_shares_page_one_with_chapter_one_and_is_declared_not_served(fg25):
    body, data, doc = fg25
    assert doc.layout.decoration_pages == (1,) and doc.layout.decoration_count == 6
    assert body.exclusions["decoration_lines"] == 6
    served = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "Revised version published" not in served and "FG 25/3" not in served


def test_every_page_has_pypdfs_letters_and_each_footer_says_its_own_number(fg25):
    body, _, _ = fg25
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(FG25_FIXTURE))
    for page in range(1, 20):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 19
    for page in range(1, 20):
        foot = [t for t in body.furniture[page] if re.fullmatch(r"Financial Conduct Authority|Page \d+ of 19", t)]
        assert foot == ["Financial Conduct Authority", f"Page {page} of 19"], page


def test_the_served_text_read_in_full_against_poppler_token_by_token(fg25):
    """Every token of the body, in order, against pdftotext -layout. The only differences are compounds wrapped at their
    hyphen and joined here (the guidance's own "indicators-product" style among them)."""
    _, data, doc = fg25
    layout = subprocess.run(["pdftotext", "-layout", str(FG25_FIXTURE), "-"], capture_output=True, text=True, check=True).stdout
    cover = tuple(doc.layout.decoration_patterns) + (r"Financial Conduct Authority\s+Page \d+ of 19",)
    keep = [ln.strip() for ln in layout.replace("\f", "\n").split("\n")
            if ln.strip() and not any(re.fullmatch(c, ln.strip()) for c in cover)]
    theirs = [t for t in " ".join(keep).split() if t != "•"]
    served = []
    for a in data["articles"]:
        served += [f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"]]
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served += [a["trailing_text"]]
    mine = [t for t in " ".join(served).split() if t != "•"]
    diffs = [(theirs[a:b], mine[c:d]) for op, a, b, c, d in
             difflib.SequenceMatcher(None, theirs, mine, autojunk=False).get_opcodes() if op != "equal"]
    assert len(diffs) == 13 and all(len(t) == 2 and t[0].endswith("-") and m == ["".join(t)] for t, m in diffs), diffs
    assert len(theirs) == 7782


