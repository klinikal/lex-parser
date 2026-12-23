"""check_guidance_document against the real FG17/6 parse, and against real
corruptions of it. A checker that reports nothing is indistinguishable from
one that does nothing, so each corruption must be CAUGHT.

FG17/6's scheme turns off the in-text marker scan (FCA prose cites "section
4.1" and tables read "(a) Securitised assets"), so a merge is caught here by
the id trace and by containment, which these tests pin."""

import copy

from common.invariants import check_guidance_document


def _check(parsed, data=None):
    body, clean, doc = parsed
    return check_guidance_document(body, data if data is not None else clean, doc.scheme, doc.layout,
                                   doc.numbered_paragraphs)


def _para(data, number):
    return next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == number)


def test_a_clean_parse_returns_nothing(parsed):
    assert _check(parsed) == []


def test_corruption_delete_a_sentence(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.2")
    gone = " The glossary of terms, abbreviations and acronyms at the end provides a full list."
    assert p["text"].endswith(gone)
    p["text"] = p["text"][: -len(gone)]
    problems = _check(parsed, data)
    assert any("body text not served" in x and "Theglossaryofterms" in x for x in problems), problems


def test_corruption_insert_a_word(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.3")
    p["text"] = p["text"].replace("is set out in", "is never set out in")
    assert "never" in p["text"]
    problems = _check(parsed, data)
    assert any("paragraph p1.3" in x and "not found in the body" in x for x in problems), problems


def test_corruption_delete_a_whole_paragraph(parsed):
    data = copy.deepcopy(parsed[1])
    art = next(a for a in data["articles"] if any(p["number"] == "1.12" for p in a["paragraphs"]))
    art["paragraphs"] = [p for p in art["paragraphs"] if p["number"] != "1.12"]
    problems = _check(parsed, data)
    assert any("expected 12, got 13" in x and "scope '|1'" in x for x in problems), problems
    assert any("p1.12" in x and "missing" in x for x in problems), problems
    assert any("1451 numbered paragraphs parsed, the registry pins 1452" in x for x in problems), problems


def test_corruption_a_paragraph_number_jumps_within_its_chapter(parsed):
    data = copy.deepcopy(parsed[1])
    _para(data, "1.5")["number"] = "1.6"
    problems = _check(parsed, data)
    assert any("expected 5, got 6" in x and "scope '|1'" in x for x in problems), problems


def test_numbering_is_checked_per_chapter_not_across_them(parsed):
    # 2.1 is not "the paragraph after 1.37": swapping chapter 2's first number is a jump in ITS scope
    data = copy.deepcopy(parsed[1])
    _para(data, "2.1")["number"] = "2.2"
    assert any("expected 1, got 2" in x and "scope '|2'" in x for x in _check(parsed, data))


def test_corruption_drop_a_point_marker(parsed):
    data = copy.deepcopy(parsed[1])
    _para(data, "5.32")["points"][1]["key"] = ""
    problems = _check(parsed, data)
    assert any("paragraph p5.32" in x and "not an unbroken run" in x for x in problems), problems


def test_corruption_duplicate_a_point(parsed):
    data = copy.deepcopy(parsed[1])
    pts = _para(data, "5.32")["points"]
    pts.insert(2, copy.deepcopy(pts[1]))
    problems = _check(parsed, data)
    assert any("p5.32.b" in x and "appears 2 times" in x for x in problems), problems
    assert any("not found in the body" in x for x in problems), problems  # the repeat reads past the original


def test_mutation_point_c_folded_into_b_is_caught_by_the_trace_not_the_scan(parsed):
    data = copy.deepcopy(parsed[1])
    pts = _para(data, "5.32")["points"]
    c = pts.pop()
    assert c["key"] == "c"
    pts[-1]["text"] += " c. " + c["text"]
    problems = _check(parsed, data)
    assert any("p5.32.c" in x and "missing" in x for x in problems), problems


def test_mutation_the_last_paragraph_folded_into_the_one_before(parsed):
    data = copy.deepcopy(parsed[1])
    last = data["articles"][-1]
    p83 = last["paragraphs"].pop()
    assert p83["number"] == "20.83"
    p82 = _para(data, "20.82")
    p82["text"] += " 20.83 " + p83["text"]
    problems = _check(parsed, data)
    assert any("p20.83" in x and "missing" in x for x in problems), problems
    assert any("1451 numbered paragraphs parsed, the registry pins 1452" in x for x in problems), problems


def test_mutation_a_point_moved_keeping_its_id(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "11.41")
    moved = p["points"].pop()  # 11.41(ii) appended to the NEXT paragraph, same id
    _para(data, "11.42")["points"].append(moved)
    problems = _check(parsed, data)
    assert any("does not match its position" in x for x in problems), problems
    assert any("served markers differ" in x for x in problems), problems


def test_a_changed_heading_is_noticed(parsed):
    data = copy.deepcopy(parsed[1])
    art = next(a for a in data["articles"] if a["title"] == "The Handbook")
    art["title"] = "The Rulebook"
    problems = _check(parsed, data)
    assert any("is not the printed heading" in x for x in problems), problems


def test_a_forged_heading_hides_nothing(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.2")
    sentence = p["text"].split(". ")[0] + "."
    p["text"] = p["text"][len(sentence):].strip()
    data["extraction"]["headings"].append(sentence)
    problems = _check(parsed, data)
    assert any("extraction.headings differ" in x for x in problems), problems
    assert any("body text not served" in x for x in problems), problems


def test_a_misreported_exclusion_is_noticed(parsed):
    data = copy.deepcopy(parsed[1])
    data["extraction"]["excluded"]["footnote_markers"] = 35
    assert any("recorded exclusions" in x for x in _check(parsed, data))


def test_a_marker_that_was_not_removed_is_noticed(parsed):
    # If a footnote's marker survived in the body the counts would disagree.
    body, data, doc = parsed
    short = type(body)(lines=body.lines, exclusions={**body.exclusions, "footnote_markers": 35},
                       word_repairs=body.word_repairs, footnotes=body.footnotes,
                       heading_levels=body.heading_levels, no_marker_lines=body.no_marker_lines)
    problems = check_guidance_document(short, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("footnote markers removed do not equal footnotes found" in x for x in problems), problems


def test_a_furniture_line_that_was_not_removed_is_noticed(parsed):
    body, data, doc = parsed
    short = type(body)(lines=body.lines, exclusions={**body.exclusions, "header_lines": 274},
                       word_repairs=body.word_repairs, footnotes=body.footnotes,
                       heading_levels=body.heading_levels, no_marker_lines=body.no_marker_lines)
    problems = check_guidance_document(short, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("header_lines: removed 274, expected one per page (275)" in x for x in problems), problems


def test_a_line_that_opens_like_a_marker_must_be_declared_prose(parsed):
    # Take the declarations away: the wrapped cross-reference "3.69 – 3.72)" at a line start fails.
    from dataclasses import replace

    body, data, doc = parsed
    scheme = replace(doc.scheme, prose_line_starts=())
    problems = check_guidance_document(body, data, scheme, doc.layout, doc.numbered_paragraphs)
    assert sum("opens like a marker but was not accepted" in x for x in problems) == 9, problems


# --- the in-text marker scan is ON for every unit -------------------------

def test_the_scan_is_on_and_every_excused_token_has_a_reason(parsed):
    scheme = parsed[2].scheme
    assert not hasattr(scheme, "scan_markers_in_text")
    assert scheme.scan_ignore and all(len(e) == 2 and e[0] and len(e[1]) > 20 for e in scheme.scan_ignore)


def test_a_marker_shaped_token_injected_into_a_paragraph_is_caught(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.3")
    p["text"] += " 1.4 an absorbed paragraph"
    assert any("marker-shaped token '1.4'" in x for x in _check(parsed, data))


def test_a_marker_shaped_token_injected_into_point_text_is_caught(parsed):
    data = copy.deepcopy(parsed[1])
    pt = _para(data, "5.32")["points"][1]  # (b); the next sibling is "c."
    pt["text"] += " c. we have reasonable grounds"
    problems = _check(parsed, data)
    assert any("point p5.32.b" in x and "marker-shaped token 'c.'" in x for x in problems), problems


def test_a_marker_shaped_token_injected_into_trailing_text_is_caught(parsed):
    data = copy.deepcopy(parsed[1])
    pt = _para(data, "5.32")["points"][1]
    pt["trailing_text"] = "closing words c. more"
    problems = _check(parsed, data)
    assert any("p5.32.b trailing_text" in x and "marker-shaped token 'c.'" in x for x in problems), problems
    data = copy.deepcopy(parsed[1])
    _para(data, "1.3")["trailing_text"] = "closing words 1.4 more"
    assert any("p1.3 trailing_text" in x and "'1.4'" in x for x in _check(parsed, data))


def test_an_excused_token_is_excused_only_in_its_declared_context(parsed):
    # "(a)" after "submit to us:" is declared; the same token elsewhere is not
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.3")
    p["text"] += " see conditions (a) and (d) of SCA-RTS Article 33"  # declared context: allowed
    assert _check(parsed, data) == [] or not any("marker-shaped" in x for x in _check(parsed, data))
    p["text"] += " and then (a) a new list"
    assert any("marker-shaped token '(a)'" in x for x in _check(parsed, data))


# --- an inert line may not be the next marker -----------------------------

def test_an_inert_line_that_is_the_next_paragraph_number_fails(parsed):
    body, data, doc = parsed
    idx = next(i for i, ln in enumerate(body.lines) if ln.startswith("1.4 The Handbook"))
    forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                        footnotes=body.footnotes, heading_levels=body.heading_levels,
                        no_marker_lines=body.no_marker_lines | {idx})
    problems = check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("declared inert" in x and "1.4 The Handbook" in x for x in problems), problems


def test_an_inert_line_that_is_the_next_point_marker_fails_unless_declared(parsed):
    body, data, doc = parsed
    idx = next(i for i, ln in enumerate(body.lines) if ln.startswith("b. we are not satisfied that the directors"))
    forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                        footnotes=body.footnotes, heading_levels=body.heading_levels,
                        no_marker_lines=body.no_marker_lines | {idx})
    problems = check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("declared inert" in x and "b. we are not satisfied" in x for x in problems), problems
    # and the declared chart cells (first-of-list "(a)") are the ones that pass
    assert len(doc.scheme.inert_marker_ok) == 5  # the own-funds charts' cells; p31's diagram labels are left out of the text


# --- spacing: the gate compares whitespace-free, so it needs its own check ---

def test_a_word_split_in_the_served_text_is_caught(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.4")
    assert "Principles for Businesses" in p["text"]
    p["text"] = p["text"].replace("Principles for Businesses", "Princip les for Businesses")
    problems = _check(parsed, data)
    assert any("paragraph p1.4" in x and "spacing of the served text" in x for x in problems), problems
    # the whitespace-free check alone would have passed it
    assert not any("not found in the body" in x for x in problems), problems


def test_two_words_glued_in_the_served_text_are_caught(parsed):
    data = copy.deepcopy(parsed[1])
    p = _para(data, "1.3")
    p["text"] = p["text"].replace("is set out in the PSRs", "is set outin the PSRs")
    assert "outin" in p["text"]
    assert any("spacing of the served text" in x for x in _check(parsed, data))


def test_a_split_inside_a_point_is_caught_too(parsed):
    data = copy.deepcopy(parsed[1])
    pt = _para(data, "5.32")["points"][2]
    pt["text"] = pt["text"].replace("reasonable", "reason able")
    problems = _check(parsed, data)
    assert any("point p5.32.c" in x and "spacing" in x for x in problems), problems


def test_a_word_the_pdf_cut_in_two_is_proposed_by_the_vocabulary_and_must_be_reviewed(parsed):
    # "of ten" (a real phrase) is proposed because "often" occurs elsewhere; it is declared a reviewed
    # non-split. Without that declaration the run fails, so a real kerning split cannot pass silently.
    from dataclasses import replace

    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests.conftest import FIXTURE

    body, data, doc = parsed
    assert body.unreviewed_repairs == [] and "of ten" in doc.layout.not_splits
    bare = replace(doc.layout, not_splits=frozenset())
    unreviewed = extract_body(FIXTURE, bare).unreviewed_repairs
    assert "of ten" in unreviewed and len(unreviewed) == 28
    problems = check_guidance_document(extract_body(FIXTURE, bare), data, doc.scheme, bare, doc.numbered_paragraphs)
    assert any("split-word candidates not reviewed" in x for x in problems), problems
