"""Whole-document verification of the Register documents (the `documents` tier).

Skips when a document has not been ingested (source_documents/au/*.meta.json absent).
"""

import json

import pytest

from sources.au import fetch
from sources.au.ingest import docx_paths
from sources.au.volumes import load
from sources.au.export import to_json
from sources.au.invariants import check_au_document

pytestmark = pytest.mark.documents
METAS = sorted(fetch.AU_SOURCE_DIR.glob("*.meta.json"))


@pytest.mark.parametrize("meta_path", METAS, ids=[m.name for m in METAS])
def test_document_passes_the_gate_and_regenerates_identically(meta_path):
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    paths = docx_paths(meta)
    if not all(p.exists() for p in paths):
        pytest.skip(f"{paths[0].name} not fetched")
    first = to_json(paths, meta)
    doc, vols, _ = load(paths)
    assert check_au_document(doc, first, vols) == []
    assert json.dumps(first, sort_keys=True) == json.dumps(to_json(paths, meta), sort_keys=True)
    # shape checks on what was served: continuation text is never a labelled point's parent, no empty part
    def nested(points):
        for p in points:
            yield p
            yield from nested(p.get("sub_points", []))

    tops = [x for a in first["articles"] for x in a["paragraphs"]] + [
        x for an in first["annexes"] for pt in an["parts"] for x in pt["items"]]
    assert not [p["label"] for t in tops for p in nested(t.get("points") or t.get("sub_points", []))
                if not p["key"] and not p.get("term")]
    assert not [(an["label"], pt["id"]) for an in first["annexes"] for pt in an["parts"]
                if not pt["items"] and not pt.get("notes") and not pt.get("title") and not pt.get("heading")]


# ---- mutation nets on the glossary (data-level, run on the real Corporations Act) -----------------------------

CORPS = "C2004A00818"


@pytest.fixture(scope="module")
def corps_act():
    meta_path = fetch.AU_SOURCE_DIR / f"{CORPS}.meta.json"
    if not meta_path.exists():
        pytest.skip("Corporations Act not fetched")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    paths = docx_paths(meta)
    if not all(p.exists() for p in paths):
        pytest.skip("Corporations Act volumes not fetched")
    return to_json(paths, meta)


def test_glossary_gate_sees_a_dropped_exclusion_lead_in(corps_act):
    import copy

    from sources.au.invariants import check_definitions

    assert check_definitions(corps_act) == []
    mis = next(d for d in corps_act["definitions"] if d["citation_id"] == "section-9-p1-def-managed-investment-scheme")
    assert "but does not include the following" in mis["text"]
    broken = copy.deepcopy(corps_act)
    d = next(d for d in broken["definitions"] if d["citation_id"] == mis["citation_id"])
    d["text"] = d["text"].replace("but does not include the following:", "")
    assert any("managed-investment-scheme" in p for p in check_definitions(broken))


# ---- labels are citations (issue #26) -------------------------------------------------------------------------

REGS = "F2001B00274"


def test_amending_items_are_cited_by_item_and_a_repeat_is_caught():
    import copy

    from sources.au.invariants import advisories, duplicate_label_report

    meta_path = fetch.AU_SOURCE_DIR / f"{REGS}.meta.json"
    if not meta_path.exists():
        pytest.skip("Corporations Regulations not fetched")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    paths = docx_paths(meta)
    if not all(p.exists() for p in paths):
        pytest.skip("Corporations Regulations not fetched")
    data = to_json(paths, meta)
    part = next(p for a in data["annexes"] for p in a["parts"] if p["label"] == "Schedule 10BA Part 3")
    labels = [i["label"] for i in part["items"]]
    assert "Schedule 10BA, Part 3, item 3.12" in labels  # "3.12 After subsection 1021C(5)"
    assert "Schedule 10BA, Part 3, item 3.12, instruction" in labels
    assert any(x.startswith("Schedule 10BA, Part 3, item 3.12, inserted text") for x in labels)
    assert "Schedule 10BA Part 3" not in labels
    assert "amending_item" not in duplicate_label_report(data)
    assert not any("amending_item" in a for a in advisories(data))
    broken = copy.deepcopy(data)
    items = next(p for a in broken["annexes"] for p in a["parts"] if p["label"] == "Schedule 10BA Part 3")["items"]
    items[5]["label"] = items[1]["label"]  # two units of different items answering to one label
    assert duplicate_label_report(broken)["amending_item"]
