"""ESMA public statements on MiCA (6099, 1710, 1631, 1396), committed fixtures.

These statements have no printed paragraph numbers. The spacing separates their paragraphs, including
the closing text that follows lists. 1710 also has a "Warning for consumers" sub-heading.
"""

from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from sources.esma.documents import DOCUMENTS
from sources.esma.export import build

FIX = Path(__file__).parent / "fixtures"
CASES = [
    # slug, fixture, footnotes, section titles, first words of the body, published
    ("esma75-223375936-6099", "ESMA75-223375936-6099", 5, 1, "As recalled by the European Banking", "2025-01-17"),
    ("esma75-113276571-1710", "ESMA75-113276571-1710", 3, 2, "ESMA calls on unauthorised", "2026-06-23"),
    ("esma75-113276571-1631", "ESMA75-113276571-1631", 4, 1, "The Markets in Crypto Assets Regulation", "2025-12-04"),
    ("esma75-453128700-1396", "ESMA75-453128700-1396", 2, 1, "The Markets in Crypto Assets Regulation", "2024-12-17"),
]
IDS = [c[0] for c in CASES]
_cache: dict = {}


def built(slug, fixture):
    if slug not in _cache:
        _cache[slug] = build(FIX / f"{fixture}.pdf", DOCUMENTS[slug])
    return _cache[slug]


def texts(data):
    out = []
    for a in data["articles"]:
        for p in a["paragraphs"]:
            out.append(p["text"])
            out += [q["text"] for q in p["points"]]
    return out


def test_1710_has_a_warning_for_consumers_section():
    data, _ = built("esma75-113276571-1710", "ESMA75-113276571-1710")
    assert [a["title"] for a in data["articles"]][1] == "Warning for consumers"
    statement, warning = (a["paragraphs"] for a in data["articles"])
    assert len(statement) == 6 and len(warning) == 3
    assert statement[2]["text"].startswith("ESMA expects unauthorised CASPs")
    assert len(statement[2]["points"]) == 3
    assert statement[2]["points"][-1]["text"].endswith("client protection requirements.")
    assert statement[3]["text"].startswith("Wind-down arrangements")
    assert warning[0]["text"].startswith("ESMA reminds clients of unauthorised CASPs")


def test_6099_the_close_of_the_list_applies_to_all_three_services():
    data, _ = built("esma75-223375936-6099", "ESMA75-223375936-6099")
    paragraphs = data["articles"][0]["paragraphs"]
    assert len(paragraphs) == 11
    assert len(paragraphs[6]["points"]) == 3
    assert paragraphs[6]["points"][-1]["text"].endswith("or other crypto-assets,")
    assert paragraphs[7]["text"].startswith("are also expected to cease")
    assert paragraphs[8]["text"].startswith("To allow clients")


def test_1396_the_example_and_the_authorisation_guidance_are_separate_paragraphs():
    data, _ = built("esma75-453128700-1396", "ESMA75-453128700-1396")
    paragraphs = data["articles"][0]["paragraphs"]
    assert len(paragraphs) == 5
    assert paragraphs[2]["text"].endswith("applicable AML/CFT requirements.")
    assert paragraphs[3]["text"].startswith("The possible challenges")
    assert paragraphs[4]["text"].startswith("When processing authorisations")


def test_1631_cites_footnote_3_twice_and_the_layout_declares_it():
    import dataclasses
    _, body = built("esma75-113276571-1631", "ESMA75-113276571-1631")
    assert DOC_1631.layout.repeated_footnote_markers == (3,) and body.exclusions["footnote_markers"] == 5
    wrong = dataclasses.replace(DOC_1631.layout, repeated_footnote_markers=())
    with pytest.raises(ValueError, match="footnote 3 has 2 body-side"):
        build(FIX / "ESMA75-113276571-1631.pdf", dataclasses.replace(DOC_1631, layout=wrong))


DOC_1631 = DOCUMENTS["esma75-113276571-1631"]


def test_1631_dash_and_circle_bullets_stay_in_the_text_in_order():
    data, _ = built("esma75-113276571-1631", "ESMA75-113276571-1631")
    paragraphs = data["articles"][0]["paragraphs"]
    assert [q["key"] for q in paragraphs[4]["points"]] == ["i", "ii"]
    assert paragraphs[5]["text"].startswith("Considering the fact")
    assert [p["text"].split()[0] for p in paragraphs[6:]] == ["-", "o", "o", "-", "o", "o", "Finally,", "-", "-"]
    t = " ".join(texts(data))
    assert "wishes to: - Set out its expectation that CASPs not yet authorised under MiCA: o Have implemented" in t
    assert "under MiCA, and - it is important to check" in t




@pytest.mark.parametrize("slug,fixture,notes,sections,start,published", CASES, ids=IDS)
def test_each_statement_has_its_sections_footnotes_and_opening_words(slug, fixture, notes, sections, start, published):
    """Statements have no outline or contents page, so nothing independent lists their sections: the count, the footnotes, the
    publication date and the first words of the body are pinned here (the gate cannot see a unit boundary move)."""
    data, body = built(slug, fixture)
    assert len(data["articles"]) == sections
    assert len(body.footnotes) == notes and body.exclusions["footnote_markers"] >= notes
    assert data["document"]["lifecycle"]["published"] == published == DOCUMENTS[slug].published
    assert any(t.startswith(start) or start in t[:200] for t in texts(data)), start


# Opinions with no outline or contents page: their own section headings are the only list there is (common/tests/
# test_guidance_sections_landing.py::NO_INDEPENDENT_SOURCE reports them as NOT PROVED).
OPINION_SECTIONS = {
    "ESMA75-113276571-1742": ["Introduction and legal basis", "Background", "Opinion", "Conclusion"],
    "ESMA75-453128700-1048": ["1 Legal basis", "2 Background", "3 General considerations",
                              "4 Requirements on the authorisation in the EU and reverse solicitation", "5 Conflicts of interest",
                              "6 Best execution", "7 Obligation to act honestly, fairly and professionally in the best interests of clients",
                              "8 Custody and administration of crypto-assets on behalf of clients",
                              "9 Promotion of common supervisory approaches by ESMA"],
}


@pytest.mark.parametrize("fixture", OPINION_SECTIONS)
def test_an_opinion_without_an_outline_has_its_declared_sections(fixture):
    slug = next(s for s, d in DOCUMENTS.items() if d.reference == fixture)
    data, _ = built(slug, fixture)
    assert data["extraction"]["headings"] == OPINION_SECTIONS[fixture]
