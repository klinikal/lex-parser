"""EBA/GL/2019/04 (ICT and security risk management), the EBA's consolidation of 19 May 2026.

Six pages: after EBA/GL/2025/02 almost all of the 2019 text is "[deleted]" (DORA took it over). What
remains is the compliance chapter, the scope, and section 3.8 (paragraphs 92-98). The consolidation
keeps the printed numbers, so the numbering jumps 9 -> 92, which the scheme declares.
"""

import json
from dataclasses import replace
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2019-04.pdf"
DOC = DOCUMENTS["eba-gl-2019-04"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


@pytest.fixture(scope="module")
def paras(built):
    return {p["id"]: p for a in built[0]["articles"] for p in a["paragraphs"]}


def test_lifecycle_records_the_incorporated_amendment(built):
    life = built[0]["document"]["lifecycle"]
    assert life["status"] == "in_force" and life["published"] == "2026-05-19"
    assert life["amended_by"] == [{"reference": "EBA/GL/2025/02", "state": "incorporated", "applies_from": "2025-05-20"}]


def test_gate_clean_and_the_jump_from_9_to_92_is_declared(built):
    data, body = built
    assert check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs) == []
    numbers = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert numbers == [str(n) for n in list(range(1, 10)) + list(range(92, 99))]
    # an UNdeclared jump is refused: without it, paragraph 92 is not accepted as a paragraph
    undeclared = replace(DOC.scheme, jumps=())
    problems = check_guidance_document(body, data, undeclared, DOC.layout, DOC.numbered_paragraphs)
    assert any("opens like a marker but was not accepted" in p or "expected 10" in p for p in problems), problems[:3]


def test_deleted_sections_are_served_as_deleted_with_their_provenance(built, paras):
    data, body = built
    deleted = [p for p in paras.values() if p["text"].lower() == "[deleted]"]
    assert len(deleted) >= 9  # definitions, repeal, 3.1-3.7
    assert all([a["ref"] for a in p["amendments"]] == ["EBA/GL/2025/02"] for p in deleted if p["id"] != "s-definitions.u1")
    assert body.exclusions["amendment_markers"] == 16
    assert "" not in json.dumps(data, ensure_ascii=False)


def test_section_3_8_survives_with_its_original_numbers_and_no_amendment_mark(paras):
    assert paras["p92"]["text"].startswith("Payment service providers should establish and implement processes")
    assert paras["p98"]["text"].endswith("how such assistance can be obtained.")
    assert all(paras[f"p{n}"]["amendments"] == [] for n in range(92, 99))  # "O": the original text


def test_the_footnote_marker_is_the_real_one_not_the_digit_in_a_consolidation_mark(built, paras):
    # "A1" is a mark, and its digit is not footnote 1
    assert "Regulation (EU) No 1093/2010. In accordance with Article 16(3)" in paras["p1"]["text"]
    assert paras["p3"]["amendments"][0]["ref"] == "EBA/GL/2025/02"


def test_the_mark_count_and_the_one_unopened_end_are_declared_and_gated(built):
    data, body = built
    scheme = DOC.scheme

    def gate(layout):
        return check_guidance_document(body, data, scheme, layout, DOC.numbered_paragraphs)

    assert gate(DOC.layout) == []
    assert body.exclusions["amendment_markers"] == 16 == DOC.layout.amendment_marker_count
    assert any("amendment_markers" in p for p in gate(replace(DOC.layout, amendment_marker_count=15)))
    # the O at the top of page 2 closes a span opened on the cover: any other unmatched end fails
    assert any("never started" in p for p in gate(replace(DOC.layout, amendment_orphan_ends=0)))
    assert any("never started" in p for p in gate(replace(DOC.layout, amendment_orphan_ends=2)))
