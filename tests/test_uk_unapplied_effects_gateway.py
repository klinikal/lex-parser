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
