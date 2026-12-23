"""Two gate checks on invented guidance, so CI runs them: a number a scheme retires, and a diagram a layout declares."""

import copy
from dataclasses import asdict, dataclass, field, replace
from types import SimpleNamespace

import pytest

from common.invariants import _guidance_figure_problems, _retired_number_problems, check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, live_position, split
from common.narrative_pdf import NarrativeBody, _parse_repair, tidy
from sources.fca_guidance.export import attach_figures
from sources.fca_guidance.extract import DESCRIPTION_MAX, Figure


@dataclass
class TypedBody(NarrativeBody):
    heading_levels: dict = field(default_factory=dict)
    no_marker_lines: frozenset = frozenset()


SCHEME = NumberingScheme(
    noun="paragraph", paragraph=r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))", positional_heading_ids=True,
    headings=(HeadingRule(1, r"(?P<number>(?P<n>\d+))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),))
LINES = ["1 Widgets", "Opening", "Some opening words.", "Who is covered", "Any other maker is in the table.", "What to do", "Closing words."]
LEVELS = {0: 1, 1: 4, 3: 4, 5: 4}
# the label "Any other maker" was once read as a heading, s-3 with s-3.u3 under it
RETIRED = replace(SCHEME, retired_positions=((3, "Any other maker"),), retired_unnumbered=((3, "Any other maker"),))


def _articles(scheme):
    return [asdict(a) for a in split(TypedBody(lines=LINES, exclusions={}, word_repairs=[], heading_levels=LEVELS), scheme).articles]


def test_a_retired_number_is_not_used_again_and_later_ids_stay():
    assert [live_position(n, ((2, "x"), (3, "y"))) for n in (1, 2, 3)] == [1, 4, 5]
    ids = [p["id"] for a in _articles(RETIRED) for p in a["paragraphs"]]
    assert ids == ["s-1.u1", "s-2.u2", "s-4.u4"]
    assert _retired_number_problems(_articles(RETIRED), RETIRED) == []


@pytest.mark.parametrize("change, says", [
    ({"retired_positions": ((2, "Any other maker"),)}, "not served between"),
    ({"retired_positions": ((4, "Any other maker"),)}, "no live number on both sides"),
    ({"retired_positions": ((3, "words nobody printed"),)}, "not served between"),
    ({"retired_unnumbered": ((2, "Any other maker"),)}, "not served between"),
    ({"retired_unnumbered": ((99, "Any other maker"),)}, "no live number on both sides"),
])
def test_a_wrong_retired_entry_fails_although_parser_and_positions_agree(change, says):
    """The parse is made with the wrong list, so every id is what the list implies: only the served words give it away."""
    wrong = replace(RETIRED, **change)
    problems = _retired_number_problems(_articles(wrong), wrong)
    assert any(says in p for p in problems), problems


def test_a_retired_number_still_in_use_fails():
    assert any("still in use" in p for p in _retired_number_problems(_articles(SCHEME), RETIRED))


def test_the_document_gate_runs_the_retired_check():
    wrong = replace(RETIRED, retired_positions=((2, "Any other maker"),))
    body = TypedBody(lines=LINES, exclusions={}, word_repairs=[], heading_levels=LEVELS)
    data = {"articles": _articles(wrong), "extraction": {"excluded": {}, "word_repairs": []}}
    assert any("retired_positions" in p for p in check_guidance_document(body, data, wrong))


FIGURE = Figure(page=5, caption="Figure 1: Making a widget", description="A flow chart of three steps from metal to widget.",
                area=(0.0, 0.0, 10.0, 10.0), lines=3)
LAYOUT = SimpleNamespace(figures=(FIGURE,), first_page=1, last_page=9)
BODY = SimpleNamespace(exclusions={"figure_lines": 3}, footnotes={})


def _with_figure():
    articles = [{"id": "s1", "title": "Widgets", "paragraphs": [
        {"id": "p1", "text": "See the chart. Figure 1: Making a widget"}, {"id": "p2", "text": "Other words.", "points": [{"id": "p2.a", "text": "A point."}]}]}]
    attach_figures(articles, SimpleNamespace(layout=LAYOUT, pdf_url="https://example.org/w.pdf"))
    return articles


def test_a_declared_figure_is_attached_to_the_paragraph_with_its_caption():
    articles = _with_figure()
    entry = articles[0]["paragraphs"][0]["figures"][0]
    assert entry["reproduced"] is False and entry["source_url"] == "https://example.org/w.pdf#page=5"
    assert _guidance_figure_problems(BODY, articles, LAYOUT) == []


def test_a_caption_that_is_a_heading_puts_the_figure_on_the_first_paragraph_under_it():
    articles = [{"id": "s1", "title": FIGURE.caption, "paragraphs": [{"id": "p1", "text": "Words."}]}]
    attach_figures(articles, SimpleNamespace(layout=LAYOUT, pdf_url="u"))
    assert "figures" in articles[0]["paragraphs"][0]


def _described_in_text(ps):
    ps[1]["text"] += " " + FIGURE.description


def _moved(ps):
    ps[1]["figures"] = ps[0].pop("figures")


def _undeclared(ps):
    ps[1]["figures"] = [dict(ps[0]["figures"][0], description="another")]


def _dropped(ps):
    del ps[0]["figures"]


def _on_a_point(ps):
    ps[1]["points"][0]["figures"] = ps[0]["figures"]


def _no_note(ps):
    ps[0]["figures"][0]["note"] = ""


def _caption_lost(ps):
    ps[0]["text"] = "See the chart."


@pytest.mark.parametrize("damage, says", [
    (_described_in_text, "served in a text"), (_moved, "its entry is on p2"), (_undeclared, "does not declare"),
    (_dropped, "expected exactly 1"), (_on_a_point, "only a numbered paragraph"), (_no_note, "not-reproduced note"),
    (_caption_lost, "not found in any served"),
])
def test_the_gate_rejects_a_damaged_figure(damage, says):
    articles = copy.deepcopy(_with_figure())
    damage(articles[0]["paragraphs"])
    problems = _guidance_figure_problems(BODY, articles, LAYOUT)
    assert any(says in p for p in problems), problems


@pytest.mark.parametrize("figure, exclusions, says", [
    (replace(FIGURE, lines=4), {"figure_lines": 3}, "the layout declares 4"),
    (replace(FIGURE, page=12), {"figure_lines": 3}, "outside the pages"),
    (replace(FIGURE, area=None, lines=0), {"figure_lines": 3}, "declares no figure area"),
])
def test_the_gate_rejects_a_wrong_declaration(figure, exclusions, says):
    layout = SimpleNamespace(figures=(figure,), first_page=1, last_page=9)
    problems = _guidance_figure_problems(SimpleNamespace(exclusions=exclusions, footnotes={}), _with_figure(), layout)
    assert any(says in p for p in problems), problems


def test_a_long_description_is_refused():
    with pytest.raises(ValueError, match="at most"):
        replace(FIGURE, description="x" * (DESCRIPTION_MAX + 1))


@pytest.mark.parametrize("entry, fragments, joins", [
    ("40 0k+", ("40", "0k+"), (True,)),  # a "+" that ends the entry is text
    ("the se+rvice", ("the", "se", "rvice"), (False, True)),
    ("cus-~tomer", ("cus-", "tomer"), (True,)),
])
def test_the_parts_of_a_declared_repair(entry, fragments, joins):
    import re

    assert _parse_repair(entry) == (fragments, joins)
    assert re.sub(r"~|\+(?!$)", " ", entry) == " ".join(fragments)  # the gate's own reading of an entry (common/invariants.py)


def test_a_stray_stop_after_a_bullet_stays_where_it_is_printed():
    assert tidy("one , two\n• . Three") == "one, two • . Three"
