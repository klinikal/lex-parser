"""FG24/6 (Guidance for firms that enables a risk-based approach to payments, 22 November 2024): chapters 1-3."""

import collections
import difflib
import re
import subprocess
import unicodedata
from dataclasses import replace

import pypdf
import pytest

from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import FG24_FIXTURE



def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def _units(data):
    return [(a, p) for a in data["articles"] for p in a["paragraphs"]]


def test_the_cover_shares_page_one_with_chapter_one_and_is_declared_not_served(fg24):
    body, data, doc = fg24
    lay = doc.layout
    assert lay.decoration_pages == (1,) and lay.decoration_count == 5
    assert body.exclusions["decoration_lines"] == 5
    served = " ".join(p["text"] for _, p in _units(data))
    assert "Finalised Guidance" not in served and "22 November 2024" not in served
    # the declared count is gated both ways, and the gate reads the declared lines, not "anything on page 1"
    problems = check_guidance_document(body, data, doc.scheme, replace(lay, decoration_count=4), doc.numbered_paragraphs)
    assert any("decoration_lines: removed 5, the layout declares 4" in x for x in problems), problems
    # a cover line the declared patterns do not match is not removed: it is body text before any heading, and the
    # run refuses it rather than serving it
    from common.narrative import UnmappedText
    from sources.fca_guidance.export import build

    short = replace(lay, decoration_patterns=lay.decoration_patterns[:-1], decoration_count=4)
    with pytest.raises(UnmappedText, match="text before any heading: '22 November 2024'"):
        build(FG24_FIXTURE, replace(doc, layout=short))


def test_the_footer_is_declared_and_each_page_says_its_own_number(fg24):
    body, _, doc = fg24
    assert doc.layout.has_running_head is False and body.exclusions["header_lines"] == 0
    assert body.exclusions["page_number_lines"] == 17
    for page in range(1, 18):
        foot = [t for t in body.furniture[page] if not any(re.fullmatch(d, t) for d in doc.layout.decoration_patterns)]
        assert foot == ["Financial Conduct Authority", f"Page {page} of 17"], (page, foot)


def test_a_line_the_layout_does_not_declare_fails_the_gate(fg24):
    body, data, doc = fg24
    for page, extra in ((5, "A footer nobody declared"), (1, "A cover line nobody declared")):
        forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                            footnotes=body.footnotes, heading_levels=body.heading_levels,
                            no_marker_lines=body.no_marker_lines,
                            furniture={**body.furniture, page: body.furniture[page] + [extra]})
        problems = check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
        assert any(f"page {page}: furniture" in x and extra[:20] in x for x in problems), (page, problems)
    # the decoration patterns excuse a line on a decoration page only: the same cover line on page 2 fails
    forged = type(body)(lines=body.lines, exclusions=body.exclusions, word_repairs=body.word_repairs,
                        footnotes=body.footnotes, heading_levels=body.heading_levels,
                        no_marker_lines=body.no_marker_lines,
                        furniture={**body.furniture, 2: body.furniture[2] + ["Finalised Guidance"]})
    assert any("page 2: furniture ['Finalised Guidance']" in x
               for x in check_guidance_document(forged, data, doc.scheme, doc.layout, doc.numbered_paragraphs))


def test_chapters_sub_headings_and_the_titles_that_head_no_paragraph(fg24):
    _, data, doc = fg24
    assert doc.scheme.title_unit_levels == (1, 2, 3)
    arts = data["articles"]
    chapters = {a["number"]: a["title"] for a in arts if a["type"] == "chapter"}
    assert chapters == {"1": "Summary", "2": "Feedback statement", "3": "Finalised guidance"}
    titles = [a["title"] for a in arts]
    # "OUTBOUND PAYMENTS" and "INBOUND PAYMENTS" head no paragraph of their own and are the only words that say
    # which way the regulations under them run: served as units, with no paragraph, and so are the other level-2 titles
    by_title = {a["title"]: a for a in arts}
    assert by_title["OUTBOUND PAYMENTS"]["paragraphs"] == [] and by_title["INBOUND PAYMENTS"]["paragraphs"] == []
    assert titles.index("OUTBOUND PAYMENTS") < titles.index("Applicability (Regulation 85)") < titles.index("INBOUND PAYMENTS")
    assert [t for t in titles if t.isupper() and not re.fullmatch(r"Q\d+:", t)] == ["OUTBOUND PAYMENTS", "INBOUND PAYMENTS"]
    for t in ("Deciding when to delay a payment", "Using the payment delay window", "Delaying inbound payments",
              "Obligations when delaying a payment (communications and financial)", "Approach to monitoring"):
        assert t in titles
    # the five regulation headings, each carrying its own paragraphs
    regs = [t for t in titles if re.search(r"\(Regulation \d+A?\)$", t)]
    assert len(regs) == 5 and "Refusal of payment orders (Regulation 82)" in regs
    # Feedback / Response pairs: eleven rounds of feedback, each answered (the 11th round has both)
    assert titles.count("Feedback") == 11 and titles.count("Response") == 11


def test_the_placement_notes_are_text_under_the_regulation_they_belong_to(fg24):
    _, data, _ = fg24
    notes = [(a["title"], p) for a, p in _units(data) if p["text"].startswith("[The following provisions will be added")]
    assert [t for t, _ in notes] == [
        "Applicability (Regulation 85)",
        "Payment transactions to a payment account – time limits for payment transactions (Regulation 86)",
        "Liability of payment service provider for charges and interest (Regulation 94A)",
        "Value date and availability of funds (Regulation 89)",
        "Refusal of payment orders (Regulation 82)",
    ]
    assert [re.search(r"paragraph (8\.\d+)", p["text"]).group(1) for _, p in notes] == ["8.273", "8.281", "8.332", "8.298", "8.249"]
    # unnumbered, first under their heading, and not folded into the paragraph that follows
    assert all(p["number"] == "" and p["ordinal"] == 1 for _, p in notes)
    assert "will be added" not in _paras(data)["3.1"]["text"] and "will be added" not in _paras(data)["3.3"]["text"]


QUESTIONS = {
    "Q1": "Are there other factors that might increase the risk of a payment order having been made following dishonesty "
          "or fraud, which you consider we should refer to in our guidance? Are there further examples we can include in "
          "the guidance to clarify how and when payment delays may be used?",
    "Q2": "Are there further aspects of the ‘reasonable grounds to suspect’ threshold that the guidance should cover? Is "
          "there anything else it would be necessary to include to ensure that industry adopts an approach that "
          "minimises the impact on legitimate payment transactions?",
    "Q3": "Question 3: Are there further issues about how a PSP uses the 4 business days timeframe that need clarification "
          "in the guidance?",
    "Q4": "Aside from PSPs having to inform customers of any delays, the reasons behind their decision and the information "
          "or actions required to help decide whether to execute the payment order, is there anything else PSPs should "
          "provide?",
    "Q5": "Should PSPs be obliged to notify and update payment initiation service providers (PISPs) about any payment "
          "delay and would there be any challenges with doing this?",
    "Q6": "Are there any further aspects of a PSP’s obligations to notify relevant parties that we should clarify in the "
          "guidance?",
    "Q7": "Are there any further issues about notifying or communicating issues about payment delays among relevant "
          "parties that we should capture in the guidance?",
    "Q8": "Are there any issues relating to the scope of liabilities incurred by a PSP or the process of reimbursing the "
          "payer that the Approach Document should capture?",
    "Q9": "Is guidance needed on the cumulative effect of delays to outbound and inbound payments? Specifically, how the "
          "force majeure guidance might interact with the amendments to the PSRs 2017 execution time provisions?",
    "Q10": "Does the guidance provide sufficient clarity on how and when the force majeure provisions can be used?",
}
# the response paragraph each box follows: it must now END with its own last sentence, not the next round's question
ENDINGS = {
    "2.12": "or to a third party.",
    "2.19": "the obligations of a PSP if it decides to do so.",
    "2.28": "ys as part of our policy approach to open banking.",
    "2.32": "is not then required to communicate its concerns with the payer.",
    "2.34": "to determine whether the payment can be executed.",
    "2.38": "provisions under Regulation 96(2) of the PSRs 2017.",
}


def test_every_question_box_is_its_own_unit_not_glued_onto_the_paragraph_before(fg24):
    """Q2, Q4, Q6, Q7, Q8 and Q10 follow a response paragraph with no heading of their own: their text was served on
    the end of 2.12, 2.19, 2.28, 2.32, 2.34 and 2.38 (found by comparing unit landing with poppler; no count, word set or
    gate check sees it). A heading rule reads each box: its number is "Q2", its text the unit's title."""
    _, data, doc = fg24
    boxes = [a for a in data["articles"] if a["type"] == "question"]
    assert {a["number"]: a["title"] for a in boxes} == QUESTIONS
    assert [a["number"] for a in boxes] == [f"Q{i}" for i in range(1, 11)]  # in print order
    assert all(a["paragraphs"] == [] and a["label"] == f"Question {a['number']}" for a in boxes)
    paras = _paras(data)
    for number, ending in ENDINGS.items():
        assert paras[number]["text"].endswith(ending), number
        assert not re.search(r"\bQ\d+:", paras[number]["text"]), number
    # in print order: the box follows the response paragraph, and the next Feedback follows the box
    order = [(a["type"], a["number"]) for a in data["articles"]]
    i = order.index(("question", "Q2"))
    assert data["articles"][i + 1]["title"] == "Feedback" and data["articles"][i - 1]["title"] == "Response"


def test_the_question_rule_is_a_rule_not_a_list_and_its_count_is_declared_recorded_and_asserted(fg24):
    from dataclasses import replace

    body, data, doc = fg24
    rule = next(r for r in doc.scheme.headings if r.noun == "Question")
    assert rule.sequential and rule.expected == 10 and not doc.scheme.literal_headings
    # recorded in the output, so a reader can see what was declared and what was read
    assert data["extraction"]["declared_headings"] == [{"rule": "Question", "expected": 10, "read": 10}]
    # no other FCA output carries the record (the field exists only where a rule declares a count)
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build
    from sources.fca_guidance.tests.conftest import FIXTURE

    other, _ = build(FIXTURE, DOCUMENTS["fca-payments-approach"])
    assert "declared_headings" not in other["extraction"]
    # and asserted: a label that stops matching, or a declaration that is wrong, fails the run
    n = doc.numbered_paragraphs
    assert check_guidance_document(body, data, doc.scheme, doc.layout, n) == []
    for expected in (9, 11):
        scheme = replace(doc.scheme, headings=tuple(replace(r, expected=expected) if r.noun == "Question" else r
                                                    for r in doc.scheme.headings))
        problems = check_guidance_document(body, data, scheme, doc.layout, n)
        assert any(f"declares {expected} headings but read 10" in x for x in problems), (expected, problems)
    # a pattern that misses one box (Q4 printed "Q 4:") breaks the sequence from there: nine become text and fail
    narrow = tuple(replace(r, pattern=r"(?P<number>Q(?P<n>[1-35-9]|10)):\s*(?P<title>.*)") if r.noun == "Question" else r
                   for r in doc.scheme.headings)
    from common.narrative import split

    got = split(body, replace(doc.scheme, headings=narrow))
    assert got.rule_hits[1] < 10
    forged = dict(data, extraction={**data["extraction"], "declared_headings": [{"rule": "Question", "expected": 10, "read": 7}]})
    assert any("declared_headings" in x for x in check_guidance_document(body, forged, doc.scheme, doc.layout, n))


def test_bullets_stay_in_the_paragraph_they_belong_to(fg24):
    _, data, _ = fg24
    p = _paras(data)
    assert p["3.1"]["text"].endswith("• not initiated by or through a payee.")
    assert p["3.1"]["text"].count("•") == 3 and p["3.6"]["text"].count("•") == 4 and p["3.8"]["text"].count("•") == 3
    assert p["3.30"]["text"].startswith("…or, if a payment has been delayed under Regulation 86(2B)")
    assert all(not x["points"] for x in p.values())  # this document prints bullets, never (a)/(i) keys


def test_citation_labels(fg24):
    _, data, _ = fg24
    assert _paras(data)["3.12"]["label"] == "paragraph 3.12" and _paras(data)["1.7"]["label"] == "paragraph 1.7"
    assert _paras(data)["2.14"]["text"].startswith("We had included references to JMLSG guidance")


def test_a_wrapped_cross_reference_is_not_a_paragraph(fg24):
    _, data, doc = fg24
    assert doc.scheme.prose_line_starts == ("6.45 to 6.50). A PSP can request",)
    assert "(see paragraphs 6.45 to 6.50). A PSP can request a Defence Against Money Laundering" in _paras(data)["3.21"]["text"]
    # an undeclared one fails the gate rather than splitting 3.21
    body, data2, doc2 = fg24
    scheme = replace(doc2.scheme, prose_line_starts=())
    from common.narrative import UnmappedText

    try:
        from sources.fca_guidance.export import build

        _, b = build(FG24_FIXTURE, replace(doc2, scheme=scheme))
        problems = check_guidance_document(b, data2, scheme, doc2.layout, doc2.numbered_paragraphs)
    except UnmappedText as e:
        problems = [str(e)]
    assert any("opens like a marker" in x or "6.45" in x for x in problems), problems


def test_headings_match_the_pdfs_own_tag_tree(fg24):
    body, _, _ = fg24
    reader = pypdf.PdfReader(str(FG24_FIXTURE))
    pg = {p.indirect_reference.idnum: i + 1 for i, p in enumerate(reader.pages)}
    tags = collections.Counter()

    def walk(node, page=None):
        node = node.get_object()
        if isinstance(node, pypdf.generic.ArrayObject):
            for kid in node:
                walk(kid, page)
            return
        if not isinstance(node, pypdf.generic.DictionaryObject):
            return
        if "/Pg" in node:
            page = pg.get(getattr(node.raw_get("/Pg"), "idnum", None), page)
        name = str(node.get("/S", ""))
        if name in ("/H1", "/H2", "/H3", "/H4"):
            tags[name] += 1
        if node.get("/K") is not None:
            walk(node["/K"], page)

    walk(reader.trailer["/Root"]["/StructTreeRoot"]["/K"])
    lines = {i: body.lines[i] for i in body.heading_levels}
    levels = collections.Counter(body.heading_levels.values())
    # chapters and level-2 titles are tagged exactly (3 and 7)
    assert (levels[1], levels[2]) == (3, 7) == (tags["/H1"], tags["/H2"])
    # level 3 is "Feedback" (11), the five regulation headings (the PDF's tree tags 15 of the 16 headings
    # "Feedback" + regulation: the tree leaves "Payment transactions to a payment account ..." on p12 as a plain
    # paragraph, which the page shows as a heading) and the white "Response" label, which is not tagged as a heading
    response = [t for t in lines.values() if t == "Response"]
    feedback = [t for t in lines.values() if t == "Feedback"]
    regs = [t for i, t in lines.items() if body.heading_levels[i] == 3 and t not in ("Feedback", "Response")]
    assert (len(response), len(feedback), len(regs)) == (11, 11, 5)
    assert len(feedback) + len(regs) == tags["/H3"] + 1 == 16
    assert tags["/H4"] == 4  # the five placement notes, one of them under the untagged heading above; not headings here


def test_every_page_has_pypdfs_letters_and_every_printed_number_is_served(fg24):
    body, data, doc = fg24
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(FG24_FIXTURE))
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    layout = subprocess.run(["pdftotext", "-layout", "-f", "1", "-l", "17", str(FG24_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    # a line that opens like a number but is a declared wrapped cross-reference ("6.45 to 6.50)") is not one
    printed = {m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s+\S", ln))
               and not ln.strip().startswith(doc.scheme.prose_line_starts)}
    assert printed == set(_paras(data))


def test_the_served_text_read_in_full_against_poppler_token_by_token(fg24):
    """Every token of the body, in order, against pdftotext -layout, which did not write the units. The only
    differences are the two declared ones: the author's stray space before a full stop ("fraud . Our") and a
    compound wrapped at its hyphen ("real-" / "time")."""
    _, data, _ = fg24
    layout = subprocess.run(["pdftotext", "-layout", "-f", "1", "-l", "17", str(FG24_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    cover = (r"Finalised Guidance", r"Guidance for firms that enables a risk-", r"based approach to payments",
             r"FG24/6", r"22 November 2024", r"Financial Conduct Authority\s+Page \d+ of 17")
    keep = [ln.strip() for ln in layout.replace("\f", "\n").split("\n")
            if ln.strip() and not any(re.fullmatch(c, ln.strip()) for c in cover)]
    theirs = [t for t in " ".join(keep).split() if t != "•"]
    served = []
    for a in data["articles"]:
        # a chapter prints "1 Summary" and a question box "Q2: <question>": the number is part of the unit
        served += [f"{a['number']} {a['title']}" if a["type"] == "chapter" else
                   f"{a['number']}: {a['title']}" if a["type"] == "question" else a["title"]]
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served += [a["trailing_text"]]
    mine = [t for t in " ".join(served).split() if t != "•"]
    diffs = [(theirs[a:b], mine[c:d]) for op, a, b, c, d in
             difflib.SequenceMatcher(None, theirs, mine, autojunk=False).get_opcodes() if op != "equal"]
    assert diffs == [(["fraud", "."], ["fraud."]), (["real-", "time"], ["real-time"])], diffs
    assert len(theirs) == 6772


def test_bold_is_read_from_markup_only_where_declared_and_regular_headings_only_at_declared_sizes(fg24):
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import FcaLayout, extract_body

    body, data, doc = fg24
    lay = doc.layout
    assert lay.bold_markup is True and lay.regular_heading_sizes == frozenset({(21, False)})
    # opt-in, read from each layout's own declaration (no list of slugs to keep in step): a document that does not
    # declare bold_markup reads no heading from markup and sets no regular heading size; one that does (the Word-export
    # dress) declares at least this document's regular size too
    for slug, other in DOCUMENTS.items():
        if other.doc_type in ("dear_ceo_letter", "portfolio_letter", "priorities_report"):
            continue  # a letter or report has its own dress (its own heading sizes and faces), declared in its scheme
        if other.layout.bold_markup:
            assert lay.regular_heading_sizes <= other.layout.regular_heading_sizes, slug
        else:
            assert other.layout.regular_heading_sizes == frozenset(), slug
    assert FcaLayout.__dataclass_fields__["bold_markup"].default is False
    assert FcaLayout.__dataclass_fields__["regular_heading_sizes"].default == frozenset()
    # without the markup read, this PDF's bold headings are not seen: far fewer headings
    no_markup = extract_body(FG24_FIXTURE, replace(lay, bold_markup=False))
    assert len(no_markup.heading_levels) < len(body.heading_levels) // 2
    # without the declared regular size, the 21px section titles are not headings
    no_regular = extract_body(FG24_FIXTURE, replace(lay, regular_heading_sizes=frozenset()))
    assert len(body.heading_levels) - len(no_regular.heading_levels) == 7
    assert check_guidance_document(no_regular, data, doc.scheme, lay, doc.numbered_paragraphs) != []


