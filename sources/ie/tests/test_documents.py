"""Whole-document verification of every fetched Irish instrument (the `documents` tier).

Run with `-m documents` when adding or re-checking an instrument. Each test skips when the
instrument has not been fetched into source_documents/ie/ (scripts/ingest_ie_cli.py fetches it).
"""

import copy
import json

import pytest

from sources.ie.export import to_json
from sources.ie.invariants import check_ie_document
from sources.ie.tests.conftest import IE_SOURCE_DIR

pytestmark = pytest.mark.documents

# file -> (regulations or sections, annexes) as served at the time of writing
DOCUMENTS = {
    "act-2010-6.revised.xml": (221, 4),
    "act-2018-7.revised.xml": (234, 3),
    "act-2013-26.revised.xml": (98, 5),
    "act-2021-3.enacted.xml": (30, 0),
    "si-2018-6.made.html": (145, 1),
    "si-2011-183.made.html": (82, 1),
    "si-2025-80.made.html": (14, 0),
    "si-2025-81.made.html": (420, 9),
    "si-2024-607.made.html": (23, 0),
    "si-2024-147.made.html": (12, 3),
    "si-2017-375.made.html": (148, 5),
    "si-2017-391.made.html": (17, 1),
    "si-2023-10.made.html": (107, 1),
    "act-2023-5.enacted.xml": (98, 0),
}


@pytest.fixture(params=DOCUMENTS)
def parsed(request):
    path = IE_SOURCE_DIR / request.param
    if not path.exists():
        pytest.skip(f"{path} not fetched: run scripts/ingest_ie_cli.py")
    return request.param, path, to_json(path)


def test_every_document_passes_its_gate_with_the_expected_counts(parsed):
    name, path, data = parsed
    notes = []
    assert check_ie_document(path, data, notes=notes) == []
    assert (len(data["articles"]), len(data["annexes"])) == DOCUMENTS[name]
    assert data["parse_notes"]["warnings"] == []


def test_every_document_is_served_whole_by_the_gateway_adapter(parsed, tmp_path, monkeypatch):
    from gateway.adapters import ie

    name, _path, data = parsed
    monkeypatch.setattr(ie, "IE_OUTPUT_DIR", tmp_path)
    doc = data["document"]["id"]
    (tmp_path / (doc.replace("/", "-") + ".json")).write_text(json.dumps(data), encoding="utf-8")
    assert ie.unserved_text(data, ie.provisions(doc)) == []


def test_every_document_gate_catches_a_drop_a_move_and_a_swap(parsed):
    name, path, data = parsed
    n = len(data["articles"])
    for label, mutate in (
        ("drop", lambda d: d["articles"].pop(n // 2)),
        ("move", lambda d: d["articles"].insert(2, d["articles"].pop(n - 2))),
        ("swap", lambda d: d["articles"].__setitem__(slice(1, 3), d["articles"][1:3][::-1])),
    ):
        broken = copy.deepcopy(data)
        mutate(broken)
        assert check_ie_document(path, broken), f"{label} went unnoticed in {name}"


def test_regeneration_is_deterministic(parsed):
    name, path, data = parsed
    assert json.dumps(to_json(path), sort_keys=True) == json.dumps(data, sort_keys=True)


@pytest.mark.network
def test_live_ingest_of_an_act_with_no_revision(tmp_path, monkeypatch):
    from sources.ie import fetch, ingest

    monkeypatch.setattr(fetch, "IE_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest, "IE_OUTPUT_DIR", tmp_path / "out")
    result = ingest.ingest("act/2021/3")
    assert result["status"] == "ok", result
    assert (tmp_path / "src" / "act-2021-3.enacted.xml").exists()


def test_gate_catches_an_unrecorded_or_invented_source_repair(parsed):
    name, path, data = parsed
    broken = copy.deepcopy(data)
    notes = broken["parse_notes"]
    notes["source_repairs"] = notes.get("source_repairs", []) + [
        {"rule": "possessive_apostrophe", "was": "invented", "now": "invented", "where": "nowhere"}]
    assert check_ie_document(path, broken), f"an invented repair went unnoticed in {name}"


def test_gate_catches_a_dropped_declared_repair(parsed):
    name, path, data = parsed
    if not data["parse_notes"].get("source_repairs"):
        pytest.skip("this document has no declared repairs")
    broken = copy.deepcopy(data)
    broken["parse_notes"]["source_repairs"] = broken["parse_notes"]["source_repairs"][1:]
    assert check_ie_document(path, broken), f"a dropped repair went unnoticed in {name}"


def test_gate_catches_a_wrong_picture_account(parsed):
    name, path, data = parsed
    graphics = data["parse_notes"].get("graphics")
    if graphics is None:
        pytest.skip("not an Act")
    broken = copy.deepcopy(data)
    broken["parse_notes"]["graphics"]["decorative"] += 1
    assert check_ie_document(path, broken), f"a wrong picture count went unnoticed in {name}"
