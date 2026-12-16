"""EBA/GL/2019/02 (outsourcing arrangements) against the real PDF.

The second guideline through the loop, and the first with: bare-number
section headings ("12 Pre-outsourcing analysis"), Titles above them, a
paragraph run of 119 with nested `a.` / `i.` lists, footnote markers printed
in six different shapes, a PDF that kerns dozens of words apart, and a
definitions table. Every expectation below was read off the PDF (and checked
against poppler's reading of it, scripts/diff_guidance_vs_poppler.py), not
off the parser's output.
"""

import copy
import hashlib
import json
from pathlib import Path

import pytest

from common.invariants import check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, split
from common.narrative_pdf import NarrativeBody, PdfLayout, _strip_footnote_markers, repair_split_words
from sources.eba.documents import DOCUMENTS, resolve
from sources.eba.export import build
from sources.eba.ingest import write_output

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2019-02.pdf"
DOC = DOCUMENTS["eba-gl-2019-02"]


@pytest.fixture(scope="module")
def built():
    data, body = build(FIXTURE, DOC)
    return data, body


@pytest.fixture(scope="module")
def paragraphs(built):
    data, _ = built
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def _point(node, *keys):
    for key in keys:
        node = next(p for p in (node.get("points") or node.get("sub_points")) if p["key"] == key)
    return node


def test_registry_entry_and_provenance(built):
    assert resolve("EBA/GL/2019/02") is DOC
    data, _ = built
    d = data["document"]
    assert (d["reference"], d["issuer"], d["legal_weight"]) == ("EBA/GL/2019/02", "EBA", "comply_or_explain")
    # the PDF prints the deadline as "25/04/20219" (sic); the EBA's own is 25 April 2019
    assert d["lifecycle"]["compliance_deadline"] == "2019-04-25"
    assert d["lifecycle"]["applies_from"] == "2019-09-30" and d["lifecycle"]["published"] == "2019-02-25"
    assert d["sha256"] == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def test_headings_are_the_printed_contents_page(built):
    data, _ = built
    assert data["extraction"]["headings"] == [
        "1. Compliance and reporting obligations", "Status of these guidelines", "Reporting requirements",
        "2. Subject matter, scope and definitions", "Subject matter", "Addressees", "Scope of application",
        "Definitions", "3. Implementation", "Date of application", "Transitional provisions", "Repeal",
        "4. Guidelines on outsourcing",
        "Title I – Proportionality: group application and institutional protection schemes",
        "1 Proportionality",
        "2 Outsourcing by groups and institutions that are members of an institutional protection scheme",
        "Title II – Assessment of outsourcing arrangements", "3 Outsourcing", "4 Critical or important functions",
        "Title III – Governance framework", "5 Sound governance arrangements and third-party risk",
        "6 Sound governance arrangements and outsourcing", "7 Outsourcing policy", "8 Conflicts of interests",
        "9 Business continuity plans", "10 Internal audit function", "11 Documentation requirements",
        "Title IV – Outsourcing process", "12 Pre-outsourcing analysis",
        "12.1 Supervisory conditions for outsourcing", "12.2 Risk assessment of outsourcing arrangements",
        "12.3 Due diligence", "13 Contractual phase", "13.1 Sub-outsourcing of critical or important functions",
        "13.2 Security of data and systems", "13.3 Access, information and audit rights", "13.4 Termination rights",
        "14 Oversight of outsourced functions", "15 Exit strategies",
        "Title V – Guidelines on outsourcing addressed to competent authorities",
    ]


def test_sections_nest_their_paragraphs_and_title_v_is_an_article_of_its_own(built):
    data, _ = built
    arts = {a["id"]: a for a in data["articles"]}
    assert [p["number"] for p in arts["s12"]["paragraphs"]] == ["61"]  # text before 12.1
    assert [p["number"] for p in arts["s12.1"]["paragraphs"]] == ["62", "63"]
    assert [p["number"] for p in arts["s13.3"]["paragraphs"]][0] == "85"
    v = arts["sV"]
    # Title V has paragraphs directly under it, no numbered sections: it is the lowest heading
    assert (v["type"], v["label"], v["number"]) == ("title", "Title V", "V")
    assert v["title"] == "Guidelines on outsourcing addressed to competent authorities"
    assert [p["number"] for p in v["paragraphs"]] == [str(n) for n in range(109, 120)]


def test_a_roman_list_nests_inside_a_lettered_point_and_the_letter_i_is_still_a_letter(paragraphs):
    p31 = paragraphs["31"]
    assert [x["key"] for x in p31["points"]] == list("abcdefghij")
    assert [x["key"] for x in _point(p31, "b")["sub_points"]] == ["i", "ii", "iii", "iv", "v"]
    assert _point(p31, "i")["sub_points"] == []  # "i." as the ninth LETTER, not a roman numeral
    assert _point(p31, "i")["label"] == "paragraph 31(i)"
    assert _point(p31, "b", "iv")["label"] == "paragraph 31(b)(iv)"
    assert [x["key"] for x in _point(paragraphs["42"], "c")["sub_points"]] == [
        "i", "ii", "iii", "iv", "v", "vi", "vii"]


def test_a_suspended_hyphen_keeps_its_space_and_a_wrapped_hyphen_does_not(paragraphs):
    assert _point(paragraphs["31"], "b", "i")["text"].startswith("short- and long-term financial resilience")
    all_text = json.dumps(paragraphs)
    for wrapped in ("sub-contractors", "sub-outsources", "risk-based", "ad-hoc", "re-performance/verification"):
        assert wrapped in all_text
    assert "sub -" not in all_text and "risk -" not in all_text


def test_footnote_markers_in_every_printed_shape_are_gone_and_nothing_else_was(built, paragraphs):
    data, body = built
    assert sorted(body.footnotes) == list(range(19, 59)) and body.exclusions["footnote_markers"] == 40
    # glued to a word, floating, glued to a number, opening a line, after a full stop
    assert paragraphs["6"]["text"].startswith(
        "The guidelines specify how the arrangements referred to in the previous paragraph should be "
        "reviewed and monitored by competent authorities, in the context of Article 97 of Directive "
        "2013/36/EU, supervisory review and evaluation process (SREP), Article 9(3) of Directive (EU) "
        "2015/2366, Article 5 (5) of Directive 2009/110/EC by fulfilling")
    assert "Regulation (EU) No 575/2013, including the European Central Bank" in paragraphs["7"]["text"]
    assert "Regulation (EU) No 1093/2010. In accordance" in paragraphs["1"]["text"]
    assert "internal governance have the same meaning" in paragraphs["12"]["text"]
    # the number 30 is a footnote on this page AND the day of a date: only the marker goes
    assert "30 September 2019" in paragraphs["17"]["text"] and "30 September 2019" in paragraphs["13"]["text"]
    assert paragraphs["17"]["text"].count("30") == 1 and "providers are repealed" in paragraphs["17"]["text"]
    # a typo in the PDF itself ("25/04/20219") is not mistaken for footnote 19 + "2021"
    assert "by 25/04/20219. In the absence" in paragraphs["3"]["text"]


def test_footnote_marker_shapes_each_resolve_once_and_an_ambiguous_page_is_refused():
    cases = [
        (["Directive 2013/36/EU20, supervisory review"], 20, "Directive 2013/36/EU, supervisory review"),
        (["Directive (EU) 2015/236621, Article 5"], 21, "Directive (EU) 2015/2366, Article 5"),
        (["of Directive 2009/110/EC 22 by fulfilling"], 22, "of Directive 2009/110/EC by fulfilling"),
        (["of Regulation (EU) No 575/2013", "23, including the European"], 23, None),
        (["No 1093/2010.19 In accordance"], 19, "No 1093/2010. In accordance"),
        (["Delegated Regulation (EU) 2016/778. 37 Functions that"], 37, "Delegated Regulation (EU) 2016/778. Functions that"),
        (["internal governance", "27 have the same meaning"], 27, None),
    ]
    for lines, n, want in cases:
        out, removed = _strip_footnote_markers(lines, n)
        assert removed == 1, (lines, n)
        if want:
            assert " ".join(out[0].split()) == want
        else:
            assert out[0] == lines[0] and out[1].strip().startswith(("," , "have")), out
    # the date and the marker are both "30": the stricter shape (glued to a word) decides, once
    out, removed = _strip_footnote_markers(
        ["apply from 30 September 2019 to all", "cloud service providers30", "are repealed"], 30)
    assert removed == 1 and out[0] == "apply from 30 September 2019 to all" and out[1] == "cloud service providers"
    # two equally plausible hits: refused, lines untouched
    out, removed = _strip_footnote_markers(["see 2.30 and also 3.30 here"], 30)
    assert removed == 2 and out == ["see 2.30 and also 3.30 here"]


def test_kerned_words_are_rejoined_only_where_reviewed(paragraphs):
    assert "in line with these guidelines" in paragraphs["16"]["text"]
    # "the se rvice" is "the service", not "these rvice"
    assert "from the service provider and transfer" in json.dumps(paragraphs["107"])
    assert "stand-alone" in json.dumps(paragraphs["47"])


def test_repair_marks_the_real_join_when_two_words_meet():
    lines = ["from the se rvice provider", "in line with the se guidelines"]
    out, repairs, unreviewed = repair_split_words(
        lines, frozenset(), approved=frozenset({"the se", "the se+rvice"}))
    assert out == ["from the service provider", "in line with these guidelines"]
    assert unreviewed == [] and ("the se rvice", "the service") in repairs


def test_the_definitions_table_is_read_row_by_row(paragraphs):
    t = paragraphs["12"]["text"]
    assert t.index("Outsourcing means an arrangement") < t.index("Function means any processes") \
        < t.index("Critical or important function means any function") < t.index("Sub-outsourcing means a situation")
    assert t.endswith("directors and persons responsible for the management of the payment institution.")


def test_a_bare_number_is_a_heading_only_when_it_is_the_next_one():
    """The splitter's guard (hand-built text: no PDF line has the date shape,
    which is exactly why a regex alone would have been wrong later)."""
    scheme = NumberingScheme(
        noun="paragraph",
        headings=(
            HeadingRule(1, r"(?P<number>(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
        ),
    )
    body = NarrativeBody(
        lines=["1 First", "1. Text of one", "24 November 2010 establishing a Authority", "2 Second", "2. Text of two"],
        exclusions={}, word_repairs=[],
    )
    narrative = split(body, scheme)
    assert narrative.headings == ["1 First", "2 Second"]
    assert narrative.articles[0].paragraphs[0].text == "Text of one 24 November 2010 establishing a Authority"


def test_ingest_writes_the_same_bytes_twice_and_removes_nothing_it_should_not(tmp_path):
    first = write_output(DOC, FIXTURE, tmp_path)
    assert first["status"] == "ok", first
    a = (tmp_path / "eba-gl-2019-02.json").read_bytes()
    write_output(DOC, FIXTURE, tmp_path)
    assert (tmp_path / "eba-gl-2019-02.json").read_bytes() == a


# --- negative controls: the gate must fail on each of these (real document, mutated copy) ---

def _gate(built, mutate):
    data, body = built
    data = copy.deepcopy(data)
    mutate(data)
    return check_guidance_document(body, data, DOC.scheme, DOC.layout)


def test_a_missed_paragraph_boundary_is_caught_but_a_cross_reference_is_not(built):
    def merge(d):
        a = next(x for x in d["articles"] if x["id"] == "s-subject-matter")
        a["paragraphs"][0]["text"] += " 6. " + a["paragraphs"][1]["text"]
        del a["paragraphs"][1]

    assert any("marker-shaped token '6.'" in p or "served markers differ" in p for p in _gate(built, merge))

    def cross_reference(d):  # prose that ENDS with a marker-shaped number is legitimate text
        p = next(p for a in d["articles"] for p in a["paragraphs"] if p["number"] == "58")
        assert "paragraph 54." in p["text"]

    assert _gate(built, cross_reference) == []


def test_a_forged_title_heading_is_caught(built):
    def forge(d):
        next(a for a in d["articles"] if a["id"] == "sV")["title"] = "Guidelines on outsourcing addressed to institutions"

    assert any("is not the printed heading" in p for p in _gate(built, forge))


def test_a_dropped_sentence_and_an_invented_word_are_caught(built):
    def drop(d):
        p = next(p for a in d["articles"] for p in a["paragraphs"] if p["number"] == "100")
        p["text"] = p["text"].split(". ")[0] + "."

    def invent(d):
        p = next(p for a in d["articles"] for p in a["paragraphs"] if p["number"] == "105")
        p["text"] = p["text"].replace("should", "must", 1)

    assert _gate(built, drop) and _gate(built, invent)


def test_an_unrecognised_footnote_would_fail_the_run_not_leak_into_the_text():
    from common.narrative_pdf import extract_body

    short = PdfLayout(first_page=17, last_page=55, header_patterns=DOC.layout.header_patterns,
                      footnote_first=19, footnote_count=39, word_repairs=DOC.layout.word_repairs,
                      not_splits=DOC.layout.not_splits)
    with pytest.raises(ValueError, match="40 footnotes found"):
        extract_body(FIXTURE, short)


# --- a numbering jump and a punctuation-only heading edit, on BOTH real PDFs ---

from dataclasses import asdict, replace  # noqa: E402

_BOTH = [
    ("eba-gl-2022-15", Path(__file__).parent / "fixtures" / "EBA-GL-2022-15.pdf", 54),
    ("eba-gl-2019-02", FIXTURE, 119),
]


@pytest.mark.parametrize("name,pdf,last", _BOTH)
def test_a_numbering_jump_in_the_final_marker_fails_loudly(name, pdf, last):
    """Source marker "54." misread as "55.": the splitter cannot accept it (not
    next), folds the paragraph into the one before, and the id trace repeats
    that. The line-start check and the pinned count both refuse it."""
    doc = DOCUMENTS[name]
    data, body = build(pdf, doc)
    lines = list(body.lines)
    ix = next(i for i, x in enumerate(lines) if x.startswith(f"{last}. "))
    lines[ix] = f"{last + 1}" + lines[ix][len(str(last)):]
    changed = replace(body, lines=lines)
    narrative = split(changed, doc.scheme)
    mutated = copy.deepcopy(data)
    mutated["articles"] = [asdict(a) for a in narrative.articles]
    mutated["extraction"]["headings"] = narrative.headings
    problems = check_guidance_document(changed, mutated, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("opens like a marker but was not accepted" in p for p in problems), problems
    assert any("registry pins" in p for p in problems), problems
    # unpinned, the line-start check alone still refuses it
    assert check_guidance_document(changed, mutated, doc.scheme, doc.layout)
    # and the untouched document is clean with the pin
    assert check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs) == []


@pytest.mark.parametrize("name,pdf,old,new", [
    ("eba-gl-2022-15", _BOTH[0][1], "pre-implementation", "preimplementation"),
    ("eba-gl-2019-02", FIXTURE, "third-party risk", "thirdparty risk"),
])
def test_a_punctuation_only_edit_to_a_served_heading_is_caught(name, pdf, old, new):
    doc = DOCUMENTS[name]
    data, body = build(pdf, doc)
    hit = next(a for a in data["articles"] if old in a["title"])
    mutated = copy.deepcopy(data)
    next(a for a in mutated["articles"] if a["id"] == hit["id"])["title"] = hit["title"].replace(old, new)
    problems = check_guidance_document(body, mutated, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("is not the printed heading" in p for p in problems), problems


def test_prose_that_wraps_to_a_line_start_can_be_declared_not_ignored():
    scheme = NumberingScheme(noun="paragraph", headings=(HeadingRule(1, r"(?P<number>\d)\s+(?P<title>[A-Z].*)"),))
    body = NarrativeBody(lines=["1 First", "1. Text and", "2019. In the absence"], exclusions={}, word_repairs=[])
    assert split(body, scheme).unaccepted_markers == [(2, "2019. In the absence")]
    declared = replace(scheme, prose_line_starts=("2019. In the absence",))
    assert declared.prose_line_starts


# --- the boundary scan covers trailing_text too ---

@pytest.mark.parametrize("name,pdf,number,next_marker", [
    ("eba-gl-2022-15", _BOTH[0][1], "30", "31."),
    ("eba-gl-2019-02", FIXTURE, "54", "55."),
])
def test_a_paragraph_marker_glued_into_trailing_text_fails_the_gate(name, pdf, number, next_marker):
    doc = DOCUMENTS[name]
    data, body = build(pdf, doc)
    mutated = copy.deepcopy(data)
    p = next(p for a in mutated["articles"] for p in a["paragraphs"] if p["number"] == number)
    p["trailing_text"] = f"closing words {next_marker} The following paragraph, merged"
    problems = check_guidance_document(body, mutated, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("trailing_text: contains the marker-shaped token" in x for x in problems), problems


def test_a_point_marker_glued_into_a_points_trailing_text_fails_the_gate(built):
    data, body = built
    mutated = copy.deepcopy(data)
    p31 = next(p for a in mutated["articles"] for p in a["paragraphs"] if p["number"] == "31")
    p31["points"][1]["trailing_text"] = "closing words c. a lost point"  # point b's next sibling
    problems = check_guidance_document(body, mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any("trailing_text: contains the marker-shaped token 'c.'" in x for x in problems), problems


def test_a_space_before_a_closing_quote_is_closed_up():
    """Real text: the PDF prints "‘electronic money institutions ’" (EBA/GL/2019/02 paragraph 8)."""
    data, _ = build(FIXTURE, DOC)
    p8 = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == "8")
    assert "includes ‘electronic money institutions’ and any reference to ‘payment services’ includes" in p8["text"]
    assert " ’" not in p8["text"]
