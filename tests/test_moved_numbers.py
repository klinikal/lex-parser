"""A paragraph number the second engine reads elsewhere is explained only if it reappears nearby."""

from common.moved_numbers import WINDOW, unpaired


def test_a_number_that_reappears_within_the_window_is_explained():
    assert unpaired([(500, "33")], [(500 + WINDOW, "33")]) == []
    assert unpaired([(500, "33")], [(500 - 40, "33")]) == []


def test_a_number_that_turns_up_far_away_is_not():
    left = unpaired([(500, "33")], [(500 + WINDOW + 1, "33")])
    assert sorted(left) == [("extra", 500 + WINDOW + 1, "33"), ("missing", 500, "33")]


def test_a_different_number_or_no_partner_is_not_explained_and_a_partner_is_used_once():
    assert unpaired([(10, "33")], [(12, "34")]) == [("missing", 10, "33"), ("extra", 12, "34")]
    assert unpaired([(10, "33")], []) == [("missing", 10, "33")]
    assert unpaired([(10, "33"), (20, "33")], [(15, "33")]) == [("missing", 20, "33")]
