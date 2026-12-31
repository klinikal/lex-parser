"""The publisher's unapplied effects land on the units they affect (fixture unapplied-effects.xml)."""

from pathlib import Path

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
    }
    assert "unapplied_effects" not in str(data["articles"]) + str(data["annexes"])
