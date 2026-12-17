"""Whole-document verification of the Register documents (the `documents` tier).

Skips when a document has not been ingested (source_documents/au/*.meta.json absent).
"""

import json

import pytest

from sources.au import fetch
from sources.au.docx import read
from sources.au.export import to_json
from sources.au.invariants import check_au_document

pytestmark = pytest.mark.documents
METAS = sorted(fetch.AU_SOURCE_DIR.glob("*.meta.json"))


@pytest.mark.parametrize("meta_path", METAS, ids=[m.name for m in METAS])
def test_document_passes_the_gate_and_regenerates_identically(meta_path):
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    docx_path = fetch.AU_SOURCE_DIR / f"{meta['version']['docx']}.docx"
    if not docx_path.exists():
        pytest.skip(f"{docx_path.name} not fetched")
    first = to_json(docx_path, meta)
    assert check_au_document(read(docx_path), first) == []
    assert json.dumps(first, sort_keys=True) == json.dumps(to_json(docx_path, meta), sort_keys=True)


@pytest.mark.network
def test_multi_volume_title_is_refused_not_truncated():
    from sources.au.resolve import MultiVolumeUnsupported, resolve

    with pytest.raises(MultiVolumeUnsupported):
        resolve("C2004A00818")
