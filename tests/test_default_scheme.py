"""The default scheme (common/default_scheme.py) on real committed PDFs: what it passes, and what it must not.

The full measurement over every registered document is scripts/measure_default_scheme.py (minutes, not a test).
These pin one document of each outcome so a change to the default that moves the result is seen here.
"""

from importlib import import_module
from pathlib import Path

import pytest

# `slow` (pytest.ini): a measurement of a scheme no registered document uses, minutes-class on a cold runner;
# run with -m slow when changing common/default_scheme.py.
pytestmark = pytest.mark.slow

from common.licensed_fixtures import require

from scripts.measure_default_scheme import measure


_FCA_FIXTURES = Path(__file__).resolve().parent.parent / "sources" / "fca_guidance" / "tests" / "fixtures"


def _row(issuer, package, slug):
    doc = import_module(package + ".documents").DOCUMENTS[slug]
    return measure(issuer, package, slug, doc)


@pytest.mark.parametrize("issuer,package,slug", [
    ("eba", "sources.eba", "eba-gl-2022-15"),
    ("esma", "sources.esma", "esma35-43-3448"),
    ("fca", "sources.fca_guidance", "fca-ps26-10"),
])
def test_default_alone_passes_the_whole_blocking_bar(issuer, package, slug):
    if issuer == "fca":
        require(_FCA_FIXTURES / "PS26-10.pdf")
    row = _row(issuer, package, slug)
    assert row["status"] == {"gate": "PASS", "poppler": "PASS", "sections": "PASS", "metadata": "PASS"}, row["first"]
    assert row["pass"]


def test_default_alone_passes_words_and_sections_but_not_placement():
    # the Approach Document: every word in poppler's order and every top-level section, but a "6." inside a paragraph is marker-shaped
    # and a person has not declared it prose: the strict gate fails, the best-effort tier passes
    require(_FCA_FIXTURES / "PAYMENTS-APPROACH.pdf")
    row = _row("fca", "sources.fca_guidance", "fca-payments-approach")
    assert row["status"]["gate"] == "FAIL" and row["status"]["poppler"] == row["status"]["sections"] == "PASS"
    assert row["placement_only"] and row["pass_best_effort"] and not row["pass"]


def test_default_alone_cannot_read_a_document_whose_first_heading_is_not_in_its_outline():
    # EBA/GL/2021/02 has neither outline nor contents page: no heading is derived, so text comes before any heading
    row = _row("eba", "sources.eba", "eba-gl-2021-02")
    assert not row["pass"] and not row["pass_best_effort"]
    assert "text before any heading" in row["first"]
