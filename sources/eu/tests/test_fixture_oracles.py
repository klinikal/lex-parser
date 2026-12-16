"""Committed regression oracles for source-independent EU parser coverage."""

import json
from pathlib import Path

import pytest

from sources.eu.export import to_json


FIXTURES = Path(__file__).parent / "fixtures"

# Explicit, not globbed. A glob silently shrinks the suite when a fixture
# pair is deleted — the parametrisation just gets shorter and the run stays
# green, so coverage can be removed without anything going red. Naming them
# here means a missing pair fails. Adding a fixture means adding its name.
ORACLE_NAMES = (
    "annex_parts_items",
    "bare_letter_keys",
    "consolidated_4mld",
    "duplicate_point_ids",
    "formula_table",
    "infringement_list",
    "lettered_points",
    "literal_data_table",
    "multi_p_recital",
    "trailing_text",
    "unnumbered_annex",
)


def test_every_committed_fixture_is_named_in_oracle_names():
    """The other direction: a fixture added to the directory but not listed
    above would never run. Keeps the explicit list honest."""
    on_disk = sorted(
        path.stem.removesuffix(".expected") for path in FIXTURES.glob("*.expected.json")
    )
    assert on_disk == sorted(ORACLE_NAMES)


@pytest.mark.parametrize("name", ORACLE_NAMES)
def test_fixture_oracle(name):
    expected_path = FIXTURES / f"{name}.expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))

    assert to_json(FIXTURES / f"{name}.html") == expected
