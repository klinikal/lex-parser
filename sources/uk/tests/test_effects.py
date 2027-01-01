"""The publisher's unapplied effects land on the units they affect (fixture unapplied-effects.xml)."""

import json
from pathlib import Path

import pytest

import sources.uk.ingest as ingest_module
from scripts.regen_uk_outputs import regenerate
from sources.uk.export import to_json

FIXTURES = Path(__file__).parent / "fixtures"
AS_AT = "2026-12-31"


def _units(data):
    out = {}

    def visit(node):
        if isinstance(node, dict):
            if isinstance(node.get("id"), str):
                out.setdefault(node["id"], node)
            for key, value in node.items():
                if key != "amendments":
                    visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(data["articles"])
    return out


def _parse(name="unapplied-effects"):
    return to_json(FIXTURES / f"{name}.xml", as_at=AS_AT)


def test_in_force_effect_sits_on_its_unit():
    [effect] = _units(_parse())["regulation-1"]["unapplied_effects"]
    assert effect["status"] == "in_force"
    assert effect["in_force_from"] == "2020-12-31"
    assert effect["type"] == "omitted"
    assert effect["affecting_instrument"] == "uksi/2019/1"
    assert effect["affecting_provision"] == "reg. 5"


def test_future_dated_effect_is_pending_not_missing():
    effects = _units(_parse())["regulation-2"]["unapplied_effects"]
    future = [e for e in effects if e["effect_id"] == "key-future"][0]
    assert future["status"] == "pending"
    assert future["in_force_from"] == "2030-01-01"


def test_pending_status_depends_on_the_as_at_date():
    data = to_json(FIXTURES / "unapplied-effects.xml", as_at="2031-01-01")
    future = [e for e in _units(data)["regulation-2"]["unapplied_effects"] if e["effect_id"] == "key-future"][0]
    assert future["status"] == "in_force"


def test_undated_effect_is_reported_undated_never_guessed():
    [effect] = _units(_parse())["regulation-3-1"]["unapplied_effects"]
    assert effect["status"] == "undated"
    assert effect["in_force_from"] is None
    assert effect["prospective"] is True
    assert "unapplied_effects" not in _units(_parse())["regulation-3-2"]  # a sibling is untouched


def test_target_not_in_the_text_is_reported_at_document_level():
    summary = _parse()["unapplied_effects"]
    [lost] = summary["unplaced"]
    assert lost["target_ref"] == "regulation-1A"
    assert lost["reason"] == "not yet in the text"
    assert lost["affecting_instrument"] == "uksi/2030/9"


def test_effect_inside_a_unit_without_its_own_unit_is_carried_by_the_enclosing_unit_flagged_inexact():
    effects = _units(_parse())["regulation-2"]["unapplied_effects"]
    inner = [e for e in effects if e["effect_id"] == "key-inexact"][0]
    assert inner["exact"] is False and inner["target_ref"] == "regulation-2-9"
    assert inner["qualification"] == ["for specified purposes"]
    assert inner["status"] == "in_force"


def test_effect_naming_no_provision_is_document_wide():
    [wide] = _parse()["unapplied_effects"]["document_wide"]
    assert wide["effect_id"] == "key-wide"


def test_document_counts_cover_every_effect():
    summary = _parse()["unapplied_effects"]
    assert summary["count"] == 6
    assert (summary["in_force"], summary["pending"], summary["undated"]) == (3, 1, 2)
    assert summary["as_at"] == AS_AT


def test_document_with_no_unapplied_effects_only_gains_an_empty_summary():
    data = _parse("schedule-mixed-order")
    basis = data["unapplied_effects"].pop("as_at_basis")
    assert basis.startswith("parse date")
    assert data["unapplied_effects"] == {
        "as_at": AS_AT, "count": 0, "in_force": 0, "pending": 0, "undated": 0, "document_wide": [], "unplaced": [],
        "not_to_be_applied": [],
    }
    assert "unapplied_effects" not in str(data["articles"]) + str(data["annexes"])


def test_effect_the_publisher_will_never_apply_is_not_a_gap_in_the_text():
    """MLR 2017 reg. 3(1), real metadata: reg. 3(b) of S.I. 2019/253 was omitted before it took effect, so the
    publisher marks it RequiresApplied="false". It is listed for the document, on no unit and in no count."""
    data = _parse("mlr-status-scope")
    never_id = "eff-0b1f781bb2928419b5c5d54ae73ec4a4"
    summary = data["unapplied_effects"]
    [never] = summary["not_to_be_applied"]
    assert never["effect_id"] == never_id and never["target_refs"] == ["regulation-3-1"]
    assert "omitted immediately before IP completion day" in never["note"]
    assert never_id not in str(data["articles"]) + str(data["annexes"])
    assert (summary["count"], summary["in_force"], summary["pending"]) == (2, 0, 2)  # the two marked "true"


# --- a dated version is judged on its own date (#194), through both writers ---

@pytest.fixture
def dated(tmp_path):
    """The fixture as a version of 1 June 2025, its future effect moved to between that date and today."""
    path = tmp_path / "uksi-2099-2@2025-06-01.xml"
    text = (FIXTURES / "unapplied-effects.xml").read_text(encoding="utf-8")
    text = text.replace('Date="2030-01-01"', 'Date="2026-01-01"')
    path.write_text(text.replace("<ukm:Metadata>", "<ukm:Metadata><dc:identifier xmlns:dc=\"http://purl.org/dc/elements/1.1/\">"
                                 "http://www.legislation.gov.uk/uksi/2099/2/2025-06-01</dc:identifier>"), encoding="utf-8")
    return path


def _ingested(path, out, monkeypatch):
    monkeypatch.setattr(ingest_module, "UK_OUTPUT_DIR", out)
    monkeypatch.setattr(ingest_module, "fetch", lambda *args, **kwargs: path)
    result = ingest_module.ingest("uksi/2099/2", date="2025-06-01")
    assert result["status"] == "ok", result


def _regenerated(path, out, monkeypatch):
    regenerate(path, out)


@pytest.mark.parametrize("write", [_ingested, _regenerated])
def test_a_dated_version_is_judged_on_its_own_date(write, dated, tmp_path, monkeypatch):
    write(dated, tmp_path / "out", monkeypatch)
    data = json.loads((tmp_path / "out" / f"{dated.stem}.json").read_text(encoding="utf-8"))
    effects = {e["effect_id"]: e["status"] for e in _units(data)["regulation-2"]["unapplied_effects"]}
    assert effects == {"key-future": "pending", "key-inexact": "in_force"}
    summary = data["unapplied_effects"]
    assert summary["as_at"] == "2025-06-01"
    assert summary["as_at_basis"].startswith("version date")
    assert (summary["in_force"], summary["pending"], summary["undated"]) == (3, 1, 2)
