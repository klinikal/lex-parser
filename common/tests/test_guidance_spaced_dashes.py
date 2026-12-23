"""The gate's count of the spaced dashes a guidance scheme declares (`invariants.spaced_dashes`), on made-up lines."""

from types import SimpleNamespace

from common.invariants import spaced_dashes


def _scheme(*kept):
    return SimpleNamespace(keep_spaced_dashes=kept, wrapped_compounds=())


def test_a_dash_before_or_is_counted_only_where_it_is_declared():
    """"signed off - or will review" is a dash; "pre - or post" may be a suspended hyphen, so an undeclared one is left alone."""
    lines = ["has signed off - or will review", "the pre - or post stage", "kept - as printed"]
    assert spaced_dashes(lines, _scheme()) == {"kept - as": 1}
    assert spaced_dashes(lines, _scheme("off - or")) == {"kept - as": 1, "off - or": 1}


def test_a_declared_dash_that_the_body_does_not_print_is_not_counted():
    """Whole words only, and once per occurrence, a line break included, so a stale or miscounted declaration still fails the gate."""
    assert spaced_dashes(["signed off - order it"], _scheme("off - or")) == {"off - order": 1}
    assert spaced_dashes(["signed off -", "or not, signed off - or so"], _scheme("off - or")) == {"off - or": 2}
