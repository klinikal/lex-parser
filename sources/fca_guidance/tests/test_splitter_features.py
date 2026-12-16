"""The two additive features of common/narrative.py the FCA adapter needs, on
invented lines, and proof that with them off nothing changes."""

from dataclasses import dataclass, field

from common.narrative import HeadingRule, NumberingScheme, PointRule, split
from common.narrative_pdf import NarrativeBody


@dataclass
class TypedBody(NarrativeBody):
    heading_levels: dict = field(default_factory=dict)
    no_marker_lines: frozenset = frozenset()


def _body(lines, levels=None, inert=()):
    return TypedBody(lines=lines, exclusions={}, word_repairs=[], heading_levels=levels or {},
                     no_marker_lines=frozenset(inert))


SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>(?P<n>\d+))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),),
    paragraph=r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))",
    points=(PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),),
    positional_heading_ids=True,
)

LINES = [
    "1 First chapter",                 # 0 typed, level 1, numbered by the rule
    "1.1 Alpha text",                  # 1
    "Intro",                           # 2 typed level 4, unnumbered
    "1.2 Beta text",                   # 3
    "(a) one",                         # 4 a real point
    "(a) a table cell",                # 5 inert: text, not a point
    "2 Second chapter",                # 6
    "Intro",                           # 7 typed, same title as line 2
    "2.1 Gamma text",                  # 8
]
LEVELS = {0: 1, 2: 4, 6: 1, 7: 4}


def test_typed_headings_open_articles_and_a_repeated_title_gets_a_distinct_id():
    n = split(_body(LINES, LEVELS, inert=[5]), SCHEME)
    assert [(a.id, a.label, a.title) for a in n.articles] == [
        ("s1", "Chapter 1", "First chapter"), ("s-2", "Intro", "Intro"), ("s-3", "Intro", "Intro"),
    ]
    assert [p.number for a in n.articles for p in a.paragraphs] == ["1.1", "1.2", "2.1"]


def test_an_inert_line_is_text_of_what_is_open_and_never_a_marker():
    n = split(_body(LINES, LEVELS, inert=[5]), SCHEME)
    p12 = n.articles[1].paragraphs[0]
    assert [pt.key for pt in p12.points] == ["a"]
    assert p12.points[0].text == "one (a) a table cell"
    assert n.unaccepted_markers == []


def test_without_the_inert_declaration_the_same_line_is_reported():
    n = split(_body(LINES, LEVELS), SCHEME)
    assert [t for _, t in n.unaccepted_markers] == ["(a) a table cell"]


def test_off_by_default_nothing_changes_for_a_body_without_the_extra_attributes():
    plain = NumberingScheme(noun="paragraph", headings=(HeadingRule(1, r"(?P<number>\d+) (?P<title>[A-Z].*)"),),
                            paragraph=r"(?P<number>(?P<n>\d+))\.")
    n = split(NarrativeBody(lines=["1 Only chapter", "1. text"], exclusions={}, word_repairs=[]), plain)
    assert [a.id for a in n.articles] == ["s1"]
    unnumbered = NumberingScheme(noun="paragraph", headings=(), literal_headings={"Same": 1},
                                 paragraph=r"(?P<number>(?P<n>\d+))\.")
    n = split(NarrativeBody(lines=["Same", "text", "Same", "more"], exclusions={}, word_repairs=[]), unnumbered)
    assert [a.id for a in n.articles] == ["s-same", "s-same"]  # the old slug ids, collisions and all


def test_an_inert_line_that_is_the_next_marker_is_recorded_for_the_gate():
    lines = ["1 First chapter", "1.1 Alpha", "1.2 Beta", "1.3 Gamma"]
    n = split(_body(lines, {0: 1}, inert=[3]), SCHEME)
    assert n.inert_markers == [(3, "1.3 Gamma")]
    # a jumped number is not "the next marker": merely inert text
    n = split(_body(["1 First chapter", "1.1 Alpha", "1.7 Seven"], {0: 1}, inert=[2]), SCHEME)
    assert n.inert_markers == []
