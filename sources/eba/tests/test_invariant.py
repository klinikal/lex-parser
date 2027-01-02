"""check_guidance_document against the real parse, and against four real
corruptions of it.

The clean run returning [] is only evidence if the same check is shown
failing on damaged input — a checker that reports nothing is
indistinguishable from one that does nothing (lessons, 2026-09-18).
"""

import copy

from common.invariants import check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, PointRule, split
from common.narrative_pdf import NarrativeBody
from sources.eba.scheme import LAYOUT, SCHEME


def _check(parsed, data=None):
    body, _, clean = parsed
    return check_guidance_document(body, data if data is not None else clean, SCHEME, LAYOUT)


def _para(data, number):
    return next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == number)


def test_a_clean_parse_returns_nothing(parsed):
    assert _check(parsed) == []


def test_corruption_drop_a_marker(parsed):
    # A point loses its marker: continuity of the list breaks. Done on the
    # key only so that this is the continuity check catching it, not the
    # containment check (the text is all still there).
    data = copy.deepcopy(parsed[2])
    _para(data, "9")["points"][1]["key"] = ""
    problems = _check(parsed, data)
    assert any("paragraph p9" in p and "not an unbroken run" in p for p in problems), problems

    # A paragraph loses its number: numbering jumps.
    data = copy.deepcopy(parsed[2])
    _para(data, "30")["number"] = "31"
    problems = _check(parsed, data)
    assert any("expected 30, got 31" in p for p in problems), problems


def test_corruption_delete_a_sentence(parsed):
    data = copy.deepcopy(parsed[2])
    p = _para(data, "3")
    gone = " Any change in the status of compliance must also be reported to EBA."
    assert p["text"].endswith(gone)
    p["text"] = p["text"][: -len(gone)]
    problems = _check(parsed, data)
    assert any("body text not served" in x and "Anychangeinthestatus" in x for x in problems), problems


def test_corruption_insert_a_word(parsed):
    data = copy.deepcopy(parsed[2])
    p = _para(data, "12")
    p["text"] = p["text"].replace("should approve", "should never approve")
    assert "never" in p["text"]
    problems = _check(parsed, data)
    assert any("paragraph p12" in x and "not found in the body" in x for x in problems), problems


def test_corruption_duplicate_a_point(parsed):
    data = copy.deepcopy(parsed[2])
    pts = _para(data, "9")["points"]
    pts.insert(3, copy.deepcopy(pts[2]))  # c) printed twice
    problems = _check(parsed, data)
    assert any("not an unbroken run" in x for x in problems), problems
    assert any("p9.c" in x and "appears 2 times" in x for x in problems), problems
    assert any("p9.c" in x and "not found in the body" in x for x in problems), problems


def _merge_into_previous(owner, victim, marker):
    owner["text"] = owner["text"] + f" {marker} " + victim["text"]


def test_qa_mutation_point_9e_folded_into_9d(parsed):
    data = copy.deepcopy(parsed[2])
    pts = _para(data, "9")["points"]
    e = pts.pop()
    assert e["key"] == "e"
    _merge_into_previous(pts[-1], e, "e)")
    problems = _check(parsed, data)
    assert any("marker-shaped token 'e)'" in x for x in problems), problems
    assert any("p9.e" in x and "missing" in x for x in problems), problems


def test_qa_mutation_nested_18c_d_folded_into_c(parsed):
    data = copy.deepcopy(parsed[2])
    c = _para(data, "18")["points"][2]
    d = c["sub_points"].pop()
    assert d["key"] == "d"
    _merge_into_previous(c["sub_points"][-1], d, "d.")
    problems = _check(parsed, data)
    assert any("marker-shaped token 'd.'" in x for x in problems), problems
    assert any("p18.c.d" in x and "missing" in x for x in problems), problems


def test_qa_mutation_final_paragraph_folded_into_53(parsed):
    data = copy.deepcopy(parsed[2])
    last = data["articles"].pop()
    p54 = last["paragraphs"].pop()
    assert p54["number"] == "54" and not last["paragraphs"]
    p53 = _para(data, "53")
    p53["text"] += f" {last['number']} {last['title']} 54. " + p54["text"]
    p53["points"] = p54["points"]
    problems = _check(parsed, data)
    assert any("marker-shaped token '54.'" in x for x in problems), problems
    assert any("p54" in x and "missing" in x for x in problems), problems


def test_qa_mutation_point_moved_keeping_its_id(parsed):
    # Exactly as QA did: p18.c.d leaves p18.c and is appended to p18 with the
    # SAME id, label and text. Position now implies p18.d.
    data = copy.deepcopy(parsed[2])
    p18 = _para(data, "18")
    d = p18["points"][2]["sub_points"].pop()
    assert d["id"] == "p18.c.d"
    p18["points"].append(d)
    problems = _check(parsed, data)
    assert any("'p18.c.d' does not match its position" in x and "p18.d" in x for x in problems), problems
    assert any("served markers differ" in x for x in problems), problems


def test_a_point_moved_under_the_wrong_parent_is_noticed(parsed):
    data = copy.deepcopy(parsed[2])
    c = _para(data, "18")["points"][2]
    moved = c["sub_points"].pop(0)  # 18(c)(a) becomes a sibling after 18(c)
    _para(data, "18")["points"].append(moved)
    problems = _check(parsed, data)
    assert any("served markers differ" in x for x in problems), problems


def test_a_furniture_line_that_was_not_removed_is_noticed(parsed):
    body, _, data = parsed
    short = NarrativeBody(
        lines=body.lines,
        exclusions={**body.exclusions, "header_lines": 14},
        word_repairs=body.word_repairs,
        footnotes=body.footnotes,
    )
    problems = check_guidance_document(short, data, SCHEME, LAYOUT)
    assert any("header_lines: removed 14, expected one per page (15)" in x for x in problems), problems


def test_a_misreported_exclusion_is_noticed(parsed):
    data = copy.deepcopy(parsed[2])
    data["extraction"]["excluded"]["footnote_lines"] = 0
    assert any("recorded exclusions" in x for x in _check(parsed, data))


def test_a_forged_heading_hides_nothing_reviewer_mutation(parsed):
    # Reviewer's mutation: add '2. <first sentence of para 2>' as a heading
    # and delete that sentence from para 2.
    data = copy.deepcopy(parsed[2])
    p2 = _para(data, '2')
    sentence = p2['text'].split('. ')[0] + '.'
    assert p2['text'].startswith(sentence)
    p2['text'] = p2['text'][len(sentence):].strip()
    data['extraction']['headings'].append('2. ' + sentence)
    problems = _check(parsed, data)
    assert any('extraction.headings differ' in x for x in problems), problems
    assert any('body text not served' in x for x in problems), problems


def test_an_invented_heading_cannot_be_used_to_explain_away_dropped_text(parsed):
    data = copy.deepcopy(parsed[2])
    p = _para(data, "3")
    gone = " Any change in the status of compliance must also be reported to EBA."
    p["text"] = p["text"][: -len(gone)]
    data["extraction"]["headings"].append(gone.strip())
    problems = _check(parsed, data)
    assert any("extraction.headings differ" in x for x in problems), problems


def test_per_chapter_numbering_is_a_declaration_not_a_code_change():
    """The scheme is data. A consultation paper numbers "3.10" per chapter;
    that is expressible with a `scope` group and no change to common/.

    Synthetic by necessity: FCA consultation text is licence-barred from the
    repo (fca.org.uk/legal 3.3), so this uses neutral invented lines and
    proves only that the scheme is accepted and numbering restarts per scope.
    """
    toy = NumberingScheme(
        noun="paragraph",
        headings=(HeadingRule(1, r"Chapter (?P<number>\d+) (?P<title>[A-Z].*)"),),
        paragraph=r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))",
        points=(PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),),
    )
    lines = [
        "Chapter 1 First", "1.1 Alpha text", "(a) one", "(b) two", "1.2 Beta text",
        "Chapter 2 Second", "2.1 Gamma text", "(a) three", "2.2 Delta text",
    ]
    narrative = split(NarrativeBody(lines=lines, exclusions={}, word_repairs=[]), toy)
    paras = [(p.number, p.label, [pt.label for pt in p.points]) for a in narrative.articles for p in a.paragraphs]
    assert paras == [
        ("1.1", "paragraph 1.1", ["paragraph 1.1(a)", "paragraph 1.1(b)"]),
        ("1.2", "paragraph 1.2", []),
        ("2.1", "paragraph 2.1", ["paragraph 2.1(a)"]),
        ("2.2", "paragraph 2.2", []),
    ]
    # "config-only" has to hold for the gate too, not just the splitter.
    from dataclasses import asdict

    data = {
        "articles": [asdict(a) for a in narrative.articles],
        "extraction": {"excluded": {}, "word_repairs": [], "headings": narrative.headings},
    }
    body = NarrativeBody(lines=lines, exclusions={}, word_repairs=[])
    assert check_guidance_document(body, data, toy) == []
    data["articles"][0]["paragraphs"][0]["points"].pop()  # and it still has teeth
    assert check_guidance_document(body, data, toy)


def test_unreviewed_split_word_candidates_fail_the_gate():
    """The heuristic only proposes; a candidate nobody approved is reported,
    not applied, and the invariant refuses the document. GL/2021/05 is used
    because pypdf still splits "the ir" there."""
    from dataclasses import replace

    from common.narrative_pdf import extract_body
    from common.tests.guidance_support import built, pdf_path

    doc, data, _, _ = built("eba", "eba-gl-2021-05")
    layout = replace(doc.layout, word_repairs=doc.layout.word_repairs - {"the ir"})
    body = extract_body(pdf_path("eba", "eba-gl-2021-05"), layout)
    assert body.unreviewed_repairs == ["the ir"]
    assert "the ir" in body.text  # not joined
    problems = check_guidance_document(body, data, doc.scheme, layout, doc.numbered_paragraphs)
    assert any("candidates not reviewed" in x and "the ir" in x for x in problems), problems


def test_a_false_join_is_never_applied():
    """"due to day shifts" must not become "today shifts" just because
    "today" occurs elsewhere. Synthetic lines: the point is the rule."""
    from common.narrative_pdf import repair_split_words

    lines = ["we act today and", "due to day shifts", "r emote"]
    out, repairs, unreviewed = repair_split_words(lines, frozenset({"to", "we", "and", "act", "due"}))
    assert out[1] == "due to day shifts" and "to day" in unreviewed
    # a reviewed rejection silences it, and an approval joins
    out, repairs, unreviewed = repair_split_words(lines, frozenset(), approved=frozenset(), rejected=frozenset({"to day"}))
    assert "to day" not in unreviewed and out[1] == "due to day shifts"
