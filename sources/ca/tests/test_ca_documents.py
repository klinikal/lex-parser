"""Whole-document verification of every cached Canadian Act and regulation (`-m documents`).

Needs the XML under source_documents/ca/ (scripts/ingest_ca_cli.py fetches it); skips otherwise.
"""

import pytest

from common.invariants import check_ca_document
from gateway.adapters import ca as adapter
from sources.ca.export import to_json
from sources.ca.fetch import CA_SOURCE_DIR
from sources.ca.laws import load

pytestmark = pytest.mark.documents

PATHS = sorted(CA_SOURCE_DIR.glob("*.xml"))


@pytest.fixture(params=PATHS or [None], ids=lambda p: p.stem if p else "none")
def document(request):
    if request.param is None:
        pytest.skip("no Canadian XML under source_documents/ca/ - run scripts/ingest_ca_cli.py")
    return request.param, to_json(request.param)


def test_invariant_is_clean(document):
    path, data = document
    assert check_ca_document(load(path), data) == []


def test_reparse_is_identical(document):
    path, data = document
    assert to_json(path) == data


def test_served_in_full_with_unique_ids(document):
    path, data = document
    units = adapter._build(data, data["document"]["id"])[0]
    assert units and adapter.unserved_text(data, units) == []
    ids = [u["id"] for u in units]
    assert len(ids) == len(set(ids)) and all(u["label"] for u in units)


def test_provenance_is_recorded(document):
    _path, data = document
    meta = data["document"]
    assert meta["source_commit"] and len(meta["source_commit"]) == 40 and meta["language"] == "en"
