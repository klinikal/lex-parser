"""EBA/GL/2021/02 (ML/TF risk factors), the EBA's own consolidation of 2023, against the real PDF.

The core AML guideline and the heaviest template yet: paragraphs numbered per guideline ("1.1.",
"9.12."), a chapter that restarts numbering, ~60 repeated unnumbered sub-headings, an Annex with no
number, and the EBA's own `A1 ... O` marks around text amended by EBA/GL/2023/03. It does NOT
contain EBA/GL/2024/01, which applies from 2024-12-30: that is its own document, and every
provision here says so (`pending_amendments`).
"""

import json
from pathlib import Path

import pytest

from common.invariants import check_guidance_document
from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2021-02.pdf"
DOC = DOCUMENTS["eba-gl-2021-02"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


@pytest.fixture(scope="module")
def paras(built):
    out = {}
    for a in built[0]["articles"]:
        for p in a["paragraphs"]:
            out[p["id"]] = p
            for pt in p["points"]:
                out[pt["id"]] = pt
    return out


def test_lifecycle_names_both_amending_guidelines_and_what_the_text_contains(built):
    life = built[0]["document"]["lifecycle"]
    assert life["status"] == "in_force"
    assert life["amended_by"] == [
        {"reference": "EBA/GL/2023/03", "state": "incorporated", "applies_from": "2023-10-03", "note": DOC.amended_by[0][3]},
        {"reference": "EBA/GL/2024/01", "state": "applicable_not_incorporated", "applies_from": "2024-12-30"},
    ]
    assert DOCUMENTS["eba-gl-2024-01"].amends == ("EBA/GL/2021/02",)
    assert DOCUMENTS["eba-gl-2021-05"].supersedes == ("EBA/GL/2017/11",)
    assert DOCUMENTS["eba-gl-2017-11"].superseded_by == ("EBA/GL/2021/05",)


def test_paragraph_numbers_are_scoped_by_guideline_and_chapter_3_restarts(built, paras):
    data, _ = built
    assert "p1.1" in paras and "p9.12" in paras and "p20.9" in paras
    assert paras["p9.12"]["label"] == "paragraph 9.12"
    # chapter 3 prints "1." again after chapter 2 ended at 12
    assert paras["chapter-3.p1"]["label"] == "Chapter 3, paragraph 1"
    assert paras["p12"]["text"].startswith("For the purpose of these guidelines")
    # "10.Competent authorities" is printed with no space after its marker
    assert paras["p10"]["text"].startswith("Competent authorities should also consider")
    assert "p11" in paras and "p12" in paras


def test_repeated_unnumbered_headings_are_identified_through_their_guideline(built):
    ids = [a["id"] for a in built[0]["articles"]]
    assert len(ids) == len(set(ids))
    g9 = [i for i in ids if i.startswith("sguideline-9.")]
    assert "sguideline-9.measures" in g9 and "sguideline-9.enhanced-customer-due-diligence" in g9
    assert "sguideline-9.customer-risk-factors" in ids and "sguideline-10.customer-risk-factors" in ids  # same heading, different parent
    # numbered Guideline articles are qualified too, so Guideline 3 cannot collide with chapter 3
    assert "sguideline-3" in ids and "schapter-3.date-of-application" in ids and "stitle-II" in ids


def test_guideline_2_has_no_paragraph_numbers_in_the_pdf_and_stays_unnumbered(built):
    arts = {a["id"]: a for a in built[0]["articles"]}
    g2 = [a for i, a in arts.items() if i.startswith("sguideline-2.")]
    assert g2 and all(p["number"] == "" for a in g2 for p in a["paragraphs"])


def test_the_consolidations_amendment_marks_are_provenance_not_text(built, paras):
    data, body = built
    text = json.dumps(data, ensure_ascii=False)
    assert "A1" not in text and "O" not in text
    assert body.exclusions["amendment_markers"] == 5  # A1 x3, O x2
    nrp = paras["p12.f"]  # definition f), the not-for-profit organisation, added by EBA/GL/2023/03
    assert [(a["type"], a["ref"]) for a in nrp["amendments"]] == [("amendment", "EBA/GL/2023/03")]
    assert paras["p12.g"]["amendments"] == []  # "O": the original text resumes
    assert paras["annex.p1"]["label"] == "Annex, paragraph 1"
    assert all(p["amendments"] for i, p in paras.items() if i.startswith("annex.p"))


# --- mutations that must fail ---

import copy  # noqa: E402
from dataclasses import replace  # noqa: E402

from sources.eba.documents import amendments_of  # noqa: E402
from sources.eba.documents import DOCUMENTS as REGISTRY  # noqa: E402
from common.narrative_pdf import extract_body  # noqa: E402


def test_pending_amendments_are_derived_from_the_registry_and_the_two_sides_agree():
    # a hand list may only hold what the text already carries
    for doc in REGISTRY.values():
        assert all(entry[1] == "incorporated" for entry in doc.amended_by), doc.slug
    # every registered document that amends a registered one shows up on it, with its own date
    for doc in REGISTRY.values():
        for target_ref in doc.amends:
            target = next(t for t in REGISTRY.values() if t.reference == target_ref)
            assert (doc.reference, "applicable_not_incorporated", doc.applies_from) in amendments_of(target), (
                doc.slug, target.slug)
    # and every non-incorporated entry anywhere is backed by a registry document that amends it
    for doc in REGISTRY.values():
        for ref, state, applies_from, *_ in amendments_of(doc):
            if state != "incorporated":
                source = next(d for d in REGISTRY.values() if d.reference == ref)
                assert doc.reference in source.amends and source.applies_from == applies_from
    # supersession is reciprocal too (a repealed document that is not in the registry, such as the joint
    # JC/GL/2017/16 that EBA/GL/2024/11 repeals, has no record to carry the reverse link)
    registered = {d.reference for d in REGISTRY.values()}
    for doc in REGISTRY.values():
        for old in (o for o in doc.supersedes if o in registered):
            assert any(o.reference == old and doc.reference in o.superseded_by for o in REGISTRY.values())
        for new in doc.superseded_by:
            assert any(n.reference == new and doc.reference in n.supersedes for n in REGISTRY.values())


def test_a_header_leaking_onto_a_later_page_fails_the_exact_header_count(built):
    data, body = built
    assert DOC.layout.header_lines == 2 and body.exclusions["header_lines"] == 2
    # a head that also appears on page 4+: its pattern now matches a further line
    leaky = replace(DOC.layout, header_patterns=(r"FINAL", r"Reporting requirements"))
    other = extract_body(FIXTURE, leaky)
    assert other.exclusions["header_lines"] == 3
    problems = check_guidance_document(other, data, DOC.scheme, leaky, DOC.numbered_paragraphs)
    assert any("header_lines: removed 3, expected 2 (declared in the layout)" in p for p in problems), problems[:3]
    # and a layout with no header on every page must say how many it has
    undeclared = replace(DOC.layout, header_lines=None)
    assert any("does not declare header_lines" in p
               for p in check_guidance_document(body, data, DOC.scheme, undeclared, DOC.numbered_paragraphs))


def test_the_marker_count_is_asserted_and_an_unclosed_span_fails(built):
    data, body = built
    assert DOC.layout.amendment_marker_count == body.exclusions["amendment_markers"] == 5
    lie = replace(DOC.layout, amendment_marker_count=4)
    assert any("amendment_markers: removed 5, the layout declares 4" in p
               for p in check_guidance_document(body, data, DOC.scheme, lie, DOC.numbered_paragraphs))
    # the Annex's A1 runs to the end of the region: allowed only because the layout declares it
    closed_only = replace(DOC.layout, amendment_open_at_end=False)
    assert any("never closed" in p for p in check_guidance_document(body, data, DOC.scheme, closed_only,
                                                                    DOC.numbered_paragraphs))
    # an end with no start
    stray = replace(body, amendment_marks=[(0, "")] + body.amendment_marks)
    assert any("never started" in p for p in check_guidance_document(stray, data, DOC.scheme, DOC.layout,
                                                                     DOC.numbered_paragraphs))


def test_amendment_records_cover_only_the_marked_span(built):
    data, body = built
    outside = copy.deepcopy(data)
    p1 = next(p for a in outside["articles"] for p in a["paragraphs"] if p["id"] == "p1.1")
    p1["amendments"] = [{"type": "amendment", "ref": "EBA/GL/2023/03", "note": "forged"}]
    assert any("p1.1: amendment records ['EBA/GL/2023/03'] do not match its marked span []" in p
               for p in check_guidance_document(body, outside, DOC.scheme, DOC.layout, DOC.numbered_paragraphs))
    dropped = copy.deepcopy(data)
    for a in dropped["articles"]:
        for p in a["paragraphs"]:
            if p["id"] == "annex.p1":
                p["amendments"] = []
    assert any("annex.p1" in p and "do not match" in p
               for p in check_guidance_document(body, dropped, DOC.scheme, DOC.layout, DOC.numbered_paragraphs))


# --- guideline 2 and its intro ---

def test_guideline_2_and_its_intro_are_served_not_glued_into_the_heading(built, paras):
    data, body = built
    arts = {a["id"]: a for a in data["articles"]}
    assert arts["sguideline-2"]["title"] == "Identifying ML/TF risk factors"
    intro = paras["sguideline-2.u2"]["text"]
    assert intro.startswith("Firms should identify risk factors relating to their customers")
    assert "Firms should note that the following risk factors are not exhaustive" in intro
    assert max(len(h) for h in data["extraction"]["headings"]) < 140  # no paragraph rides in a heading
    # a heading printed over more than max_heading_lines lines is a gate failure
    loose = replace(DOC.scheme, headings=tuple(
        replace(r, lines=None) if r.noun == "Guideline" else r for r in DOC.scheme.headings),
        heading_continuations=())
    from common.narrative import split
    narrative = split(body, loose)
    spans = [b - a + 1 for a, b in narrative.heading_spans]
    assert max(spans) > DOC.scheme.max_heading_lines  # without lines=1 the intro runs into the heading
    mutated = copy.deepcopy(data)
    mutated["extraction"]["headings"] = narrative.headings
    assert any("runs over" in p for p in check_guidance_document(body, mutated, loose, DOC.layout, DOC.numbered_paragraphs))


def test_guideline_19_has_no_leading_colon_and_the_wrapped_titles_are_whole(built):
    arts = {a["id"]: a for a in built[0]["articles"]}
    assert arts["sguideline-19"]["title"] == "Sectoral guideline for firms providing activities of currency exchange offices"
    assert arts["sguideline-17"]["title"] == "Sectoral guideline for regulated crowdfunding platforms"
    assert not any(a["title"].startswith(":") for a in arts.values())


def test_a_footnote_that_runs_over_onto_the_next_page_does_not_leak_into_the_body(built, paras):
    data, body = built
    fn4 = body.footnotes[4]
    assert fn4.endswith("p. 9). You may also consult the EU sanctions map at https://www.sanctionsmap.eu/")
    assert body.footnote_tails[4].startswith("344 28.12.2001, p. 70 )")
    text = json.dumps(data, ensure_ascii=False)
    assert "344 28.12.2001" not in text and "sanctionsmap" not in text  # footnote text is not served
    # a layout that does not declare the continuation fails loudly instead of leaking it
    with pytest.raises(ValueError, match="footnote 4 ends with an unclosed bracket"):
        extract_body(FIXTURE, replace(DOC.layout, footnote_continuations=()))


def test_the_amendments_application_date_is_the_covers_and_the_note_records_the_translation():
    """EBA/GL/2023/03: applies_from is the date the consolidation's cover prints under "Application date" (03.10.2023). The
    EBA's French translation prints 03.10.2023 as the notification deadline and 03.11.2023 as the application date, so the
    cover's date may be the notification deadline; the entry's note says so. Both facts are pinned so a change is a decision."""
    from pypdf import PdfReader

    cover = PdfReader(str(FIXTURE)).pages[0].extract_text()
    assert "03.10.2023" in cover and "EBA/GL/2023/03" in cover  # what the cover prints
    assert DOC.amended_by[0][:3] == ("EBA/GL/2023/03", "incorporated", "2023-10-03")
    assert "03.11.2023" in DOC.amended_by[0][3] and "notification deadline" in DOC.amended_by[0][3]
    life_dates = {e[0]: e[2] for e in amendments_of(DOC)}
    assert life_dates["EBA/GL/2023/03"] == "2023-10-03" and life_dates["EBA/GL/2024/01"] == "2024-12-30"


# --- drawn list markers ---------------------------------------------------------------------

def _paragraph(data, number):
    return next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == number)


def test_lettered_markers_the_pdf_draws_as_shapes_are_restored_where_they_ended_a_roman_list(built):
    """The a)/b)/c) of these lists are drawn, not text (pdftohtml shows nothing there; the rendered pages 53, 80,
    106, 109 show them). Without them f) was served as the tail of e)'s roman items, 17.4 b) inside a), and
    17.6 b)-d) glued onto xi."""
    data, _ = built
    p = _paragraph(data, "8.17")
    keys = [q["key"] for q in p["points"]]
    assert keys == list("abcdef")
    e, f = p["points"][4], p["points"][5]
    assert e["text"].startswith("Document the responsibilities of each institution")
    assert e["text"].endswith("including at least the following:")
    assert e["sub_points"][-1]["id"] == "p8.17.e.iv"
    assert e["sub_points"][-1]["text"].startswith("the information that should be supplied by the respondent")
    assert "With respect to payable-through" not in e["text"]
    assert f["text"].startswith("With respect to payable-through accounts and nested accounts, be satisfied")
    assert f["label"] == "paragraph 8.17(f)"
    p174 = _paragraph(data, "17.4")
    assert [q["key"] for q in p174["points"]] == list("abcdefghijk")
    assert p174["points"][1]["text"].startswith("The CSP permits early redemption of investments")
    assert "early redemption" not in p174["points"][0]["text"]
    p176 = _paragraph(data, "17.6")
    assert [q["key"] for q in p176["points"]] == list("abcd")
    assert p176["points"][1]["text"] == "The investor or the project owner transfer virtual currency."
    assert p176["points"][3]["text"] == "The investor or the project owner are under sanctions."
    assert _node(data, "p17.6.a.xi")["text"] == "Investor is refusing to provide the required CDD."
    assert _node(data, "p17.4.a.ii")["text"].startswith("money is collected but may be returned")
    assert _node(data, "p12.8.b.viii")["text"].startswith("Performing greater levels of scrutiny")
    p128 = _paragraph(data, "12.8")
    assert [q["key"] for q in p128["points"]] == list("abc") and p128["points"][2]["text"] == "Establishing the destination of funds."


def test_the_drawn_markers_are_declared_counted_and_recorded(built):
    data, body = built
    assert DOC.layout.drawn_marker_lines == 778
    assert body.drawn["lines"] == 778
    assert body.drawn["lists"] == [["4.64.", 14], ["8.17.", 6], ["10.8.", 2], ["12.8.", 3], ["17.4.", 11], ["17.6.", 4]]
    assert data["extraction"]["drawn_markers"] == body.drawn


def test_drawn_and_printed_lists_have_their_printed_parents(built):
    data, _ = built
    assert _node(data, "p4.64.a.i.c")["text"] == "adverse media searches."
    assert _node(data, "p4.64.a.ii.c")["text"] == "the destination of funds;"
    assert _node(data, "p4.64.a.ii.d")["text"].endswith("the likely nature of the business relationship.")
    assert _node(data, "p4.64.b")["text"].startswith("Increasing the quality of information")
    assert _node(data, "p4.64.c.iv")["text"].startswith("conducting more frequent")
    assert _node(data, "p10.8.b.iii")["text"].startswith("segmentation of services")
    assert _node(data, "p4.74.a.ii")["text"].endswith("already increased;")


def test_only_the_drawn_keys_are_absent_from_the_poppler_comparison(built):
    from common.ordered import _drawn_key_ids

    data, body = built
    drawn = _drawn_key_ids(data)
    assert "p4.64.a.i.c" in drawn and "p4.64.a.ii.c" not in drawn
    assert "p10.8.b" in drawn and "p10.8.b.iii" not in drawn
    mutated = copy.deepcopy(data)
    mutated["extraction"]["drawn_markers"]["paths"]["4.64."].append("a.ii.c")
    assert any("recorded drawn markers differ" in x for x in check_guidance_document(
        body, mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs))


def test_a_declared_drawn_marker_that_is_not_served_fails_the_gate(built):
    data, body = built
    mutated = copy.deepcopy(data)
    p = _paragraph(mutated, "8.17")
    p["points"].pop()  # f) dropped from the output
    problems = check_guidance_document(body, mutated, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)
    assert any("served markers differ" in x and "p8.17.f" in x for x in problems), problems[:3]
    moved = copy.deepcopy(data)
    q = _paragraph(moved, "8.17")
    q["points"][4]["text"] += " " + q["points"].pop()["text"]  # f) folded back into e)
    assert check_guidance_document(body, moved, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


# Each declared list re-extracts the whole PDF (about 1.5s); one list runs per change, every list under `-m slow`.
def _one_list_then_slow(n, keep):
    return [pytest.param(i, marks=() if i == keep else pytest.mark.slow) for i in range(n)]


def test_the_counts_and_the_declarations_are_gated(built):
    data, body = built
    for change in ({"drawn_marker_lines": 777}, {"drawn_marker_lines": 779}):
        problems = check_guidance_document(body, data, DOC.scheme, replace(DOC.layout, **change), DOC.numbered_paragraphs)
        assert any("glyph-less marker" in x for x in problems), change


@pytest.mark.parametrize("dropped", _one_list_then_slow(len(DOC.layout.drawn_lists), keep=1))
def test_a_list_left_out_of_the_declaration_fails(dropped):
    # a list left out of the declaration: the drawn line that ends a roman list would land in the wrong unit
    lists = tuple(x for i, x in enumerate(DOC.layout.drawn_lists) if i != dropped)
    layout = replace(DOC.layout, drawn_lists=lists)
    if DOC.layout.drawn_lists[dropped][0] == "10.8.":
        # The roman list ends the paragraph. No following drawn letter signals the missing parent.
        data, body = build(FIXTURE, replace(DOC, layout=layout))
        assert any("opens like a marker" in x and "i. relies" in x
                   for x in check_guidance_document(body, data, DOC.scheme, layout))
    else:
        with pytest.raises(ValueError, match="marker drawn without text follows a roman list|declared drawn lists"):
            extract_body(FIXTURE, layout)


def test_a_declared_list_that_is_not_there_or_has_the_wrong_length_fails():
    # a declared list that is not there, or has the wrong length
    with pytest.raises(ValueError, match="declared drawn lists not found"):
        extract_body(FIXTURE, replace(DOC.layout, drawn_lists=DOC.layout.drawn_lists + (("99.99.", 2),)))
    with pytest.raises(ValueError):
        extract_body(FIXTURE, replace(DOC.layout, drawn_lists=DOC.layout.drawn_lists[:1] + (("8.17.", 7),) + DOC.layout.drawn_lists[2:]))


@pytest.mark.parametrize("i", _one_list_then_slow(len(DOC.layout.drawn_lists), keep=4))  # 17.4, the list the bug was found on
def test_a_list_declared_one_item_short_fails_instead_of_merging_its_last_item(i):
    """17.4 declared as 10 or 17.6 as 3 used to ingest 'ok' with the last item folded into the one
    before it, because the recorded count was built from the declaration. The page's drawn lines are counted
    against it, so every list fails when short, not only one a roman list follows."""
    anchor, n = DOC.layout.drawn_lists[i]
    short = DOC.layout.drawn_lists[:i] + ((anchor, n - 1),) + DOC.layout.drawn_lists[i + 1:]
    with pytest.raises(ValueError, match="more items than layout.drawn_lists says|roman list|drawn paths"):
        extract_body(FIXTURE, replace(DOC.layout, drawn_lists=short))
    long = DOC.layout.drawn_lists[:i] + ((anchor, n + 1),) + DOC.layout.drawn_lists[i + 1:]
    with pytest.raises(ValueError):
        extract_body(FIXTURE, replace(DOC.layout, drawn_lists=long))


def test_the_last_item_of_17_4_and_17_6_is_a_unit_of_its_own(built):
    data, _ = built
    for pid, last, before in (("17.4", "k", "j"), ("17.6", "d", "c")):
        p = _paragraph(data, pid)
        letters = [x["id"].rsplit(".", 1)[1] for x in p["points"]]
        assert letters[-1] == last and before in letters
        assert p["points"][-1]["text"] and p["points"][-1]["text"] not in p["points"][-2]["text"]


# --- headings printed inside a list ---------------------------------------------------------------

def _node(data, node_id):
    def walk(n):
        yield n
        for q in (n.get("points") or []) + (n.get("sub_points") or []):
            yield from walk(q)

    return next(x for a in data["articles"] for p in a["paragraphs"] for x in walk(p) if x["id"] == node_id)


def test_the_annex_heading_between_i_and_j_opens_no_point_and_ends_no_text(built):
    """"Operations in jurisdictions associated with higher ML/TF risks and high-risk third countries" is printed
    between i) and j) of the Annex's list. It was glued onto the end of point i)."""
    data, _ = built
    heading = "Operations in jurisdictions associated with higher ML/TF risks and high-risk third countries"
    i, j, k = (_node(data, f"annex.p2.{x}") for x in "ijk")
    assert i["text"].endswith("strategic deficiencies in their AML/CFT regime?")
    assert heading not in json.dumps(data["articles"], ensure_ascii=False)  # a printed heading, not a unit's text
    assert heading in data["extraction"]["headings"]
    assert j["text"].startswith("Does the NPO operate or deliver assistance in jurisdictions") and j["text"].endswith("in conflict zones?")
    assert k["text"].startswith("In such situations, does the NPO rely on third parties")


def test_an_undeclared_heading_inside_a_list_fails_the_gate_and_is_found_generally(built):
    """Not only this heading: any unmarked, unpunctuated line after a finished item and before the next
    marker is flagged, unless the scheme declares it (inline_headings)."""
    data, body = built
    undeclared = replace(DOC.scheme, inline_headings=tuple(h for h in DOC.scheme.inline_headings
                                                            if not h.startswith("Operations in")))
    problems = check_guidance_document(body, data, undeclared, DOC.layout, DOC.numbered_paragraphs)
    assert any("reads like a heading printed inside a list" in x and "Operations in jurisdictions" in x
               for x in problems), problems[:3]
    # the three that were declared already are still the only others in the document
    declared = [h for h in DOC.scheme.inline_headings]
    assert len(declared) == 4
    assert check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs) == []
