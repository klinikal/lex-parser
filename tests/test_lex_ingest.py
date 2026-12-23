"""ingest() — the only verb with side effects. No live network by default."""

import pytest

from gateway import verbs
from gateway.adapters import eu, uk


def test_unmatched_reference_is_not_found():
    result = verbs.ingest("what is the meaning of life")
    assert result["status"] == "not_found"


def test_unknown_source_is_an_error():
    result = verbs.ingest("anything", source="sweden")
    assert result["status"] == "error"


def test_ok_passes_the_underlying_result_through(monkeypatch):
    # EU's qa_status survives here rather than becoming an envelope field.
    monkeypatch.setattr(
        eu,
        "ingest",
        lambda ref, force=False: {
            "status": "ok",
            "celex": "32023R1114",
            "qa_status": "full",
            "path": "output/ondemand/32023R1114.json",
            "error": None,
        },
    )
    result = verbs.ingest("Regulation (EU) 2023/1114")
    assert result["status"] == "ok"
    assert result["source"] == "eu"
    assert result["result"]["qa_status"] == "full"
    assert result["result"]["path"].endswith("32023R1114.json")


def test_blocked_maps_to_blocked(monkeypatch):
    monkeypatch.setattr(
        eu,
        "ingest",
        lambda ref, force=False: {
            "status": "blocked",
            "celex": "32023R1114",
            "qa_status": None,
            "path": None,
            "error": "WAF challenge",
        },
    )
    result = verbs.ingest("Regulation (EU) 2023/1114")
    assert result["status"] == "blocked"
    assert "WAF" in result["error"]


@pytest.mark.parametrize("status", ["gate_failed", "incomplete"])
def test_a_failed_gate_is_an_error_with_the_problems_in_error(monkeypatch, status):
    # uk, ie, ca, nl, se, au return gate_failed; the guidance sources return incomplete. Neither is served.
    monkeypatch.setattr(
        uk,
        "ingest",
        lambda ref, force=False: {
            "status": status,
            "id": "uksi/2017/752",
            "path": "output/uk/_failed/uksi-2017-752.json",
            "error": "provision count mismatch",
            "kept_existing": False,
        },
    )
    result = verbs.ingest("uksi/2017/752")
    assert result["status"] == "error"
    assert "provision count mismatch" in result["error"]
    assert result["result"]["kept_existing"] is False


def test_fetch_failed_maps_to_error(monkeypatch):
    monkeypatch.setattr(
        uk,
        "ingest",
        lambda ref, force=False: {
            "status": "fetch_failed",
            "id": "uksi/2017/752",
            "path": None,
            "error": "connection reset",
        },
    )
    assert verbs.ingest("uksi/2017/752")["status"] == "error"


def test_an_exception_from_an_adapter_becomes_an_error_envelope(monkeypatch):
    # The gateway boundary never raises, even when a fetch stack does.
    def boom(ref, force=False):
        raise RuntimeError("playwright not installed")

    monkeypatch.setattr(eu, "ingest", boom)
    result = verbs.ingest("Regulation (EU) 2023/1114")
    assert result["status"] == "error"
    assert "playwright" in result["error"]


def test_force_is_passed_through(monkeypatch):
    seen = {}

    def record(ref, force=False):
        seen["force"] = force
        return {"status": "ok", "id": "uksi/2017/752", "path": "x", "error": None}

    monkeypatch.setattr(uk, "ingest", record)
    verbs.ingest("uksi/2017/752", force=True)
    assert seen["force"] is True


@pytest.mark.network
def test_live_uk_ingest_round_trips():
    # Marked: deselect with -m "not network". legislation.gov.uk needs no
    # browser, so this is the cheapest real end-to-end check available.
    result = verbs.ingest("uksi/2011/99")
    assert result["status"] == "ok"
    assert verbs.get("uksi/2011/99", limit=0)["status"] == "ok"
