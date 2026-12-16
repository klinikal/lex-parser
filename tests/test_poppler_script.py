"""The pure helpers of scripts/diff_guidance_vs_poppler.py (the script itself needs poppler)."""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "diff_guidance_vs_poppler", Path(__file__).resolve().parent.parent / "scripts" / "diff_guidance_vs_poppler.py")
script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(script)


def test_a_marker_poppler_boxes_with_its_word_is_taken_off_it():
    words, taken = script.take_unboxed_markers(["financial", "instruments8", "and", "Directive19,", "MiCA21."], [8, 19, 21])
    assert words == ["financial", "instruments", "and", "Directive,", "MiCA."] and taken == [8, 19, 21]


def test_a_number_glued_to_another_digit_is_not_guessed_at():
    """"2015/236621" could be 2015/2366 + 21 or 2015/23662 + 1: only a letter before the digits is
    taken as a marker; the rest stays and shows up in the comparison."""
    words, taken = script.take_unboxed_markers(["2015/236621;"], [21])
    assert words == ["2015/236621;"] and taken == []


def test_a_number_that_is_not_glued_to_anything_is_left_alone_and_not_reported():
    words, taken = script.take_unboxed_markers(["In", "2023", "the", "rule", "9"], [9, 5])
    assert words == ["In", "2023", "the", "rule", "9"] and taken == []


def test_only_the_first_word_carrying_the_number_is_changed():
    words, taken = script.take_unboxed_markers(["term3", "term3"], [3])
    assert words == ["term", "term3"] and taken == [3]


def test_a_wrapped_hyphen_is_joined_to_a_lowercase_continuation_only():
    assert script.merge_wrapped_hyphens(["non-", "advised", "x-", "Y", "up-", "to-date"]) == [
        "non-advised", "x-", "Y", "up-to-date"]


def test_a_lone_number_after_a_word_is_a_marker_boxed_too_large():
    """A footnote number on a heading (10.5pt on 16pt type) is boxed as an ordinary word."""
    words, taken = script.take_unboxed_markers(["knowledge", "and", "competence", "4", "5.1", "General"], [4], lone_numbers=(4,))
    assert words == ["knowledge", "and", "competence", "5.1", "General"] and taken == [4]
    words, taken = script.take_unboxed_markers(["2", "4", "x"], [4], lone_numbers=(4,))  # follows a number: not taken
    assert words == ["2", "4", "x"] and taken == []
    # only a number the layout declares as a heading marker is read that way
    words, taken = script.take_unboxed_markers(["knowledge", "and", "competence", "4", "5.1"], [4])
    assert words == ["knowledge", "and", "competence", "4", "5.1"] and taken == []


def test_a_bracket_printed_apart_from_its_word_joins_it():
    """"( in case" is "(in case" in the served text (tidy closes the gap after a bracket)."""
    assert script.attach_punctuation(["demanded", "(", "in", "case", "of", "(", "x)"]) == ["demanded", "(in", "case", "of", "(x)"]


def test_a_point_is_served_with_brackets_only_when_the_rule_that_read_it_prints_them():
    """One scheme can print "(a)" in one list and "a)" in another."""
    from common.narrative import NumberingScheme, PointRule
    scheme = NumberingScheme(noun="paragraph", headings=(), points=(
        PointRule("paren", r"\((?P<key>[a-z])\)", "alpha"), PointRule("close", r"(?P<key>[a-z])\)", "alpha")))
    data = {"articles": [{"paragraphs": [
        {"number": "1", "text": "x", "points": [{"id": "p1.a", "key": "a", "text": "y", "points": [], "sub_points": []}]},
        {"number": "2", "text": "x", "points": [{"id": "p2.a", "key": "a", "text": "y", "points": [], "sub_points": []}]}]}]}
    kinds = {"p1.a": "paren", "p2.a": "close"}
    assert script.served_words(data, scheme, kinds) == ["1", "x", "(a)", "y", "2", "x", "a", "y"]
