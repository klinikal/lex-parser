"""Mechanical proof of completeness, run over every UK document.

The EU parser needed PDF ground truth and a section-by-section review because its
source HTML was lossy and untyped. CLML is neither: it states its own
provision count and gives every provision an id, so completeness is proved
rather than sampled. Deliberately NOT compared against the legislation.gov.uk
PDF — that is the as-made text, which disagrees with the amended XML by
design and would fail on every amended provision.

Structural completeness (right counts, right ids) is only half the proof —
see test_invariant_6_catches_glued_text and test_invariant_7_catches_a_
silently_empty_schedule for the text-integrity half, added after real
content bugs surfaced that every count-based check missed entirely.
"""

import xml.etree.ElementTree as ET

import pytest

from sources.uk.invariants import check_uk_document
from common.paths import SOURCE_DIR
from sources.uk.tests.conftest import (
    UK_FIXTURE_NAMES,
    load_uk_fixture,
    parse_uk_fixture,
    uk_fixture_path,
)

NS = "http://www.legislation.gov.uk/namespaces/legislation"

DOCUMENTS = ["uksi-2017-752", "uksi-2011-99", "uksi-2017-692"]


def load_document(slug):
    path = SOURCE_DIR / "uk" / f"{slug}.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched — run sources.uk.fetch first")
    from sources.uk.clml import load
    from sources.uk.export import to_json

    return load(path), to_json(path)


@pytest.mark.parametrize("slug", DOCUMENTS)
def test_document_passes_the_structural_invariants(slug):
    """A clean check_uk_document run means "no invention, no dropped run,
    no wholly silent unit - within what these checks know how to look for",
    which is a strong regression gate and not a completeness proof. Named
    for what it checks; see sources/uk/invariants.py for the known blind spots."""
    root, data = load_document(slug)
    problems = check_uk_document(root, data)
    assert not problems, f"{slug}:\n" + "\n".join(problems[:30])

    # Negative control on real output: swap two schedule paragraphs and the
    # order check must notice (every cached SI has a Part with two or more).
    items = next(
        part["items"] for annex in data["annexes"] for part in annex["parts"] if len(part["items"]) >= 2
    )
    items[0], items[1] = items[1], items[0]
    assert _order_problems(root, data), slug


def test_invariants_catch_a_dropped_provision():
    """The harness must fail when something IS missing, or it proves nothing."""
    root = load_uk_fixture("invariants-e2e")
    data = parse_uk_fixture("invariants-e2e")
    data["articles"] = data["articles"][:-1]
    problems = check_uk_document(root, data)
    assert problems
    assert any("provision count" in p for p in problems)


def test_invariants_surface_an_unresolved_character_name():
    """An unmapped <Character Name> must not abort the parse (see
    sources.uk.clml._normalize_characters), but the substitution it makes
    must be visible in check_uk_document's problems, not silent."""
    from sources.uk.clml import UNRESOLVED_CHARACTER_ATTR

    root = load_uk_fixture("invariants-e2e")
    data = parse_uk_fixture("invariants-e2e")
    # Real document has no unresolved Character elements — inject one
    # synthetically, mirroring how _normalize_characters would have
    # tagged it, to prove the invariant surfaces it rather than requiring
    # a from-scratch document that reproduces the real defect.
    injected = ET.SubElement(root, f"{{{NS}}}Character")
    injected.set("Name", "TotallyMadeUpGlyph")
    injected.text = " "
    injected.set(UNRESOLVED_CHARACTER_ATTR, "TotallyMadeUpGlyph")

    problems = check_uk_document(root, data)
    assert any("unmapped" in p and "TotallyMadeUpGlyph" in p for p in problems)


def test_invariants_catch_a_dropped_definition():
    """Drop the first definition whose term string is unique in the
    document. Invariant 3 diffs distinct term STRINGS, so dropping a
    definition whose term is shared with a surviving scoped redefinition
    (sources.uk.definitions keeps those deliberately, per Task 10 Correction
    2) wouldn't change that set — not a real gap, just the wrong probe."""
    root = load_uk_fixture("invariants-e2e")
    data = parse_uk_fixture("invariants-e2e")
    terms = [d["term"] for d in data["definitions"]]
    unique_index = next(i for i, t in enumerate(terms) if terms.count(t) == 1)
    del data["definitions"][unique_index]
    problems = check_uk_document(root, data)
    assert any("Term" in p for p in problems)


@pytest.mark.parametrize("name", UK_FIXTURE_NAMES)
def test_regeneration_is_byte_identical(name):
    """Spec §7.1 invariant 5. A parser whose output drifts between runs
    cannot be verified once — every QA result would have a shelf life."""
    import json

    from sources.uk.export import to_json

    path = uk_fixture_path(name)
    first = json.dumps(to_json(path), indent=2, ensure_ascii=False)
    second = json.dumps(to_json(path), indent=2, ensure_ascii=False)
    assert first == second


# --- Correction 1: invariant 1's expected count excludes BlockAmendment-
# quoted P1s (id-less), not raw NumberOfProvisions. Verified numbers from
# the addendum's reconciliation table.

EXPECTED_COUNTS = {
    "uksi-2017-752": {"declared": 281, "real_provisions": 262, "articles": 166, "annex_items": 96},
    "uksi-2011-99": {"declared": 188, "real_provisions": 183, "articles": 88, "annex_items": 95},
    "uksi-2017-692": {"declared": 330, "real_provisions": 311, "articles": 146, "annex_items": 165},
}


@pytest.mark.parametrize("slug", DOCUMENTS)
def test_provision_count_matches_verified_reconciliation(slug):
    root, data = load_document(slug)
    expected = EXPECTED_COUNTS[slug]

    assert int(root.get("NumberOfProvisions")) == expected["declared"]
    assert len(data["articles"]) == expected["articles"]

    annex_items = sum(len(part["items"]) for annex in data["annexes"] for part in annex["parts"])
    assert annex_items == expected["annex_items"]
    assert len(data["articles"]) + annex_items == expected["real_provisions"]

    # And check_uk_document must agree this is complete, not flag a mismatch
    # against the raw declared count.
    assert not check_uk_document(root, data)


# --- Correction 2: invariant 6, text integrity.


def _fake_root(source_xml):
    return ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1"><Secondary>'
        f"<Body>{source_xml}</Body></Secondary><Commentaries/></Legislation>"
    )


def _fake_data(article_id, text, trailing_text=""):
    return {
        "articles": [
            {
                "id": article_id,
                "label": "regulation 1",
                "paragraphs": [
                    {
                        "id": article_id,
                        "text": text,
                        "trailing_text": trailing_text,
                        "points": [],
                    }
                ],
            }
        ],
        "annexes": [],
        "definitions": [],
    }


def test_invariant_6_catches_glued_text():
    """The real historical bug: inside a <BlockAmendment>, a QUOTED
    provision's own Pnumber ("e") glued straight onto its own body text
    ("the person does not meet...") with no separator, because the pre-fix
    renderer plain-itertext()'d straight through the quoted provision
    instead of treating it as a boundary needing a marker. The quoted P1
    carries no id (the real discriminator for "this is someone else's
    text" — see sources.uk.clml's module docstring), matching real
    documents exactly."""
    root = _fake_root(
        '<P1 id="reg-1"><Pnumber>1</Pnumber><P1para>'
        "<BlockAmendment><P1><Pnumber>e</Pnumber><P1para>"
        "<Text>the person does not meet the condition</Text>"
        "</P1para></P1></BlockAmendment>"
        "</P1para></P1>"
    )
    outer = root.find(f".//{{{NS}}}P1[@id='reg-1']")
    assert outer is not None

    # Correctly rendered (the "(e) " marker the fix inserts): passes.
    good = _fake_data("reg-1", "", trailing_text="(e) the person does not meet the condition")
    assert not check_uk_document(root, good)

    # Glued with no separator at the quoted provision's boundary — the
    # actual pre-fix shape ("ethe person...", no marker, no space): fails.
    bad = _fake_data("reg-1", "", trailing_text="ethe person does not meet the condition")
    problems = check_uk_document(root, bad)
    assert any("not reconstructible" in p for p in problems)


def test_invariant_6_tolerates_known_insertions():
    """The parser deliberately inserts "(n) " before a quoted provision's
    rendered body — but ONLY when the source genuinely has one (the marker
    filter is scoped to markers the source justifies, see _expected_markers
    / the C2 fix) — " | " between table cells, and "; " between list
    items. None of those characters exist in the source. The invariant
    must not flag them as invented, but only where the source structure
    actually backs the insertion."""
    marker_root = _fake_root(
        '<P1 id="reg-2"><Pnumber>2</Pnumber><P1para>'
        "<BlockAmendment><P1><Pnumber>e</Pnumber><P1para>"
        "<Text>the person does not meet the condition</Text>"
        "</P1para></P1></BlockAmendment>"
        "</P1para></P1>"
    )
    marker_prefixed = _fake_data(
        "reg-2", "", trailing_text="(e) the person does not meet the condition"
    )
    assert not check_uk_document(marker_root, marker_prefixed)

    plain_root = _fake_root(
        '<P1 id="reg-3"><Pnumber>3</Pnumber><P1para>'
        "<Text>the person does not meet the condition</Text>"
        "</P1para></P1>"
    )
    table_like = _fake_data("reg-3", "the person | does not meet | the condition")
    assert not check_uk_document(plain_root, table_like)

    list_like = _fake_data("reg-3", "the person; does not meet; the condition")
    assert not check_uk_document(plain_root, list_like)


# --- Correction 5: invariant 7, nothing silently empty.


def test_invariant_7_catches_a_silently_empty_schedule():
    """The Money Laundering Regulations bug: Schedule 1 parsed to zero
    items, no table, no text, while its source ScheduleBody held real
    content in a bare <P> nothing looked at. Every count-based invariant
    agreed that output was correct — this is the check that would not have."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="0"><Secondary>'
        '<Body/><Schedules><Schedule id="schedule-1">'
        "<TitleBlock><Title>Professional Bodies</Title></TitleBlock>"
        "<ScheduleBody><P>The Association of Chartered Certified Accountants; "
        "The Institute of Chartered Accountants in England and Wales</P>"
        "</ScheduleBody></Schedule></Schedules></Secondary><Commentaries/></Legislation>"
    )
    data = {
        "articles": [],
        "annexes": [
            {
                "id": "schedule-1",
                "label": "Schedule 1",
                "parts": [{"title": None, "items": [], "trailing_text": ""}],
                "data_table": None,
            }
        ],
        "definitions": [],
    }
    problems = check_uk_document(root, data)
    assert any("no items, data_table or trailing text" in p for p in problems)


def test_invariant_7_allows_a_genuinely_empty_schedule():
    """A fully repealed schedule with no remaining body text is a legitimate
    empty case, not a bug — the invariant must not flag it."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="0"><Secondary>'
        '<Body/><Schedules><Schedule id="schedule-2">'
        "<TitleBlock><Title>Revoked Schedule</Title></TitleBlock>"
        "<ScheduleBody/></Schedule></Schedules></Secondary><Commentaries/></Legislation>"
    )
    data = {
        "articles": [],
        "annexes": [
            {
                "id": "schedule-2",
                "label": "Schedule 2",
                "parts": [{"title": None, "label": "Schedule", "items": [], "trailing_text": ""}],
                "data_table": None,
            }
        ],
        "definitions": [],
    }
    assert not check_uk_document(root, data)


def test_invariant_7_catches_a_silently_empty_nested_point():
    """Invariant 7 must recurse into Points/sub_points, not just stop at
    Article/Paragraph/AnnexPart. Build a paragraph whose point (a) has a
    genuine nested sub-point (a)(i) with real source text, but whose parsed
    output for (a)(i) is wholly empty (text, sub_points and trailing_text
    all blank) — the exact shape a count-only or top-level-only check
    cannot see, since the parent paragraph and point (a) both still look
    non-empty (they have a points/sub_points list to point to)."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1"><Secondary><Body>'
        '<P1 id="regulation-1"><Pnumber>1</Pnumber>'
        '<P2 id="regulation-1-1"><Pnumber>1</Pnumber>'
        '<P3 id="regulation-1-1-a"><Pnumber>a</Pnumber>'
        '<P4 id="regulation-1-1-a-i"><Pnumber>i</Pnumber>'
        "<Text>Real nested content that the parser silently dropped.</Text>"
        "</P4></P3></P2></P1>"
        "</Body></Secondary><Commentaries/></Legislation>"
    )
    data = {
        "articles": [
            {
                "id": "regulation-1",
                "paragraphs": [
                    {
                        "id": "regulation-1-1",
                        "number": "1",
                        "text": "",
                        "trailing_text": "",
                        "points": [
                            {
                                "id": "regulation-1-1-a",
                                "key": "a",
                                "text": "",
                                "trailing_text": "",
                                "sub_points": [
                                    {
                                        "id": "regulation-1-1-a-i",
                                        "key": "i",
                                        "text": "",
                                        "trailing_text": "",
                                        "sub_points": [],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
        "annexes": [],
        "definitions": [],
    }
    problems = check_uk_document(root, data)
    assert any(
        "point 'regulation-1-1-a-i' has no text, sub_points or trailing_text" in p
        for p in problems
    )


# --- Fix round 1: C1, coverage (invariant 6b) — a subsequence check alone
# proves no invention, never no OMISSION. A parser that drops a clause from
# the middle of a paragraph, leaving real text on both sides, still
# produces a shorter-but-valid subsequence and would sail through
# _invariant_6_no_invention alone.


def test_invariant_6_coverage_catches_a_deleted_clause():
    """Take a REAL provision's parsed output from a cached document and
    delete a clause from the middle of its own text, leaving real words on
    both sides — the exact shape the no-invention check cannot see (proven
    by test_invariant_6_no_invention_alone_misses_the_same_deletion below).
    The coverage check must fire."""
    root = load_uk_fixture("p1-p2-p3-nesting")
    data = parse_uk_fixture("p1-p2-p3-nesting")
    target_id = "regulation-5-1"
    paragraph = next(
        p
        for article in data["articles"]
        for p in article["paragraphs"]
        if p["id"] == target_id
    )
    original = paragraph["text"]
    assert "must contain or be accompanied by" in original
    # Delete a mid-sentence clause — real words survive on both sides.
    paragraph["text"] = original.replace("must contain or be accompanied by ", "")

    problems = check_uk_document(root, data)
    assert any("unaccounted for" in p for p in problems)


def test_invariant_6_no_invention_alone_misses_the_same_deletion():
    """Companion to the test above: prove the gap is real, not assumed —
    the SAME mid-provision deletion must NOT be caught by the
    no-invention/subsequence check in isolation, which is exactly why the
    coverage check had to be added rather than relied on to already work."""
    from sources.uk.invariants import _invariant_6_no_invention

    root = load_uk_fixture("p1-p2-p3-nesting")
    data = parse_uk_fixture("p1-p2-p3-nesting")
    target_id = "regulation-5-1"
    paragraph = next(
        p
        for article in data["articles"]
        for p in article["paragraphs"]
        if p["id"] == target_id
    )
    paragraph["text"] = paragraph["text"].replace("must contain or be accompanied by ", "")

    assert not _invariant_6_no_invention(root, data)


# --- Fix round 1: C2 — the marker filter must not be a blind, unscoped
# regex strip that can empty a node's words out to nothing and vacuously
# pass. A node whose real text has been replaced by marker-shaped tokens
# with no backing structure — or with backing structure but no real body
# words left — must be reported by SOME invariant, never silently skipped.


def test_invariant_6_reports_a_marker_only_node():
    """A node with a genuine nested quoted provision (so "(e)" IS an
    expected marker — this is not the "unjustified marker" case) whose
    output has nonetheless been corrupted to nothing but that marker, with
    the quoted body's real words entirely missing. The no-invention check
    alone can vacuously pass this (marker filtered, nothing left to check
    against) — the coverage check must not, and check_uk_document as a
    whole must report it."""
    root = _fake_root(
        '<P1 id="reg-4"><Pnumber>4</Pnumber><P1para>'
        "<BlockAmendment><P1><Pnumber>e</Pnumber><P1para>"
        "<Text>the person does not meet the condition</Text>"
        "</P1para></P1></BlockAmendment>"
        "</P1para></P1>"
    )
    marker_only = _fake_data("reg-4", "", trailing_text="(e)")

    problems = check_uk_document(root, marker_only)
    assert problems
    assert any("unaccounted for" in p for p in problems)


# --- Fix round 1: I1 — the "match against ANY candidate" tolerance for a
# duplicate source id (real: uksi/2011/99, see _id_map) must not let a
# genuine defect launder itself against an unrelated decoy that happens to
# share the same id.


def test_duplicate_id_any_candidate_does_not_launder_a_real_defect():
    """Two distinct <P1> elements share one id (mirroring the real
    uksi/2011/99 quirk) with UNRELATED content. Output that correctly
    matches one of them passes (any-candidate tolerance). Output that
    matches NEITHER must still fail — the tolerance must not treat "some
    element somewhere shares this id" as a free pass for content that
    doesn't correspond to either of them. Checked directly against
    _invariant_6_no_invention (not the whole document check) since a
    single fabricated pair of duplicate-id elements isn't a self-consistent
    whole document for the other invariants (count, id-completeness) to
    reason about."""
    from sources.uk.invariants import _invariant_6_no_invention

    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="2"><Secondary><Body>'
        '<P1 id="dup"><Pnumber>a</Pnumber><P1para>'
        "<Text>the applicant must hold a valid licence</Text>"
        "</P1para></P1>"
        '<P1 id="dup"><Pnumber>b</Pnumber><P1para>'
        "<Text>unrelated content about something else entirely</Text>"
        "</P1para></P1>"
        "</Body></Secondary><Commentaries/></Legislation>"
    )

    clean = _fake_data("dup", "the applicant must hold a valid licence")
    assert not _invariant_6_no_invention(root, clean)

    corrupted = _fake_data("dup", "the applicant must invented nonsense words")
    problems = _invariant_6_no_invention(root, corrupted)
    assert any("not reconstructible" in p for p in problems)


def test_sibling_between_paras_fixture_passes_and_a_reorder_is_still_caught():
    """ITA 2007 section-219-2 / section-243-4 (a <Formula> / <Tabular>
    between two paragraph containers) must pass the reconstruction check,
    and moving that same content back out of order, which is what the
    parser used to do, must still fail it. The invariant was right about
    this shape; the negative control keeps it from being loosened to
    accommodate it."""
    root = load_uk_fixture("sibling-between-paras")
    data = parse_uk_fixture("sibling-between-paras")
    assert check_uk_document(root, data) == []

    paragraph = next(
        p for a in data["articles"] for p in a["paragraphs"] if p["id"] == "section-243-4"
    )
    head, _, tail = paragraph["text"].partition(" Provision | ")
    table, _, closing = tail.partition(" | References in this")
    paragraph["text"] = f"{head} References in this{closing}"
    paragraph["trailing_text"] = f"Provision | {table} |"
    problems = check_uk_document(root, data)
    assert any("not reconstructible" in p for p in problems), problems


def test_schedule_bare_p_wrapper_provisions_are_nodes_and_the_checks_still_bite():
    """uksi/2005/1529 Schedule 3: a Part's lead-in sentence and its lettered
    P3 paragraphs sit in a bare <P> with no P1 around them. Their text used
    to survive only inside AnnexPart.trailing_text, so every one of their
    ids was absent from the output (the id-completeness check was right).
    They must now be nodes, and the wrapper must not be counted as a P1."""
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    assert check_uk_document(root, data) == []
    for part in data["annexes"][0]["parts"]:
        assert part["trailing_text"] == ""  # nothing glued back into prose

    # Negative controls: dropping a wrapped provision is still reported.
    part = data["annexes"][0]["parts"][0]
    dropped = part["items"][0]["sub_points"].pop(0)
    assert dropped["id"] == "schedule-3-paragraph-a"
    assert any("absent from the output" in p for p in check_uk_document(root, data))
    # ...and the P1 count check is not blinded by excluding the wrapper:
    # a fabricated extra item whose source element is a P1 is still counted.
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    ET.SubElement(root.find(f".//{{{NS}}}ScheduleBody"), f"{{{NS}}}P1", id="x")
    root.set("NumberOfProvisions", "1")
    assert any("provision count" in p for p in check_uk_document(root, data))


def test_text_among_subsections_is_kept_and_the_checks_still_bite():
    """EMR regulation-14 (a closing sentence between two P2s) and Companies
    Act 2006 section-790I (a lead-in before the first P2). The subsection path
    read nothing but the P2s, so both sentences were dropped and no invariant
    noticed. Each is now its own unnumbered unit, cited through the provision
    (not through the subsection it follows), and the checks account for it."""
    root = load_uk_fixture("p1-sibling-text-among-subsections")
    data = parse_uk_fixture("p1-sibling-text-among-subsections")
    assert check_uk_document(root, data) == []

    first, closing, second = data["articles"][0]["paragraphs"]
    assert first["trailing_text"] == "" and first["label"] == "regulation 14(1)"
    assert closing["number"] == "" and closing["label"] == "regulation 14"
    assert closing["id"] == "regulation-14-text-1"

    # Negative controls
    paragraphs = data["articles"][0]["paragraphs"]
    paragraphs.remove(closing)  # the old behaviour: the sentence is dropped
    assert any("outside their subsections" in p for p in check_uk_document(root, data))
    paragraphs.insert(1, dict(closing, text=closing["text"] + " invented words"))
    assert any("outside their subsections" in p for p in check_uk_document(root, data))

    data = parse_uk_fixture("p1-sibling-text-among-subsections")
    lead = data["articles"][1]["paragraphs"][0]
    lead["text"] = lead["text"].replace("fails to comply with", "")
    assert any("outside their subsections" in p for p in check_uk_document(root, data))

    # Removing the lead-in unit wholesale (what the parser used to do to
    # section-790I) must fail too, not only blanking or truncating it.
    data = parse_uk_fixture("p1-sibling-text-among-subsections")
    paragraphs = data["articles"][1]["paragraphs"]
    assert paragraphs[0]["id"] == "section-790I-text-1"
    del paragraphs[0]
    assert any("outside their subsections" in p for p in check_uk_document(root, data))


# ---- glossary text, emitted ids, schedule count/order, provision text ----


def _data_for(tmp_path, body_xml, schedules_xml=""):
    """Parse an inline instrument through the real export path."""
    from sources.uk.export import to_json

    path = tmp_path / "doc.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="0"><Secondary>'
        f"<Body>{body_xml}</Body><Schedules>{schedules_xml}</Schedules></Secondary></Legislation>",
        encoding="utf-8",
    )
    from sources.uk.clml import load

    return load(path), to_json(path)


def test_definition_without_real_text_is_not_emitted_and_the_check_fails_on_one():
    """A repealed section is nothing but dots (FSMA 2000 section 102C). A
    heading term pointing at it must not become the definition ". . ."."""
    root = load_uk_fixture("term-in-heading")
    data = parse_uk_fixture("term-in-heading")
    assert check_uk_document(root, data) == []
    assert "home State" not in [d["term"] for d in data["definitions"]]
    for bad_text in (". . . . . .", "", "“The applicable period”;"):
        broken = parse_uk_fixture("term-in-heading")
        broken["definitions"][0]["text"] = bad_text
        assert any("no real definition text" in p for p in check_uk_document(root, broken)), bad_text


def test_repeated_source_ids_are_keyed_and_a_shared_id_is_reported():
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    assert check_uk_document(root, data) == []
    points = data["annexes"][0]["parts"][0]["items"][0]["sub_points"][1]["sub_points"]
    assert [p["id"] for p in points[2:]] == ["schedule-3-paragraph-b-iii", "schedule-3-paragraph-b-iii-dup2"]
    points[3]["id"] = points[2]["id"]  # what the parser used to emit
    assert any("more than one unit" in p for p in check_uk_document(root, data))


def test_no_emitted_unit_has_an_empty_id():
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    item = data["annexes"][0]["parts"][0]["items"][0]
    assert item["id"] == "schedule-3-part-A1-wrapper1"  # the source <P> has no id
    item["id"] = ""
    assert any("empty id" in p for p in check_uk_document(root, data))


def test_an_invented_schedule_item_is_still_counted(tmp_path):
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    part = data["annexes"][0]["parts"][0]
    part["items"].append(dict(part["items"][0], id="not-in-the-source", sub_points=[]))
    assert any("provision count" in p for p in check_uk_document(root, data))


def test_wrappers_and_p1s_in_one_part_keep_source_order(tmp_path):
    p1 = lambda n: (  # noqa: E731
        f'<P1 id="schedule-1-paragraph-{n}"><Pnumber>{n}</Pnumber><P1para><Text>p1 {n}</Text></P1para></P1>'
    )
    wrapper = (
        '<P id="w"><Text>lead</Text><P3 id="w-a"><Pnumber>a</Pnumber><P3para><Text>wrapped</Text></P3para></P3></P>'
    )
    schedule = (
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number><ScheduleBody>'
        f"{p1(1)}{wrapper}{p1(2)}</ScheduleBody></Schedule>"
    )
    root, data = _data_for(tmp_path, "", schedule)
    ids = [i["id"] for i in data["annexes"][0]["parts"][0]["items"]]
    assert ids == ["schedule-1-paragraph-1", "w", "schedule-1-paragraph-2"]
    assert check_uk_document(root, data) == []


def test_text_between_paragraph_containers_does_not_fail_valid_output(tmp_path):
    body = (
        '<P1group><Title>T</Title><P1 id="section-1"><Pnumber>1</Pnumber>'
        '<P1para><P2 id="section-1-1"><Pnumber>1</Pnumber><P2para><Text>First.</Text></P2para></P2></P1para>'
        "<Formula><Text>A x B</Text></Formula>"
        '<P1para><Text>closing words</Text><P2 id="section-1-2"><Pnumber>2</Pnumber><P2para><Text>Second.</Text></P2para></P2></P1para>'
        "</P1></P1group>"
    )
    root, data = _data_for(tmp_path, body)
    units = [p for p in data["articles"][0]["paragraphs"] if p["number"] == ""]
    assert [u["text"] for u in units] == ["A x B closing words"]
    assert check_uk_document(root, data) == []


def test_provision_text_unit_must_sit_where_its_source_text_sits():
    """The closing sentence of regulation 14 sits between subsections (1) and
    (2). Moving it elsewhere, or padding it with a subsection's words, must
    fail even though every word still exists in the provision."""
    root = load_uk_fixture("p1-sibling-text-among-subsections")
    assert check_uk_document(root, parse_uk_fixture("p1-sibling-text-among-subsections")) == []

    data = parse_uk_fixture("p1-sibling-text-among-subsections")
    paragraphs = data["articles"][0]["paragraphs"]
    paragraphs.append(paragraphs.pop(1))  # after subsection (2)
    assert any("outside their subsections" in p for p in check_uk_document(root, data))

    data = parse_uk_fixture("p1-sibling-text-among-subsections")
    paragraphs = data["articles"][0]["paragraphs"]
    paragraphs[1]["text"] += " " + paragraphs[2]["text"]  # borrowed from subsection (2)
    assert any("outside their subsections" in p for p in check_uk_document(root, data))


def test_losing_either_twin_of_a_repeated_source_id_fails():
    root = load_uk_fixture("duplicate-source-id")
    for lost in ("schedule-5-paragraph-2-1B-c", "schedule-5-paragraph-2-1B-c-dup2"):
        data = parse_uk_fixture("duplicate-source-id")
        assert check_uk_document(root, data) == []

        def drop(points):
            points[:] = [p for p in points if p["id"] != lost]
            for p in points:
                drop(p["sub_points"])

        for annex in data["annexes"]:
            for part in annex["parts"]:
                drop(part["items"])
        assert any("absent from the output" in p for p in check_uk_document(root, data)), lost


def test_generated_ids_never_take_an_id_the_source_has(tmp_path):
    """A source with a real 's-text-1' and a real 't-dup2' (next to two uses of
    't'): generated ids must not reuse them, and the real 't-dup2' must not be
    mistaken for a twin of 't' when mapping back."""
    body = (
        '<P1group><Title>T</Title><P1 id="s"><Pnumber>1</Pnumber><P1para><Text>lead-in words</Text>'
        '<P2 id="s-text-1"><Pnumber>1</Pnumber><P2para><Text>First.</Text></P2para></P2>'
        "</P1para></P1></P1group>"
        '<P1group><Title>U</Title><P1 id="t"><Pnumber>2</Pnumber><P1para><Text>one</Text></P1para></P1>'
        '<P1 id="t"><Pnumber>3</Pnumber><P1para><Text>two</Text></P1para></P1>'
        '<P1 id="t-dup2"><Pnumber>4</Pnumber><P1para><Text>three</Text></P1para></P1></P1group>'
    )
    root, data = _data_for(tmp_path, body)
    assert check_uk_document(root, data) == []
    assert [p["id"] for p in data["articles"][0]["paragraphs"]] == ["s-text-2", "s-text-1"]
    assert [a["id"] for a in data["articles"][1:]] == ["t", "t-dup3", "t-dup2"]
    assert data["articles"][2]["paragraphs"][0]["id"] == "t-dup3"  # follows its Article
    data["articles"][2]["id"] = data["articles"][2]["paragraphs"][0]["id"] = "t-dup9"  # an unknown key maps back to 't'
    assert check_uk_document(root, data) == []
    del data["articles"][3]  # the real 't-dup2' is its own id, not a twin of 't'
    assert any("absent from the output" in p for p in check_uk_document(root, data))


def _twin_articles(tmp_path):
    def p1(a, b, c, d):
        return (
            f'<P1 id="X"><Pnumber>1</Pnumber><P1para><P2 id="X-1"><Pnumber>1</Pnumber><P2para><Text>{a}</Text></P2para></P2>'
            f'<Text>{b}</Text><P2 id="X-2"><Pnumber>2</Pnumber><P2para><Text>{c}</Text></P2para></P2></P1para></P1>'
        )

    body = "<P1group><Title>T</Title>" + p1("one", "closing alpha beta", "two", "") + p1("uno", "closing gamma delta", "dos", "") + "</P1group>"
    return _data_for(tmp_path, body)


def _text_unit(article):
    return next(p for p in article["paragraphs"] if p["id"].startswith("X-text-") and not p["number"])


def test_text_units_of_a_repeated_provision_id_are_checked_against_their_own_element(tmp_path):
    root, data = _twin_articles(tmp_path)
    assert [a["id"] for a in data["articles"]] == ["X", "X-dup2"]
    assert check_uk_document(root, data) == []

    for label, change in (
        ("deleted", lambda a: a["paragraphs"].remove(_text_unit(a))),
        ("twin 1's words", lambda a: _text_unit(a).update(text="closing alpha beta")),
        ("invented words", lambda a: _text_unit(a).update(text="invented words")),
    ):
        root, data = _twin_articles(tmp_path)
        change(data["articles"][1])
        assert any("outside their subsections" in p for p in check_uk_document(root, data)), label


def test_a_repeated_id_twin_given_its_siblings_text_fails():
    """Both uses of schedule-5-paragraph-2-1B-c (a real pair, trimmed) carry
    different text. Giving the second the first's text still fits the first's
    source element, but the two uses must fit different elements."""
    root = load_uk_fixture("duplicate-source-id")
    data = parse_uk_fixture("duplicate-source-id")
    assert check_uk_document(root, data) == []

    def find(points, wanted):
        for p in points:
            if p["id"] == wanted:
                return p
            found = find(p["sub_points"], wanted)
            if found:
                return found

    items = [i for a in data["annexes"] for part in a["parts"] for i in part["items"]]
    first = find(items, "schedule-5-paragraph-2-1B-c")
    second = find(items, "schedule-5-paragraph-2-1B-c-dup2")
    second["text"], second["trailing_text"] = first["text"], first["trailing_text"]
    problems = check_uk_document(root, data)
    assert any("not reconstructible" in p for p in problems) or any("unaccounted for" in p for p in problems)


def test_punctuation_only_text_between_subsections_is_not_a_false_failure(tmp_path):
    body = (
        '<P1group><Title>T</Title><P1 id="s"><Pnumber>1</Pnumber><P1para><Text>;</Text>'
        '<P2 id="s-1"><Pnumber>1</Pnumber><P2para><Text>sub</Text></P2para></P2><Text>Tail</Text></P1para></P1></P1group>'
    )
    root, data = _data_for(tmp_path, body)
    assert [p["text"] for p in data["articles"][0]["paragraphs"] if not p["number"]] == [";", "Tail"]
    assert check_uk_document(root, data) == []
    del data["articles"][0]["paragraphs"][0]  # the punctuation unit is still a unit
    assert any("outside their subsections" in p for p in check_uk_document(root, data))


def test_wrapper_ids_skip_ids_the_source_has(tmp_path):
    wrapper = '<P><Text>lead</Text><P3 id="{}"><Pnumber>a</Pnumber><P3para><Text>x</Text></P3para></P3></P>'
    schedule = (
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number><ScheduleBody>'
        '<P1 id="schedule-1-wrapper1"><Pnumber>1</Pnumber><P1para><Text>real</Text></P1para></P1>'
        + wrapper.format("w-a") + wrapper.format("w-b")
        + "</ScheduleBody></Schedule>"
    )
    root, data = _data_for(tmp_path, "", schedule)
    ids = [i["id"] for i in data["annexes"][0]["parts"][0]["items"]]
    assert ids == ["schedule-1-wrapper1", "schedule-1-wrapper2", "schedule-1-wrapper3"]
    assert check_uk_document(root, data) == []


def test_an_extra_use_of_a_repeated_source_id_is_an_invented_provision():
    """The source has two uses of schedule-3-paragraph-b-iii; a third emitted
    use matches one of them text-wise but is not in the source."""
    import copy

    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    assert check_uk_document(root, data) == []
    points = data["annexes"][0]["parts"][0]["items"][0]["sub_points"][1]["sub_points"]
    extra = copy.deepcopy(points[2])
    assert extra["id"] == "schedule-3-paragraph-b-iii"
    extra["id"] = "schedule-3-paragraph-b-iii-dup3"
    points.append(extra)
    problems = check_uk_document(root, data)
    assert any("not reconstructible" in p or "unaccounted for" in p for p in problems), problems


def _order_problems(root, data):
    return [p for p in check_uk_document(root, data) if "schedule" in p and ("source order" in p or "schedule(s)" in p)]



def _parts(data, n=0):
    return data["annexes"][0]["parts"][n]["items"]


def test_schedule_order_check_fails_when_paragraphs_are_reordered():
    """Grouped-then-ungrouped emission (source 1, wrapper, 2 grouped, 3 came
    out 2, 1, ...) passed every id and count check. Only an order check sees it."""
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    assert _order_problems(root, data) == []

    items = _parts(data)
    items.insert(0, items.pop(2))  # the grouped paragraph first, as the old walk did
    assert _order_problems(root, data)


def test_schedule_order_check_sees_a_moved_wrapper():
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    assert _order_problems(root, data) == []
    items = _parts(data)
    items.append(items.pop(1))  # wrapper from between 1 and 2 to after 3
    assert _order_problems(root, data)


def test_schedule_order_check_sees_an_item_moved_across_parts():
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    assert _order_problems(root, data) == []
    _parts(data, 1).insert(0, _parts(data).pop())  # flattened order is unchanged
    assert _order_problems(root, data)


def test_schedule_order_check_sees_a_swap_of_items_sharing_a_source_id(tmp_path):
    xml = uk_fixture_path("schedule-mixed-order").read_text(encoding="utf-8")
    path = tmp_path / "dup.xml"
    path.write_text(
        xml.replace('id="schedule-1-paragraph-3"', 'id="schedule-1-paragraph-1"'), encoding="utf-8"
    )
    from sources.uk.clml import load
    from sources.uk.export import to_json

    root, data = load(path), to_json(path)
    items = _parts(data)
    assert [i["id"] for i in items][0::3] == ["schedule-1-paragraph-1", "schedule-1-paragraph-1-dup2"]
    assert _order_problems(root, data) == []
    items[0], items[3] = items[3], items[0]  # same source id, so the bare ids still read in order
    assert _order_problems(root, data)


def test_schedule_order_check_fails_when_a_schedule_is_missing():
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    data["annexes"].pop()
    assert _order_problems(root, data)


def test_schedule_order_check_sees_an_extra_emitted_part():
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    assert _order_problems(root, data) == []
    data["annexes"][0]["parts"].append(dict(data["annexes"][0]["parts"][-1], items=[]))
    assert _order_problems(root, data)


def test_schedule_order_check_sees_swapped_part_labels():
    root = load_uk_fixture("schedule-mixed-order")
    data = parse_uk_fixture("schedule-mixed-order")
    assert _order_problems(root, data) == []
    first, second = data["annexes"][0]["parts"]
    first["label"], second["label"] = second["label"], first["label"]
    assert _order_problems(root, data)


def _subpoint_problems(root, data):
    return [p for p in check_uk_document(root, data) if "sub-points of" in p]


def _swap_in(points, i, j):
    points[i], points[j] = points[j], points[i]


def test_subpoint_order_check_sees_swaps_at_depth_one_and_deeper():
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    assert _subpoint_problems(root, data) == []
    wrapper = data["annexes"][0]["parts"][0]["items"][0]
    assert len(wrapper["sub_points"]) >= 2
    _swap_in(wrapper["sub_points"], 0, 1)  # depth 1
    assert _subpoint_problems(root, data)
    _swap_in(wrapper["sub_points"], 0, 1)
    assert _subpoint_problems(root, data) == []
    deeper = wrapper["sub_points"][1]["sub_points"]  # depth 2: holds b-iii and its twin
    assert len(deeper) >= 3
    _swap_in(deeper, 0, 1)
    assert _subpoint_problems(root, data)


def test_subpoint_order_check_sees_a_swap_of_a_sub_point_and_its_dup_twin():
    root = load_uk_fixture("schedule-bare-p-wrapper")
    data = parse_uk_fixture("schedule-bare-p-wrapper")
    deeper = data["annexes"][0]["parts"][0]["items"][0]["sub_points"][1]["sub_points"]
    ids = [p["id"] for p in deeper]
    twin = next(i for i, x in enumerate(ids) if x.endswith("-dup2"))
    original = ids.index(ids[twin].removesuffix("-dup2"))
    _swap_in(deeper, original, twin)
    assert _subpoint_problems(root, data)


def test_subpoint_order_check_sees_a_swap_inside_a_schedule_p1():
    root = load_uk_fixture("table-flattened")
    data = parse_uk_fixture("table-flattened")
    assert _subpoint_problems(root, data) == []
    for part in data["annexes"][0]["parts"]:
        for item in part["items"]:
            if len(item["sub_points"]) >= 2:
                _swap_in(item["sub_points"], 0, 1)
                assert _subpoint_problems(root, data)
                return
    raise AssertionError("fixture has no schedule paragraph with two sub-points")
