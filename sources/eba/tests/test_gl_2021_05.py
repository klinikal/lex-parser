"""EBA/GL/2021/05 (internal governance) against the real PDF.

New in this guideline: an Annex whose items restart at "1." (so they need an
identity of their own), footnote markers glued to headings, a paragraph the
PDF prints WITHOUT its number (Addressees), a placeholder deadline
"([dd.mm.yyyy])", a heading that wraps over three lines and is followed by
an unnumbered sentence. Expectations were read off the PDF.
"""

import copy
from dataclasses import asdict, replace
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, UnmappedText, split
from common.narrative_pdf import NarrativeBody
from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2021-05.pdf"
DOC = DOCUMENTS["eba-gl-2021-05"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


@pytest.fixture(scope="module")
def by_id(built):
    data, _ = built
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_the_addressees_paragraph_is_unnumbered_in_the_pdf_and_stays_so(built):
    data, _ = built
    art = next(a for a in data["articles"] if a["id"] == "s-addressees")
    assert [p["number"] for p in art["paragraphs"]] == [""]
    assert art["paragraphs"][0]["text"].startswith("These guidelines are addressed to competent authorities")
    nxt = next(a for a in data["articles"] if a["id"] == "s-scope-of-application")
    assert nxt["paragraphs"][0]["number"] == "6"  # numbering carries on as if it were not there


def test_annex_items_restart_at_one_with_their_own_identity(built, by_id):
    data, _ = built
    annex = next(a for a in data["articles"] if a["type"] == "annex")
    assert (annex["id"], annex["label"], annex["number"]) == ("sannex-I", "Annex I", "I")
    assert annex["title"] == "Aspects to take into account when developing an internal governance policy"
    nums = [p["number"] for p in annex["paragraphs"] if p["number"]]
    assert nums == [str(n) for n in range(1, 11)]
    item4 = by_id["annex-I.p4"]
    assert item4["label"] == "Annex I, paragraph 4"
    assert [(x["key"], [y["key"] for y in x["sub_points"]]) for x in item4["points"]] == [
        ("a", ["i", "ii"]), ("b", ["i", "ii"])]
    assert item4["points"][0]["sub_points"][1]["label"] == "Annex I, paragraph 4(a)(ii)"
    assert "p4" not in by_id or by_id["p4"]["label"] == "paragraph 4"  # the guidelines' own paragraph 4
    assert by_id["p4"]["text"].startswith("Notifications will be published")
    # the sentence after the three-line heading is a paragraph of the annex, not part of its title
    pre = annex["paragraphs"][0]
    assert pre["number"] == "" and pre["text"].startswith("In line with Title III")


def test_headings_with_a_footnote_marker_keep_their_words_not_the_number(built):
    data, _ = built
    titles = {a["id"]: a["title"] for a in data["articles"]}
    assert titles["s5.2"] == "Composition of committees"
    assert titles["s12"] == "Conflict of interest policy for staff"
    assert titles["s20.5"] == "Head of the risk management function"
    assert not any(t[-1:].isdigit() for t in titles.values())


def test_spacing_inside_words_and_quotes_was_repaired(by_id, built):
    assert "‘EBA/GL/2021/05’" in by_id["p3"]["text"]
    everything = str(by_id)
    assert "‘significant changes’" in everything and "‘ significant" not in everything
    assert "[dd.mm.yyyy]" in by_id["p3"]["text"]  # the PDF's own placeholder is kept, not "fixed"


def test_a_restart_heading_must_be_the_lowest_and_a_wrapped_heading_stops_at_its_declared_lines():
    scheme = NumberingScheme(
        noun="paragraph",
        headings=(
            HeadingRule(1, r"(?P<number>\d)\.\s+(?P<title>[A-Z].*)"),
            HeadingRule(2, r"Annex (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Annex", restart=True, lines=2),
            HeadingRule(3, r"Part (?P<number>[A-Z])\s+(?P<title>.+)"),
        ),
    )
    ok = NarrativeBody(lines=["1. Guidelines", "1. Text", "Annex I – A long", "title here", "Preamble sentence.", "1. Item"],
                       exclusions={}, word_repairs=[])
    n = split(ok, scheme)
    annex = next(a for a in n.articles if a.type == "annex")
    assert annex.title == "A long title here"
    assert [p.id for p in annex.paragraphs] == ["sannex-I.u1", "annex-I.p1"]
    nested = NarrativeBody(lines=["1. Guidelines", "1. Text", "Annex I – A long", "title here", "Part A Sub"],
                           exclusions={}, word_repairs=[])
    with pytest.raises(UnmappedText, match="restart"):
        split(nested, scheme)


# --- the numbering-jump and heading-edit attacks, on this document too ---

def test_a_numbering_jump_at_the_last_marker_fails_loudly_in_both_numberings(built):
    data, body = built
    for prefix, label in (("234. ", "main"), ("10. ", "annex")):
        lines = list(body.lines)
        ix = max(i for i, x in enumerate(lines) if x.startswith(prefix))
        lines[ix] = f"{int(prefix[:-2]) + 1}." + lines[ix][len(prefix) - 1:]
        changed = replace(body, lines=lines)
        n = split(changed, DOC.scheme)
        mutated = copy.deepcopy(data)
        mutated["articles"] = [asdict(a) for a in n.articles]
        mutated["extraction"]["headings"] = n.headings
        problems = check_guidance_document(changed, mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
        assert any("opens like a marker but was not accepted" in p for p in problems), (label, problems)


def test_a_punctuation_only_heading_edit_is_caught(built):
    data, body = built
    mutated = copy.deepcopy(data)
    art = next(a for a in mutated["articles"] if a["id"] == "s6.3")
    art["title"] = art["title"].replace("non-standard", "nonstandard")
    problems = check_guidance_document(body, mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any("is not the printed heading" in p for p in problems)


def test_a_section_after_an_annex_goes_on_from_the_main_count_not_the_annexs():
    """The marker scan keeps one running count per numbering namespace (hand-built: no real
    PDF prints a section after its Annex). Main numbering is at 1 when the Annex's items run
    1-2; the tail's unnumbered paragraph that swallowed main paragraph "2." must be flagged."""
    scheme = NumberingScheme(
        noun="paragraph",
        headings=(
            HeadingRule(1, r"Chapter (?P<number>\d)\s+(?P<title>.+)", lines=1),
            HeadingRule(2, r"Annex (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Annex", restart=True),
        ),
    )
    body = NarrativeBody(lines=["Chapter 1 One", "1. First", "Annex I – Ann", "1. Item a", "2. Item b", "3. Item c",
                                "Chapter 2 Two", "Tail text"], exclusions={}, word_repairs=[])
    narrative = split(body, scheme)
    data = {"articles": [asdict(a) for a in narrative.articles],
            "extraction": {"excluded": {}, "word_repairs": [], "headings": narrative.headings}}
    assert not any("marker-shaped" in p for p in check_guidance_document(body, data, scheme))
    tail = next(a for a in data["articles"] if a["title"] == "Two")["paragraphs"][0]
    tail["text"] += " 2. a second main paragraph swallowed"  # main numbering is at 1: "2." is next
    assert any("marker-shaped token '2.'" in p for p in check_guidance_document(body, data, scheme))
