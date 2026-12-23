"""Three gate checks no CI test reached: left-over body text after the last unit, a served heading that is not the
printed one, and the registry's paragraph-count pin. Invented lines, so none of them can skip."""

import copy
from dataclasses import asdict

from common.invariants import check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, PointRule, split
from common.narrative_pdf import NarrativeBody

SCHEME = NumberingScheme(
    noun="paragraph", headings=(HeadingRule(1, r"Chapter (?P<number>\d+) (?P<title>[A-Z].*)"),),
    paragraph=r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))", points=(PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),))
LINES = ["Chapter 1 First", "1.1 Alpha text", "(a) one", "(b) two", "1.2 Beta text"]


def _gate(lines=LINES, mutate=None, **kwargs):
    narrative = split(NarrativeBody(lines=LINES, exclusions={}, word_repairs=[]), SCHEME)
    data = {"articles": [asdict(a) for a in narrative.articles],
            "extraction": {"excluded": {}, "word_repairs": [], "headings": narrative.headings}}
    if mutate:
        mutate(data)
    return check_guidance_document(NarrativeBody(lines=lines, exclusions={}, word_repairs=[]), data, SCHEME, **kwargs)


def test_body_text_left_after_the_last_unit_fails():
    assert _gate(expected_paragraphs=2) == []  # the unaltered document is clean
    problems = _gate(lines=[*LINES, "Stray words nobody served"])
    assert any("body text not served after the last unit: 'Straywordsnobodyserved'" in p for p in problems), problems


def test_a_served_heading_that_is_not_the_printed_one_fails():
    def forge(data):
        data["articles"][0]["title"] = "Forged"
    assert _gate() == []
    problems = _gate(mutate=forge)
    assert any("is not the printed heading 'Chapter 1 First'" in p for p in problems), problems


def test_a_wrong_registry_paragraph_count_fails():
    assert _gate(expected_paragraphs=2) == []
    problems = _gate(expected_paragraphs=3)
    assert any("2 numbered paragraphs parsed, the registry pins 3" in p for p in problems), problems
