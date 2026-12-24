"""A parent heading with no paragraph of its own is served as a unit, and the sections check proves it.

A heading that is followed at once by a deeper one ("Title III", "4. Guidelines", "FCG 10 Safeguarding") opens no
paragraph. Unless its level is in the scheme's `title_unit_levels` it is in the parse's headings list and in no unit,
so its title is findable nowhere, and a sections check that only compared headings still said PASS. Real PDFs, three
publishers: the committed fixtures.
"""

from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest

from common.licensed_fixtures import require
from common.narrative import split
from common.sections import check_document_sections
from sources.eba import export as eba_export
from sources.eba.documents import DOCUMENTS as EBA
from sources.esma import export as esma_export
from sources.esma.documents import DOCUMENTS as ESMA
from sources.fca_guidance import export as fca_export
from sources.fca_guidance.documents import DOCUMENTS as FCA

ROOT = Path(__file__).resolve().parent.parent / "sources"
# (registry, export module, slug, fixture, parent titles that must be units, the PDF's contents entry the old scheme left unserved)
CASES = {
    "eba-2021-05": (EBA, eba_export, "eba-gl-2021-05", ROOT / "eba/tests/fixtures/EBA-GL-2021-05.pdf",
                    ["Governance framework", "Risk culture and business conduct", "Compliance and reporting obligations", "Guidelines"],
                    "Title III"),
    "eba-2019-02": (EBA, eba_export, "eba-gl-2019-02", ROOT / "eba/tests/fixtures/EBA-GL-2019-02.pdf",
                    ["Assessment of outsourcing arrangements", "Outsourcing process", "Subject matter, scope and definitions"],
                    "Title II"),
    "esma-2030": (ESMA, esma_export, "esma35-1872330276-2030", ROOT / "esma/tests/fixtures/ESMA35-1872330276-2030.pdf",
                  ["Scope", "Legislative references, abbreviations and definitions", "Compliance and reporting obligations"],
                  "Scope"),
    "fca-fcg": (FCA, fca_export, "fca-fcg", ROOT / "fca_guidance/tests/fixtures/FCG.pdf",
                ["Introduction", "Financial crime systems and controls", "Fraud", "Data security"],
                None),
}


@cache
def _build(case):
    registry, export, slug, pdf, _, _ = STABLE[case]
    doc = registry[slug]
    require(pdf)
    data, body = export.build(pdf, doc, None)
    return doc, data, body, pdf


@pytest.mark.parametrize("case", CASES)
def test_parent_headings_are_served_as_units(case):
    _, data, _, _ = _build(case)
    titles = {a["title"] for a in data["articles"]}
    for want in CASES[case][4]:
        assert want in titles, f"{want!r} is a heading of the PDF but no unit carries it"


@pytest.mark.parametrize("case", CASES)
def test_every_heading_a_scheme_declares_is_carried_by_a_unit(case):
    doc, _, body, _ = _build(case)
    n = split(body, doc.scheme)
    served = set(n.article_heading.values())
    unserved = [n.headings[i] for i, lvl in enumerate(n.heading_levels) if lvl in doc.scheme.title_unit_levels and i not in served]
    assert unserved == []


@pytest.mark.parametrize("case", [c for c in CASES if CASES[c][5]])
def test_the_sections_check_names_a_parent_heading_no_unit_carries(case):
    """Red on the old declaration: the same PDF, the same headings, `title_unit_levels` empty. The check used to pass this."""
    doc, _, body, pdf = _build(case)
    lay = doc.layout
    declared = getattr(doc, "declared_sections", ())
    assert not [p for p in check_document_sections(pdf, body, doc.scheme, lay.first_page, lay.last_page, None, (), declared).problems
                if "no unit carries it" in p]
    old = check_document_sections(pdf, body, replace(doc.scheme, title_unit_levels=()), lay.first_page, lay.last_page, None, (), declared)
    named = [p for p in old.problems if "no unit carries it" in p and CASES[case][5] in p]
    assert named, old.problems[:5]


# --- ids are citations: serving a heading must not move any existing unit's id ---------------------------------------

def _units(data):
    out = {}

    def walk(nodes):
        for n in nodes:
            out[n["id"]] = (n.get("label"), n.get("text"), n.get("trailing_text"))
            walk(n.get("points") or [])
            walk(n.get("sub_points") or [])

    for a in data["articles"]:
        out[a["id"]] = (a["label"], a["title"], None)
        walk(a["paragraphs"])
    return out


STABLE = dict(CASES)
STABLE["esma-3172"] = (ESMA, esma_export, "esma35-43-3172", ROOT / "esma/tests/fixtures/ESMA35-43-3172.pdf", [], None)
STABLE["fca-ps25-12"] = (FCA, fca_export, "fca-ps25-12", ROOT / "fca_guidance/tests/fixtures/PS25-12.pdf", [], None)
STABLE["eba-2021-02"] = (EBA, eba_export, "eba-gl-2021-02", ROOT / "eba/tests/fixtures/EBA-GL-2021-02.pdf", [], None)


# eba-2019-02 and esma-2030 guard the id stability per publisher; the other documents' re-run is document verification.
@pytest.mark.parametrize("case", [pytest.param(c, marks=() if c in ("eba-2019-02", "esma-2030", "fca-fcg", "fca-ps25-12")
                                               else pytest.mark.documents) for c in STABLE])
def test_serving_parent_headings_does_not_move_any_existing_id(case):
    """The same document read as it was before (only the levels it already served: `title_unit_levels` without `title_unit_h_levels`) and as it is: every id of the old reading is in the
    new one and names the same unit (same label, same text). Positional documents (`s-<ordinal>`: FCG, PS25/12, ESMA 3172,
    the Approach Document, JMLSG) keep their numbers because the new title units have their own id space (`h-<n>`)."""
    registry, export, slug, pdf, _, _ = STABLE[case]
    doc = registry[slug]
    _, new, _, _ = _build(case)
    old, _ = export.build(pdf, replace(doc, scheme=replace(doc.scheme, title_unit_levels=tuple(l for l in doc.scheme.title_unit_levels if l not in doc.scheme.title_unit_h_levels))), None)
    before, after = _units(old), _units(new)
    moved = {i: (before[i], after.get(i)) for i in before if after.get(i) != before[i]}
    assert moved == {}, list(moved.items())[:3]
