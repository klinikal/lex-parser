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
