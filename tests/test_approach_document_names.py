"""The names people give the payments Approach Document resolve to it; a second claimant makes the name ambiguous."""

import json

import pytest

from common import instrument_aliases
from gateway import registry, verbs
from gateway.adapters import guidance

SLUG = "fca-payments-approach"
NAMES = ["Approach Document", "FCA Approach Document", "Payment Services Approach Document", "payments approach document",
         "PSRs Approach Document", "Payment Services and Electronic Money Approach Document"]


@pytest.fixture
def held(tmp_path, monkeypatch):
    unit = {"id": "p10.7", "number": "10.7", "label": "paragraph 10.7", "text": "Firms must safeguard funds.", "points": []}
    data = {"document": {"slug": SLUG, "reference": "Payment Services and Electronic Money – Our Approach", "title": "Payment Services and Electronic Money – Our Approach",
                         "issuer": "FCA", "doc_type": "finalised_guidance", "legal_weight": "non_binding_guidance",
                         "lifecycle": {"status": "in_force"}, "tags": None},
            "articles": [{"id": "s10", "label": "Chapter 10", "paragraphs": [unit]}]}
    (tmp_path / "fca").mkdir()
    (tmp_path / "fca" / f"{SLUG}.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    return tmp_path


@pytest.mark.parametrize("name", NAMES + [n.upper() for n in NAMES] + [f" {n.lower()}. " for n in NAMES])
def test_every_name_resolves_to_the_document(held, name):
    adapter, document_id, label = registry.detect(name)
    assert (adapter.NAME, document_id, label) == ("guidance", SLUG, None)
    assert verbs.get(name)["status"] == "ok" or verbs.get(name)["status"] == "too_large"
    assert verbs.validate(name, source="guidance")["status"] == "ok"
    assert verbs.search(["safeguard"], document=name)["provisions"][0]["document_id"] == SLUG
    assert verbs.define("safeguard", document=name)["status"] in ("ok", "not_found", "unsupported", "partial")


@pytest.mark.parametrize("name", NAMES)
def test_a_name_with_a_pinpoint(held, name):
    for ref in (f"{name} 10.7", f"{name}, paragraph 10.7"):
        got = verbs.get(ref)
        assert got["status"] == "ok" and [p["id"] for p in got["provisions"]] == ["p10.7"], ref
    assert verbs.get(name, provision="10.7")["provisions"][0]["id"] == "p10.7"


def test_fg17_6_is_still_not_held(held):
    got = verbs.get("FG17/6")
    assert got["status"] == "not_found" and got["result"]["reason"] == "not_held"


def test_a_second_document_claiming_the_name_makes_it_ambiguous(held, monkeypatch):
    other = {"source": "guidance", "document_id": "fca-other", "aliases": ["Approach Document"]}
    (held / "fca" / "fca-other.json").write_text((held / "fca" / f"{SLUG}.json").read_text(), encoding="utf-8")
    monkeypatch.setattr(guidance, "_paths", lambda: {SLUG: held / "fca" / f"{SLUG}.json", "fca-other": held / "fca" / "fca-other.json"})
    base = list(instrument_aliases.documents())
    monkeypatch.setattr(instrument_aliases, "documents", lambda: [*base, other])
    got = verbs.get("Approach Document")
    assert got["status"] == "ambiguous"
    assert {c["document_id"] for c in got["result"]["candidates"]} == {SLUG, "fca-other"}
    assert verbs.get(SLUG)["status"] == "ok"  # by id it is never ambiguous
