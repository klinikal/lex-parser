"""A declared repair that matches nothing, an unreadable contents page, and the label of an unnumbered paragraph that
follows a repeated heading: each was silently accepted or silently wrong."""

import dataclasses

from common import sections
from common.invariants import check_guidance_document
from common.narrative import NumberingScheme, _disambiguate_unnumbered
from common.schema import Article, Paragraph
from common.tests.guidance_support import built


def test_a_declared_word_repair_that_matches_nothing_fails_the_gate():
    doc, data, body, _ = built("eba", "eba-gl-2019-02")
    assert check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs) == []
    layout = dataclasses.replace(doc.layout, word_repairs=doc.layout.word_repairs | {"zzqq xxyy"})
    problems = check_guidance_document(body, data, doc.scheme, layout, doc.numbered_paragraphs)
    assert len(problems) == 1 and "never applied" in problems[0] and "zzqq xxyy" in problems[0], problems


class _Page:
    def extract_text(self):
        raise ValueError("bad stream")


class _Reader:
    pages = [_Page(), _Page()]
    outline = []


def test_an_unreadable_contents_page_is_reported_not_taken_for_no_contents_page():
    errors: list[str] = []
    assert sections._contents(_Reader(), 2, errors) == []
    assert len(errors) == 2 and "unreadable" in errors[0]


def test_a_continuation_label_that_does_not_end_in_a_bracket_keeps_its_last_character():
    def art(i):
        a = Article(type="section", number="1", id=i, title="", ordinal=1, label="Supporting")
        a.paragraphs = [Paragraph(id=i + ".p5", number="5", text="", label="paragraph 5", ordinal=1),
                        Paragraph(id=i + ".r1.u2", number="", text="", label="Supporting, row 1, paragraph 2", ordinal=1)]
        return a

    arts = [art("a"), art("b")]
    _disambiguate_unnumbered(arts, NumberingScheme(closing_blocks=True, noun="paragraph", headings=(), paragraph=r"x"))
    assert arts[0].paragraphs[1].label == "Supporting, row 1, paragraph 2 (after paragraph 5)"


def test_the_gate_derives_the_same_continuation_label_suffix_as_the_parser():
    from types import SimpleNamespace as NS

    from common.invariants import _guidance_positions

    scheme = NumberingScheme(closing_blocks=True, noun="paragraph", headings=(), paragraph=r"x")
    src = [NS(id=i, label="Supporting", paragraphs=[NS(id=i + ".p5"), NS(id=i + ".r1"), NS(id=i + ".r1.u2")]) for i in ("a", "b")]
    served = [{"id": i, "title": "Supporting", "paragraphs": [{"id": i + ".p5", "number": "5", "points": []},
                                       {"id": i + ".r1", "number": "", "points": []},
                                       {"id": i + ".r1.u2", "number": "", "points": []}]} for i in ("a", "b")]
    narrative = NS(articles=src, article_restart={})
    labels = {pid: lab for _, pid, lab in _guidance_positions(served, scheme, narrative, {"a.r1", "b.r1"})}
    assert labels["a.r1.u2"] == "Supporting, row 1, paragraph 2 (after paragraph 5)"
