"""Helpers for committed UK CLML fixture oracles.

These slices live in sources/uk/tests/fixtures/ and are always present in a
fresh clone — unlike source_documents/uk/, which is gitignored.
"""

from __future__ import annotations

import json
from pathlib import Path

UK_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

UK_FIXTURE_NAMES = (
    "block-amendment-quoted",
    "term-multiple-sites",
    "amendment-commentary-ref",
    "schedule",
    "explanatory-notes",
    "table-flattened",
    "p1-p2-p3-nesting",
    "duplicate-source-id",
    "invariants-e2e",
    "sibling-between-paras",
    "schedule-bare-p-wrapper",
    "p1-sibling-text-among-subsections",
    "term-in-heading",
    "schedule-mixed-order",
)

UK_SCHEDULE_FIXTURES = (
    "schedule",
    "table-flattened",
    "duplicate-source-id",
    "invariants-e2e",
    "schedule-bare-p-wrapper",
    "schedule-mixed-order",
)


# The three full statutory instruments the whole-document sweeps ran against
# before fixtures existed. They live in the gitignored source_documents/uk/,
# so they are absent in a fresh clone and their parametrisations skip — but
# where they ARE present the sweeps must still cover them. A fixture slice is
# a floor on coverage, never a replacement for the whole instrument: a slice
# cannot see a defect that only appears at document scale.
REAL_UK_DOCUMENTS = (
    "uksi-2017-752.xml",
    "uksi-2011-99.xml",
    "uksi-2017-692.xml",
)


def load_uk_sweep_input(name: str):
    """Load one input for a whole-document sweep.

    ``name`` is either a committed fixture slice (always present) or one of
    REAL_UK_DOCUMENTS (skipped when source_documents/uk/ is absent).
    """
    from sources.uk.clml import load

    if name in REAL_UK_DOCUMENTS:
        import pytest

        from common.paths import SOURCE_DIR

        path = SOURCE_DIR / "uk" / name
        if not path.exists():
            pytest.skip(f"{path} not fetched — run sources.uk.fetch first")
        return load(path)
    return load_uk_fixture(name)


def uk_fixture_path(name: str) -> Path:
    path = UK_FIXTURES_DIR / f"{name}.xml"
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def load_uk_fixture(name: str):
    from sources.uk.clml import load

    return load(uk_fixture_path(name))


def parse_uk_fixture(name: str) -> dict:
    from sources.uk.export import to_json

    return to_json(uk_fixture_path(name))


def uk_fixture_expected(name: str) -> dict:
    path = UK_FIXTURES_DIR / f"{name}.expected.json"
    return json.loads(path.read_text(encoding="utf-8"))


def assert_expected_subset(actual, expected, path="$"):
    """Every value in `expected` must appear on `actual`. Extra actual keys
    (ordinal, terms_used, empty trailing_text, …) are ignored — the oracle
    records the fields that must stay correct, not the full dataclass dump.
    """
    if isinstance(expected, dict):
        assert isinstance(actual, dict), f"{path}: expected a dict, got {type(actual).__name__}"
        for key, value in expected.items():
            assert key in actual, f"{path}: missing key {key!r}"
            assert_expected_subset(actual[key], value, f"{path}.{key}")
        return
    if isinstance(expected, list):
        assert isinstance(actual, list), f"{path}: expected a list, got {type(actual).__name__}"
        assert len(actual) == len(expected), (
            f"{path}: list length {len(actual)} != expected {len(expected)}"
        )
        for index, (act, exp) in enumerate(zip(actual, expected)):
            assert_expected_subset(act, exp, f"{path}[{index}]")
        return
    assert actual == expected, f"{path}: {actual!r} != {expected!r}"
