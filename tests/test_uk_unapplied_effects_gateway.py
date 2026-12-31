"""The UK adapter serves a unit's unapplied_effects (its own, never inherited) and warns on them."""

from pathlib import Path

from gateway.adapters import uk
from sources.uk.export import to_json

FIXTURE = Path(__file__).parents[1] / "sources/uk/tests/fixtures/unapplied-effects.xml"


def test_units_carry_their_own_effects_and_the_answer_warns():
    data = to_json(FIXTURE, as_at="2026-12-31")
    units = {u["id"]: u for u in uk._build(data, "uksi/2099/2")[0]}
    assert units["regulation-1"]["unapplied_effects"][0]["status"] == "in_force"
    assert "unapplied_effects" not in units["regulation-3-2"]
    [warning] = uk.describe_units("uksi/2099/2", list(units.values()))["warnings"]
    assert "unapplied_effects" in warning
    assert uk.describe_units("uksi/2099/2", [units["regulation-3-2"]]) == {}


def _effect(eid="e1"):
    return {"effect_id": eid, "type": "omitted", "status": "in_force", "in_force_from": "2020-12-31"}


def test_whole_article_effect_is_marked_inherited_on_each_paragraph():
    data = to_json(FIXTURE, as_at="2026-12-31")
    article = data["articles"][2]
    article["unapplied_effects"] = [_effect()]
    units = {u["id"]: u for u in uk._build(data, "uksi/2099/2")[0]}
    assert units["regulation-3-2"]["unapplied_effects"][0]["inherited_from"] == "regulation-3"


def test_article_with_no_paragraphs_and_schedule_with_no_items_still_serve_their_effect():
    data = to_json(FIXTURE, as_at="2026-12-31")
    article = {"id": "regulation-9", "label": "regulation 9", "title": "", "paragraphs": [], "trailing_text": "",
               "unapplied_effects": [_effect("a")]}
    annex = {"id": "schedule-9", "label": "Schedule 9", "title": "", "parts": [], "unapplied_effects": [_effect("b")]}
    data["articles"].append(article)
    data["annexes"].append(annex)
    units = {u["id"]: u for u in uk._build(data, "uksi/2099/2")[0]}
    assert units["regulation-9"]["unapplied_effects"][0]["effect_id"] == "a"
    assert units["schedule-9"]["unapplied_effects"][0]["effect_id"] == "b"


def test_schedule_effect_on_loose_text_is_marked_inherited_and_not_served_twice():
    data = to_json(FIXTURE, as_at="2026-12-31")
    data["annexes"].append({"id": "schedule-8", "label": "Schedule 8", "title": "",
                            "parts": [{"label": "", "items": [], "trailing_text": "Loose text."}],
                            "unapplied_effects": [_effect()]})
    [unit] = [u for u in uk._build(data, "uksi/2099/2")[0] if u["id"].startswith("schedule-8")]
    assert unit["text"] == "Loose text."
    assert unit["unapplied_effects"][0]["inherited_from"] == "schedule-8"
