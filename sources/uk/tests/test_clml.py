"""Structural walking of CLML. Uses small synthetic documents for the shapes
being asserted, plus real fetched documents where available — the synthetic
ones pin exact behaviour, the real ones prove it survives contact."""

import re
import xml.etree.ElementTree as ET

import pytest

from common.schema import Annex
from sources.uk.tests.conftest import (
    REAL_UK_DOCUMENTS,
    UK_FIXTURE_NAMES,
    UK_SCHEDULE_FIXTURES,
    load_uk_fixture,
    load_uk_sweep_input,
)
from sources.uk.clml import (
    UNRESOLVED_CHARACTER_ATTR,
    _normalize_characters,
    document_metadata,
    parse_annexes,
    parse_articles,
    parse_explanatory_notes,
    parse_preliminary,
    unit_noun,
)

NS = "http://www.legislation.gov.uk/namespaces/legislation"


def doc(body_xml, commentaries="<Commentaries/>"):
    return ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1">'
        f"<Secondary><Body>{body_xml}</Body></Secondary>{commentaries}</Legislation>"
    )


def p1group(number, title, inner, uri="http://www.legislation.gov.uk/uksi/2017/752/regulation/"):
    return (
        f"<P1group><Title>{title}</Title>"
        f'<P1 DocumentURI="{uri}{number}" id="regulation-{number}">'
        f"<Pnumber>{number}</Pnumber><P1para>{inner}</P1para></P1></P1group>"
    )


def test_unit_noun_is_read_from_the_nodes_own_uri():
    """Per-node, not per-document: FSMA is an Act whose schedules contain
    nodes under /regulation/."""
    section = ET.fromstring(
        f'<P1 xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/ukpga/2000/8/section/21"/>'
    )
    regulation = ET.fromstring(
        f'<P1 xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2017/752/regulation/71"/>'
    )
    assert unit_noun(section) == "section"
    assert unit_noun(regulation) == "regulation"


def test_parses_a_simple_provision():
    root = doc(p1group("71", "Limits on use", "<Text>The payer may agree limits.</Text>"))
    articles = parse_articles(root)
    assert len(articles) == 1
    article = articles[0]
    assert article.number == "71"
    assert article.ordinal == 1
    assert article.id == "regulation-71"
    assert article.title == "Limits on use"
    assert article.label == "regulation 71"
    assert len(article.paragraphs) == 1
    assert article.paragraphs[0].text == "The payer may agree limits."


def test_numbered_subsections_become_paragraphs():
    inner = (
        '<P2 id="regulation-71-1"><Pnumber>1</Pnumber><P2para><Text>First.</Text></P2para></P2>'
        '<P2 id="regulation-71-2"><Pnumber>2</Pnumber><P2para><Text>Second.</Text></P2para></P2>'
    )
    root = doc(p1group("71", "T", inner))
    paragraphs = parse_articles(root)[0].paragraphs
    assert [p.number for p in paragraphs] == ["1", "2"]
    assert [p.label for p in paragraphs] == ["regulation 71(1)", "regulation 71(2)"]
    assert [p.ordinal for p in paragraphs] == [1, 2]


def test_lettered_points_nest_under_a_paragraph():
    inner = (
        '<P2 id="regulation-71-2"><Pnumber>2</Pnumber><P2para>'
        "<Text>A contract may provide for—</Text>"
        '<P3 id="regulation-71-2-a"><Pnumber>a</Pnumber><P3para><Text>security;</Text></P3para></P3>'
        '<P3 id="regulation-71-2-b"><Pnumber>b</Pnumber><P3para><Text>fraud.</Text></P3para></P3>'
        "</P2para></P2>"
    )
    root = doc(p1group("71", "T", inner))
    paragraph = parse_articles(root)[0].paragraphs[0]
    assert paragraph.text == "A contract may provide for—"
    assert [pt.key for pt in paragraph.points] == ["a", "b"]
    assert paragraph.points[0].label == "regulation 71(2)(a)"
    assert paragraph.points[0].text == "security;"


def test_roman_sub_points_nest_three_deep():
    inner = (
        '<P2 id="r-1"><Pnumber>1</Pnumber><P2para><Text>lead</Text>'
        '<P3 id="r-1-a"><Pnumber>a</Pnumber><P3para><Text>alpha—</Text>'
        '<P4 id="r-1-a-i"><Pnumber>i</Pnumber><P4para><Text>one;</Text></P4para></P4>'
        '<P4 id="r-1-a-ii"><Pnumber>ii</Pnumber><P4para><Text>two.</Text></P4para></P4>'
        "</P3para></P3></P2para></P2>"
    )
    root = doc(p1group("5", "T", inner))
    point = parse_articles(root)[0].paragraphs[0].points[0]
    assert [sp.key for sp in point.sub_points] == ["i", "ii"]
    assert point.sub_points[0].label == "regulation 5(1)(a)(i)"


def test_trap_level_skipping_points_directly_under_p1para():
    """A provision with no numbered subsections puts P3 straight under
    P1para. Assuming P2 must come first drops every one of these."""
    inner = (
        "<Text>The following do not constitute payment services—</Text>"
        '<P3 id="r-2-a"><Pnumber>a</Pnumber><P3para><Text>cash;</Text></P3para></P3>'
        '<P3 id="r-2-b"><Pnumber>b</Pnumber><P3para><Text>cheques.</Text></P3para></P3>'
    )
    root = doc(p1group("2", "T", inner))
    article = parse_articles(root)[0]
    assert len(article.paragraphs) == 1
    paragraph = article.paragraphs[0]
    assert paragraph.text == "The following do not constitute payment services—"
    assert [pt.key for pt in paragraph.points] == ["a", "b"]
    assert paragraph.label == "regulation 2"


def test_trap_amendment_inserted_numbers_survive():
    """<Pnumber><Addition>23A</Addition></Pnumber> — .text is empty here."""
    root = doc(
        '<P1group><Title>Inserted</Title>'
        '<P1 DocumentURI="http://www.legislation.gov.uk/uksi/2017/752/regulation/23A" id="regulation-23A">'
        '<Pnumber><Addition ChangeId="c">23A</Addition></Pnumber>'
        "<P1para><Text>Inserted text.</Text></P1para></P1></P1group>"
    )
    article = parse_articles(root)[0]
    assert article.number == "23A"
    assert article.label == "regulation 23A"


def test_trailing_text_after_a_point_list_is_not_glued_to_the_lead():
    inner = (
        '<P2 id="r-1"><Pnumber>1</Pnumber><P2para>'
        "<Text>Before acting the provider must—</Text>"
        '<P3 id="r-1-a"><Pnumber>a</Pnumber><P3para><Text>notify;</Text></P3para></P3>'
        "<Text>This does not apply in an emergency.</Text>"
        "</P2para></P2>"
    )
    root = doc(p1group("5", "T", inner))
    paragraph = parse_articles(root)[0].paragraphs[0]
    assert paragraph.text == "Before acting the provider must—"
    assert paragraph.trailing_text == "This does not apply in an emergency."


def test_amendments_attach_to_the_provision():
    commentaries = (
        '<Commentaries><Commentary id="key-abc">'
        "<Para><Text>Words substituted (31.12.2020) by S.I. 2018/1201.</Text></Para>"
        "</Commentary></Commentaries>"
    )
    inner = (
        '<P2 id="r-1"><Pnumber>1</Pnumber><P2para>'
        '<Text>acting for an <Substitution CommentaryRef="key-abc">authorised institution</Substitution> here.</Text>'
        "</P2para></P2>"
    )
    root = doc(p1group("5", "T", inner), commentaries)
    paragraph = parse_articles(root)[0].paragraphs[0]
    assert paragraph.text == "acting for an authorised institution here."
    assert len(paragraph.amendments) == 1
    assert paragraph.amendments[0].note.startswith("Words substituted")


def test_parts_and_chapters_do_not_break_the_walk():
    """Structural grouping is context, not a node — provisions must still be
    found however deeply they are wrapped."""
    inner = "<Text>x</Text>"
    root = doc(
        f'<Part id="part-1"><Number>PART 1</Number><Title>P</Title>'
        f'<Chapter id="chapter-1"><Number>CHAPTER 1</Number><Title>C</Title>'
        f"<Pblock><Title>Heading</Title>{p1group('9', 'T', inner)}</Pblock>"
        f"</Chapter></Part>"
    )
    articles = parse_articles(root)
    assert len(articles) == 1
    assert articles[0].number == "9"


def test_block_amendment_quoted_provisions_are_never_treated_as_this_instruments():
    """CLML wraps text that amends ANOTHER instrument in <BlockAmendment>,
    and the quoted provisions inside are full P1/P2/P3 elements — but they
    lack an `id` attribute (every real provision of this instrument carries
    one). Emitting these would attribute another instrument's law to this
    one, so the walker must never descend into a BlockAmendment looking for
    provisions."""
    inner = (
        "<Text>for regulation 3 there were substituted—</Text>"
        '<BlockAmendment><P1 DocumentURI="http://www.legislation.gov.uk/uksi/2017/752/regulation/3">'
        "<Pnumber>3</Pnumber><P1para><Text>Quoted substituted text.</Text></P1para></P1>"
        "</BlockAmendment>"
    )
    root = doc(p1group("2", "T", inner))
    articles = parse_articles(root)
    assert len(articles) == 1
    assert articles[0].number == "2"
    assert all(a.id for a in articles)


# --- real document checks -------------------------------------------------

def real_uk_doc(filename):
    from common.paths import SOURCE_DIR

    path = SOURCE_DIR / "uk" / filename
    if not path.exists():
        pytest.skip(f"{path} not fetched — run sources.uk.fetch first")
    from sources.uk.clml import load

    return load(path)


def real_psr():
    return real_uk_doc("uksi-2017-752.xml")


def real_mlr():
    return real_uk_doc("uksi-2017-692.xml")


def real_dpa():
    return real_uk_doc("ukpga-2018-12.xml")


def test_real_psr_metadata():
    meta = document_metadata(load_uk_fixture("p1-p2-p3-nesting"))
    assert meta["jurisdiction"] == "UK"
    assert meta["id"] == "uksi/2017/752"
    assert meta["title"] == "The Payment Services Regulations 2017"
    assert meta["type"] == "secondary"
    assert meta["extent"] == "E+W+S+N.I."
    assert meta["made"] == "18th July 2017"


def test_real_psr_no_block_amendment_provisions_leak_into_the_body():
    """All 19 of the PSRs' BlockAmendment-quoted P1s live in Schedules, so
    walking Body happens to dodge them — but every provision this walker
    does emit must carry an id regardless, proving that's deliberate."""
    root = load_uk_fixture("block-amendment-quoted")
    articles = parse_articles(root)
    assert all(a.id for a in articles)


def test_real_psr_quoted_provision_numbers_are_not_glued_to_body_text():
    """Regression: a BlockAmendment can wrap a FULL QUOTED provision (not
    just prose), and naively flattening its text glues the quoted
    provision's own Pnumber onto the following words with no separator.
    Confirmed corrupted output before the fix: regulation 15(d)/(e) and
    19(d)/(e) read "...substituted— ethe person does not meet..." — the
    leading "e"/"a" is the quoted provision's Pnumber, not part of the
    word "the"."""
    root = load_uk_fixture("block-amendment-quoted")
    articles = parse_articles(root)

    def all_text(article):
        for paragraph in article.paragraphs:
            yield paragraph.text
            yield paragraph.trailing_text
            for point in paragraph.points:
                yield from _point_text(point)

    def _point_text(point):
        yield point.text
        yield point.trailing_text
        for sub in point.sub_points:
            yield from _point_text(sub)

    blob = " ".join(text for article in articles for text in all_text(article) if text)
    assert "ethe person" not in blob
    assert "athe person" not in blob

    reg15 = next(a for a in articles if a.number == "15")
    point_d = next(pt for p in reg15.paragraphs for pt in p.points if pt.key == "d")
    assert "(e) the person does not meet" in point_d.text


def test_real_psr_preliminary_and_notes():
    assert "Payment Services Regulations 2017" in parse_preliminary(
        load_uk_fixture("p1-p2-p3-nesting")
    )
    assert len(parse_explanatory_notes(load_uk_fixture("explanatory-notes"))) > 0


# --- schedules -> annexes --------------------------------------------------

def schedule_doc(schedules_xml):
    return ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body/><Schedules>{schedules_xml}'
        "</Schedules></Secondary><Commentaries/></Legislation>"
    )


def test_schedule_becomes_an_annex_with_arabic_numbering():
    """UK has 'Schedule 1', not 'Schedule I' — roman must be None."""
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>Payment Services</Title></TitleBlock>"
        "<Reference>Regulation 2(1)</Reference>"
        '<ScheduleBody><P1 id="schedule-1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>The following are payment services.</Text></P1para></P1>"
        "</ScheduleBody></Schedule>"
    )
    annexes = parse_annexes(root)
    assert len(annexes) == 1
    annex = annexes[0]
    assert isinstance(annex, Annex)
    assert annex.roman is None
    assert annex.number == "1"
    assert annex.id == "schedule-1"
    assert annex.title == "Payment Services"
    assert annex.label == "Schedule 1"


def test_plain_schedule_number_is_a_string_not_an_int():
    """"Schedule 5" -> number "5", not the int 5 — Annex.number is a string
    across the board, matching Article.number/Paragraph.number."""
    root = schedule_doc(
        '<Schedule id="schedule-5"><Number>SCHEDULE 5</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock>"
        '<ScheduleBody><P1 id="schedule-5-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>x</Text></P1para></P1></ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    assert annex.number == "5"
    assert not isinstance(annex.number, int)


def test_schedule_number_keeps_amendment_inserted_letter_suffix():
    """"Schedule 1A" must not collide with "Schedule 1" — the digit-only
    regex used to keep just the leading digits, losing the "A" (real:
    Companies Act 2006 schedule-1A)."""
    root = schedule_doc(
        '<Schedule id="schedule-1A"><Number>SCHEDULE 1A</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock>"
        '<ScheduleBody><P1 id="schedule-1A-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>x</Text></P1para></P1></ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    assert annex.number == "1A"
    assert annex.label == "Schedule 1A"


def test_schedule_number_keeps_amendment_inserted_letter_prefix():
    """"Schedule A1" must not collide with "Schedule 1" — the digit-only
    regex used to skip the leading letter entirely and match just the "1"
    (real: Data Protection Act 2018 schedule-A1, confirmed colliding with
    the genuine Schedule 1 in the same document)."""
    root = schedule_doc(
        '<Schedule id="schedule-A1"><Number>SCHEDULE A1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock>"
        '<ScheduleBody><P1 id="schedule-A1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>x</Text></P1para></P1></ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    assert annex.number == "A1"
    assert annex.label == "Schedule A1"


def test_real_dpa_2018_schedule_a1_does_not_collide_with_schedule_1():
    """Regression: Data Protection Act 2018 (ukpga/2018/12)
    has both a "Schedule A1" and a genuine "Schedule 1" — before the fix
    both parsed to number 1, so a consumer keying on number couldn't tell
    them apart. Fetch first: .venv/bin/python -m sources.uk.fetch ukpga/2018/12
    (or scripts/ingest_uk_cli.py ukpga/2018/12, which fetches then parses)."""
    from common.paths import SOURCE_DIR

    path = SOURCE_DIR / "uk" / "ukpga-2018-12.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched — run sources.uk.fetch first")
    from sources.uk.clml import load

    root = load(path)
    annexes = parse_annexes(root)
    schedule_1 = [a for a in annexes if a.label == "Schedule 1"]
    schedule_a1 = [a for a in annexes if a.label == "Schedule A1"]
    assert len(schedule_1) == 1
    assert len(schedule_a1) == 1
    assert schedule_1[0].number == "1"
    assert schedule_a1[0].number == "A1"
    assert schedule_1[0].number != schedule_a1[0].number


def test_trap_schedule_paragraphs_have_no_p1group_wrapper():
    """In the body, P1 always sits inside P1group. In schedules it does not.
    A walker that requires P1group drops every schedule silently."""
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock>"
        '<ScheduleBody><P1 id="schedule-1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>First.</Text></P1para></P1>"
        '<P1 id="schedule-1-paragraph-2"><Pnumber>2</Pnumber>'
        "<P1para><Text>Second.</Text></P1para></P1>"
        "</ScheduleBody></Schedule>"
    )
    items = parse_annexes(root)[0].parts[0].items
    assert [i.key for i in items] == ["1", "2"]
    assert items[0].label == "Schedule 1, paragraph 1"


def test_schedule_parts_become_annex_parts():
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        '<Part id="schedule-1-part-1"><Number><Strong>PART 1</Strong></Number>'
        "<Title>Payment services</Title>"
        '<P1 id="schedule-1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>Included.</Text></P1para></P1></Part>"
        '<Part id="schedule-1-part-2"><Number><Strong>PART 2</Strong></Number>'
        "<Title>Exclusions</Title>"
        '<P1 id="schedule-1-paragraph-2"><Pnumber>2</Pnumber>'
        "<P1para><Text>Excluded.</Text></P1para></P1></Part>"
        "</ScheduleBody></Schedule>"
    )
    parts = parse_annexes(root)[0].parts
    assert [p.title for p in parts] == ["Payment services", "Exclusions"]
    assert parts[1].label == "Schedule 1, Part 2"
    assert parts[1].items[0].label == "Schedule 1, Part 2, paragraph 2"


def test_bare_p_inside_psubblock_in_a_schedule_is_kept():
    """A bare <P> wrapper under <PsubBlock> (FPO 2005 schedules) must be walked
    like one under Pblock, not silently dropped."""
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        "<PsubBlock><Title>Sub heading</Title>"
        '<P id="s-1-p-1"><Text>Lead-in—</Text>'
        '<P2 id="s-1-p-1-1"><Pnumber>1</Pnumber><P2para><Text>kept.</Text></P2para></P2>'
        "</P></PsubBlock></ScheduleBody></Schedule>"
    )
    items = parse_annexes(root)[0].parts[0].items
    assert [i.text for i in items] == ["Lead-in—"]
    assert [sp.key for sp in items[0].sub_points] == ["1"]


def test_schedule_paragraph_nesting_is_preserved():
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        '<P1 id="s-1-p-1"><Pnumber>1</Pnumber><P1para><Text>Lead—</Text>'
        '<P3 id="s-1-p-1-a"><Pnumber>a</Pnumber><P3para><Text>alpha;</Text></P3para></P3>'
        '<P3 id="s-1-p-1-b"><Pnumber>b</Pnumber><P3para><Text>beta.</Text></P3para></P3>'
        "</P1para></P1></ScheduleBody></Schedule>"
    )
    item = parse_annexes(root)[0].parts[0].items[0]
    assert item.text == "Lead—"
    assert [sp.key for sp in item.sub_points] == ["a", "b"]
    assert item.sub_points[0].label == "Schedule 1, paragraph 1(a)"


def test_real_psr_has_ten_schedules():
    annexes = parse_annexes(real_psr())
    assert len(annexes) == 10
    assert annexes[0].title == "Payment Services"
    assert all(a.roman is None for a in annexes)


def test_trap_block_amendment_quoted_paragraph_is_not_an_annex_item():
    """A schedule paragraph can itself quote text amending ANOTHER
    instrument inside a <BlockAmendment> — the quoted P1 inside it has no
    id (confirmed real: all 19 of the PSRs' schedule BlockAmendment-quoted
    P1s are id-less). Emitting it as this schedule's own paragraph would
    attribute another instrument's law to this one."""
    root = schedule_doc(
        '<Schedule id="schedule-6"><Number>SCHEDULE 6</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        '<P1 id="schedule-6-paragraph-1"><Pnumber>1</Pnumber><P1para>'
        "<Text>For section 3 there is substituted—</Text>"
        '<BlockAmendment><P1 DocumentURI="http://www.legislation.gov.uk/x/3">'
        "<Pnumber>3</Pnumber><P1para><Text>Quoted substituted text.</Text></P1para></P1>"
        "</BlockAmendment></P1para></P1>"
        "</ScheduleBody></Schedule>"
    )
    items = parse_annexes(root)[0].parts[0].items
    assert [i.key for i in items] == ["1"]
    assert all(i.id for i in items)


def test_real_psr_no_block_amendment_provisions_leak_into_schedules():
    """Same guard, proven against the real PSRs: 115 P1 elements sit inside
    the 10 real schedules, 19 of them quoted inside a BlockAmendment and
    id-less — only the ~96 real paragraphs should surface as annex items."""
    annexes = parse_annexes(real_psr())
    items = [item for annex in annexes for part in annex.parts for item in part.items]
    assert all(item.id for item in items)
    assert len(items) < 115


def test_trap_block_amendment_quoted_schedule_is_not_an_annex():
    """A schedule paragraph can quote a WHOLE <Schedule> substituting one for
    another instrument (real: DPA 2018 schedule-19-paragraph-406, quoting a
    substitution Schedule 2 for a different Act's regulations) inside a
    <BlockAmendment>. The quoted Schedule has no id (unlike a real top-level
    schedule's, derived from DocumentURI) and must not surface as a second
    top-level annex duplicating a genuine schedule's number."""
    root = schedule_doc(
        '<Schedule id="schedule-2"><Number>SCHEDULE 2</Number>'
        "<TitleBlock><Title>Real Schedule 2</Title></TitleBlock><ScheduleBody>"
        '<P1 id="schedule-2-paragraph-1"><Pnumber>1</Pnumber><P1para>'
        "<Text>Real content.</Text></P1para></P1>"
        "</ScheduleBody></Schedule>"
        '<Schedule id="schedule-19"><Number>SCHEDULE 19</Number>'
        "<TitleBlock><Title>Transitional Provision</Title></TitleBlock><ScheduleBody>"
        '<P1 id="schedule-19-paragraph-406"><Pnumber>406</Pnumber><P1para>'
        "<Text>For Schedule 2 there is substituted—</Text>"
        "<BlockAmendment>"
        '<Schedule><Number>SCHEDULE 2</Number>'
        "<TitleBlock><Title>Quoted Schedule 2</Title></TitleBlock><ScheduleBody>"
        "<P1><Pnumber>1</Pnumber><P1para><Text>Quoted substituted text.</Text>"
        "</P1para></P1></ScheduleBody></Schedule>"
        "</BlockAmendment></P1para></P1>"
        "</ScheduleBody></Schedule>"
    )
    annexes = parse_annexes(root)
    assert len(annexes) == 2
    assert all(a.id for a in annexes)
    assert [a.label for a in annexes] == ["Schedule 2", "Schedule 19"]


def test_real_dpa_has_23_schedules_no_blockamendment_phantom():
    """Regression: DPA 2018 schedule-19-paragraph-406 quotes a
    substitution Schedule 2 for a different Act inside a <BlockAmendment>.
    Before the fix this leaked out as a 24th, id-less annex duplicating the
    real Schedule 2's label. The real document has 23 schedules (A1, 1-21,
    12A)."""
    annexes = parse_annexes(real_dpa())
    assert len(annexes) == 23
    assert all(a.id for a in annexes)
    labels = [a.label for a in annexes]
    assert labels.count("Schedule 2") == 1


def test_schedule_body_tabular_with_no_paragraphs_becomes_a_data_table():
    """A schedule can be nothing but a literal table (real: PSRs schedule-9,
    'Revocations') — no P1 at all, so _schedule_items finds no items. That
    content must not vanish; it belongs on Annex.data_table."""
    root = schedule_doc(
        '<Schedule id="schedule-9"><Number>SCHEDULE 9</Number>'
        "<TitleBlock><Title>Revocations</Title></TitleBlock><ScheduleBody>"
        '<Tabular><table xmlns="http://www.w3.org/1999/xhtml"><tbody>'
        "<tr><th>Instrument revoked</th><th>Extent of revocation</th></tr>"
        "<tr><td>The 2009 Regulations</td><td>All of them</td></tr>"
        "</tbody></table></Tabular>"
        "</ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    assert annex.parts[0].items == []
    assert annex.data_table == [
        ["Instrument revoked", "Extent of revocation"],
        ["The 2009 Regulations", "All of them"],
    ]


def test_real_psr_schedule_9_revocations_table_is_not_dropped():
    """Real-document proof: Schedule 9 has zero paragraphs (it's a bare
    table), so it must carry a data_table instead — and no schedule in the
    real PSRs should come out with neither items nor a data_table, which
    would mean its content vanished silently."""
    annexes = parse_annexes(load_uk_fixture("table-flattened"))
    schedule_9 = next(a for a in annexes if a.label == "Schedule 9")
    assert schedule_9.data_table
    assert any("Extent of revocation" in " ".join(row) for row in schedule_9.data_table)

    for annex in annexes:
        total_items = sum(len(part.items) for part in annex.parts)
        assert total_items > 0 or annex.data_table, (
            f"{annex.label} has neither items nor a data_table — content lost"
        )


def test_tabular_sibling_of_para_container_lands_in_trailing_text():
    """A <Tabular> can sit as a SIBLING of P2para rather than nested inside
    it — invisible to lead_and_trailing_text, which only ever looks inside
    the para container. Real: PSRs schedule-3-paragraph-2-2. No schema
    field was added for this (see report); it folds into trailing_text,
    with cell text pipe-separated so it isn't glued."""
    inner = (
        '<P2 id="r-1"><Pnumber>1</Pnumber><P2para><Text>lead text.</Text></P2para>'
        '<Tabular><table xmlns="http://www.w3.org/1999/xhtml"><tbody>'
        "<tr><th>Payment services</th><th>Initial capital (euros)</th></tr>"
        "<tr><td>Money remittance</td><td>20,000</td></tr>"
        "</tbody></table></Tabular></P2>"
    )
    root = doc(p1group("5", "T", inner))
    paragraph = parse_articles(root)[0].paragraphs[0]
    assert paragraph.text == "lead text."
    assert "Payment services | Initial capital (euros)" in paragraph.trailing_text
    assert "Money remittance | 20,000" in paragraph.trailing_text
    assert "servicesInitial" not in paragraph.trailing_text


def test_real_psr_schedule_3_capital_table_is_not_dropped():
    """Real-document proof: schedule-3-paragraph-2-2's Tabular sibling of
    its P2para (the initial-capital-requirements table) must survive, and
    the whole document must be free of the cell-gluing signature."""
    root = load_uk_fixture("table-flattened")
    annexes = parse_annexes(root)
    sched3 = next(a for a in annexes if a.label == "Schedule 3")
    item = next(
        item
        for part in sched3.parts
        for item in part.items
        if item.id == "schedule-3-paragraph-2"
    )
    combined = " ".join(
        sp.text + " " + sp.trailing_text for sp in item.sub_points
    )
    assert "20,000" in combined
    assert "money remittance" in combined

    import json
    from dataclasses import asdict

    articles = parse_articles(root)
    blob = json.dumps([asdict(a) for a in articles] + [asdict(a) for a in annexes])
    assert "servicesInitial" not in blob


def test_stray_child_of_a_container_survives_as_prose():
    """General rule, not a Tabular special case: ANY direct-or-structurally
    -nested child of a schedule container that is neither a provision nor a
    known structural element must have its text preserved. A bare <P>
    wrapping a list (no Tabular in sight) is the real MLR Schedule 1 shape."""
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>Professional Bodies</Title></TitleBlock>"
        "<ScheduleBody><P><OrderedList>"
        "<ListItem><Para><Text>Alpha Body</Text></Para></ListItem>"
        "<ListItem><Para><Text>Beta Body</Text></Para></ListItem>"
        "</OrderedList></P></ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    assert annex.parts[0].items == []
    assert annex.data_table is None
    assert "Alpha Body" in annex.parts[0].trailing_text
    assert "Beta Body" in annex.parts[0].trailing_text
    assert "Alpha BodyBeta Body" not in annex.parts[0].trailing_text


def test_real_mlr_schedule_1_professional_bodies_is_not_dropped():
    """Real-document proof: MLR Schedule 1 is a bare <P><OrderedList> with
    no provision markup at all — the schedule's ENTIRE content is the list
    of professional bodies the Regulations apply to."""
    annexes = parse_annexes(load_uk_fixture("schedule"))
    schedule_1 = next(a for a in annexes if a.label == "Schedule 1")
    combined = " ".join(p.trailing_text for p in schedule_1.parts)
    assert "Association of Accounting Technicians" in combined
    assert "Chartered Institute of Legal Executives" in combined

    import json
    from dataclasses import asdict

    root = load_uk_fixture("schedule")
    articles = parse_articles(root)
    annexes = parse_annexes(root)
    blob = json.dumps([asdict(a) for a in articles] + [asdict(a) for a in annexes])
    assert "TechniciansAssociation" not in blob


def test_stray_sibling_of_real_parts_is_not_dropped():
    """A stray direct child of ScheduleBody can sit ALONGSIDE real Part
    elements, not inside one — invisible to the per-Part scan, which only
    ever looks inside each `part`. Deliberately the shape the old
    total_items>0-based sweep could NOT catch: the real Part already has an
    item, so that check passes right past the sibling content vanishing.
    Not exercised by any cached document — fixed anyway (round 4)."""
    root = schedule_doc(
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        '<Part id="schedule-1-part-1"><Number><Strong>PART 1</Strong></Number>'
        "<Title>Real part</Title>"
        '<P1 id="schedule-1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>Real item.</Text></P1para></P1></Part>"
        "<P><OrderedList><ListItem><Para><Text>Stray sibling content.</Text>"
        "</Para></ListItem></OrderedList></P>"
        "</ScheduleBody></Schedule>"
    )
    annex = parse_annexes(root)[0]
    total_items = sum(len(part.items) for part in annex.parts)
    assert total_items == 1  # the real Part's item — non-zero either way
    combined_trailing = " ".join(part.trailing_text for part in annex.parts)
    assert "Stray sibling content." in combined_trailing


def _point_text_length(point):
    total = len(point.text) + len(point.trailing_text)
    return total + sum(_point_text_length(sp) for sp in point.sub_points)


def _annex_output_text_length(annex):
    total = sum(
        len(part.trailing_text) + sum(_point_text_length(item) for item in part.items)
        for part in annex.parts
    )
    if annex.data_table:
        total += sum(len(cell) for row in annex.data_table for cell in row)
    return total


@pytest.mark.parametrize("filename", UK_SCHEDULE_FIXTURES + REAL_UK_DOCUMENTS)
def test_real_documents_schedule_output_has_text_whenever_source_does(filename):
    """Runs over both the committed schedule fixtures and the three full
    cached instruments (skipped when source_documents/uk/ is absent).

    The property that actually matters, not a total_items>0 proxy for
    it: if a schedule's <ScheduleBody> has any text in the source at all,
    the parsed Annex must have some text too. A schedule whose ScheduleBody
    is genuinely empty (e.g. fully repealed, no placeholder text either) is
    a legitimate zero-text case and must NOT be flagged."""
    root = load_uk_sweep_input(filename)
    annexes_by_id = {annex.id: annex for annex in parse_annexes(root)}
    for schedule in root.iter(f"{{{NS}}}Schedule"):
        body = schedule.find(f"{{{NS}}}ScheduleBody")
        source_text = "".join(body.itertext()).strip() if body is not None else ""
        if not source_text:
            continue
        annex = annexes_by_id[schedule.get("id")]
        assert _annex_output_text_length(annex) > 0, (
            f"{filename} {annex.label}: ScheduleBody has "
            f"{len(source_text)} source characters but the parsed output "
            "has none — content lost"
        )



def test_non_breaking_space_character_is_preserved_as_a_normalized_space():
    """<Character Name="NonBreakingSpace"/> carries no text of its own —
    itertext() silently contributes nothing for it, gluing "PART" onto "1"
    ("Part1", real: EMR Schedule 2A). _normalize_characters must fill in an
    actual space so a Part's label reads "Part 1", not "Part1" nor a
    literal U+00A0 left embedded in the string.
    """
    root = schedule_doc(
        '<Schedule id="schedule-2A"><Number>SCHEDULE 2A</Number>'
        "<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>"
        '<Part id="schedule-2A-part-1">'
        '<Number>PART<Character Name="NonBreakingSpace"/>1</Number>'
        "<Title>P</Title>"
        '<P1 id="schedule-2A-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>Item.</Text></P1para></P1></Part>"
        "</ScheduleBody></Schedule>"
    )
    _normalize_characters(root)
    part = parse_annexes(root)[0].parts[0]
    assert part.label == "Schedule 2A, Part 1"
    assert "\u00a0" not in part.label


def test_explicit_map_character_name_that_is_not_a_literal_unicode_name():
    """"NonBreakingHyphen" fails unicodedata.lookup() on its CamelCase-split
    form ("NON BREAKING HYPHEN" is not a real Unicode name \u2014 the real name
    is "NON-BREAKING HYPHEN") so it must come from the explicit map, not
    the fallback resolver."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1"><Secondary><Body>'
        '<Character Name="NonBreakingHyphen"/></Body></Secondary>'
        "<Commentaries/></Legislation>"
    )
    _normalize_characters(root)
    char = root.find(f".//{{{NS}}}Character")
    assert char.text == "\u2011"  # NON-BREAKING HYPHEN
    assert char.get(UNRESOLVED_CHARACTER_ATTR) is None


def test_unicodedata_derived_character_name():
    """"EnSpace" is not in the explicit map \u2014 it must resolve via
    unicodedata.lookup() on the CamelCase-split form ("EN SPACE")."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1"><Secondary><Body>'
        '<Character Name="EnSpace"/></Body></Secondary><Commentaries/></Legislation>'
    )
    _normalize_characters(root)
    char = root.find(f".//{{{NS}}}Character")
    assert char.text == "\u2002"  # EN SPACE
    assert char.get(UNRESOLVED_CHARACTER_ATTR) is None


def test_unresolvable_character_name_substitutes_space_and_is_surfaced():
    """A Name that resolves via neither path must not abort the parse \u2014 a
    single space is substituted, and the element is tagged so
    sources.uk.invariants.check_uk_document can surface the occurrence rather
    than swallow it silently."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}" NumberOfProvisions="1"><Secondary><Body>'
        '<Character Name="TotallyMadeUpGlyph"/></Body></Secondary>'
        "<Commentaries/></Legislation>"
    )
    _normalize_characters(root)
    char = root.find(f".//{{{NS}}}Character")
    assert char.text == " "
    assert char.get(UNRESOLVED_CHARACTER_ATTR) == "TotallyMadeUpGlyph"


def _all_leaf_texts(articles, annexes):
    """Every text/trailing_text string in a parsed document — the field
    scope the separator/gluing sweep below checks, deliberately excluding
    label/title (which legitimately contain "(n)"-shaped citations with no
    preceding space, e.g. "regulation 51B(2)")."""

    def from_point(point):
        yield point.text
        yield point.trailing_text
        for sub in point.sub_points:
            yield from from_point(sub)

    def from_paragraph(paragraph):
        yield paragraph.text
        yield paragraph.trailing_text
        for point in paragraph.points:
            yield from from_point(point)

    for article in articles:
        for paragraph in article.paragraphs:
            yield from from_paragraph(paragraph)
    for annex in annexes:
        for part in annex.parts:
            yield part.trailing_text
            for item in part.items:
                yield from from_point(item)


_GLUED_MARKER_RE = re.compile(r"[a-z;,](\([a-z0-9]{1,4}\))")


@pytest.mark.parametrize("filename", UK_FIXTURE_NAMES + REAL_UK_DOCUMENTS)
def test_real_documents_have_no_separator_gluing_artifacts(filename):
    """The sweep that would have caught the whole round-5 bug family: zero
    doubled separators (";;"), zero dropped-NonBreakingSpace ("Part1"/
    "Part2"), and zero inserted "(n)" marker glued onto a preceding word
    with no space.

    Runs over both the committed fixture slices (always present) and the
    three full cached instruments (skipped when source_documents/uk/ is
    absent). The fixtures keep this green offline; only the full documents
    can catch a gluing defect that needs document scale to appear, so they
    are covered as well rather than instead.

    Does NOT assert zero for "; or;"/"; and;": every occurrence across all
    three cached documents was individually traced to genuine source text
    — either a single <Addition>/<Substitution> text node whose own raw
    characters already read "...; or;" (e.g. PSR schedule-6-paragraph-13,
    a <ListItem> ending "...administration; or;" verbatim in the source
    XML), or a quoted clause legitimately ending in the connector "or"/
    "and" with an <AppendText> then supplying the clause's own closing
    ";" (e.g. "...175; or</Text>...<AppendText>;</AppendText>" — the
    quoted text's connector and the appended terminator, not a doubled
    separator). Neither shape is something a rendering fix can "correct"
    without deleting a real character from the legal text, so this is
    recorded as a known, source-verbatim residual rather than papered
    over with a false zero-assertion.
    """
    root = load_uk_sweep_input(filename)
    articles = parse_articles(root)
    annexes = parse_annexes(root)
    texts = list(_all_leaf_texts(articles, annexes))

    doubled = [t for t in texts if ";;" in t]
    assert not doubled, f"{filename}: doubled separator ';;' in {doubled[:3]}"

    part_glued = [t for t in texts if re.search(r"Part\d", t)]
    assert not part_glued, f"{filename}: dropped NonBreakingSpace in {part_glued[:3]}"

    marker_glued = [t for t in texts if _GLUED_MARKER_RE.search(t)]
    assert not marker_glued, f"{filename}: marker with no preceding space in {marker_glued[:3]}"


def test_body_level_commentary_ref_is_skipped_not_raised():
    """Regression: a <CommentaryRef> sitting directly in a Part
    (a footnote-style amendment-annotation pointer, no text by design) must
    not trip the Body stray-content guard — it can never lose content."""
    root = doc(
        "<Part>"
        + p1group("1", "First", "<Text>First section.</Text>")
        + '<CommentaryRef Ref="key-abc"/>'
        + "</Part>"
    )
    articles = parse_articles(root)
    assert len(articles) == 1
    assert articles[0].trailing_text == ""


def test_body_level_stray_prose_is_captured_on_the_preceding_article():
    """Regression: a bare <P> sitting directly in a Part
    alongside real P1s (FSMA 2000's repealed-section ". . ." placeholder)
    must be captured, not dropped and not fatal to the whole parse."""
    root = doc(
        "<Part>"
        + p1group("1", "First", "<Text>First section.</Text>")
        + "<P><Text>. . . . . . . . .</Text></P>"
        + "</Part>"
        + p1group("2", "Second", "<Text>Second section.</Text>")
    )
    articles = parse_articles(root)
    assert len(articles) == 2
    assert articles[0].trailing_text == ". . . . . . . . ."
    assert articles[1].trailing_text == ""


def test_fsma_loads_despite_an_unmapped_character_name():
    """Regression for GH #8: FSMA (ukpga/2000/8) carries a single
    <Character Name="EnSpace"/> alongside its NonBreakingSpace occurrences.
    Before this fix, one unmapped Name raised NotImplementedError and
    aborted parsing the entire 19.9 MB Act before any structural walking
    began. Skips cleanly if the document hasn't been fetched."""
    root = real_uk_doc("ukpga-2000-8.xml")
    assert root.tag.endswith("Legislation")


def test_fsma_body_parses_despite_792_stray_commentary_refs():
    """Regression: FSMA's Body has 792 stray <CommentaryRef>
    footnote markers (0 chars each) and one genuine stray <P> (a repealed
    section's ". . ." placeholder). Before this fix, the guard raised
    NotImplementedError on the CommentaryRefs alone, blocking the whole
    document. Skips cleanly if the document hasn't been fetched."""
    root = real_uk_doc("ukpga-2000-8.xml")
    articles = parse_articles(root)
    assert len(articles) > 1000
    captured = [a for a in articles if a.trailing_text]
    assert len(captured) == 1
    assert captured[0].trailing_text.strip(". ") == ""


def test_stray_point_id_is_rederived_with_its_paragraph_level():
    """Regression: MLR 2017 reg 40 — the source gives the amendment-inserted
    (c)/(d) sitting beside P2 "(2)" the ids "regulation-40-c"/"-d", with no
    paragraph level. The label already said 40(2)(c); the id must agree."""
    def p3(key, id_):
        return (f'<P3 id="{id_}"><Pnumber>{key}</Pnumber>'
                f'<P3para><Text>point {key}</Text></P3para></P3>')
    root = doc(p1group(
        "40", "Records",
        '<P2 id="regulation-40-2"><Pnumber>2</Pnumber><P2para><Text>Lead</Text>'
        + p3("a", "regulation-40-2-a") + "</P2para></P2>"
        + p3("c", "regulation-40-c") + p3("d", "regulation-40-d"),
    ))
    para = parse_articles(root)[0].paragraphs[0]
    assert [(p.id, p.label) for p in para.points] == [
        ("regulation-40-2-a", "regulation 40(2)(a)"),
        ("regulation-40-2-c", "regulation 40(2)(c)"),
        ("regulation-40-2-d", "regulation 40(2)(d)"),
    ]


def test_real_mlr_reg_40_points_c_and_d_have_paragraph_level_ids():
    """Real data: source ids regulation-40-c/-d become 40-2-c/-d, with the
    original kept in source_id so the invariants can still find them."""
    root = real_uk_doc("uksi-2017-692.xml")
    reg40 = next(a for a in parse_articles(root) if a.id == "regulation-40")
    points = {p.key: p for par in reg40.paragraphs for p in par.points if par.number == "2"}
    assert points["c"].id == "regulation-40-2-c" and points["c"].source_id == "regulation-40-c"
    assert points["d"].id == "regulation-40-2-d" and points["d"].source_id == "regulation-40-d"


def _fixture_paragraph(paragraph_id):
    from sources.uk.tests.conftest import parse_uk_fixture

    for article in parse_uk_fixture("sibling-between-paras")["articles"]:
        for paragraph in article["paragraphs"]:
            if paragraph["id"] == paragraph_id:
                return paragraph
    raise AssertionError(paragraph_id)


def test_formula_between_two_para_containers_keeps_reading_order():
    """Real: ITA 2007 section-219-2. A <Formula> is a sibling of the P2paras
    around it, between "multiplying that amount by the fraction—" and the
    "Step 2" that follows. It used to be appended after ALL the paragraph
    text, so "Step 3" read before the formula it depends on."""
    paragraph = _fixture_paragraph("section-219-2")
    text = paragraph["text"]
    assert "fraction— A B where— A is the amount" in text
    assert text.index("where—") < text.index("Step 2") < text.index("Step 3")
    assert paragraph["trailing_text"] == ""


def test_table_between_two_para_containers_keeps_reading_order():
    """Real: ITA 2007 section-243-4. A <Tabular> sits between the lead-in
    and the closing "References in this subsection..." sentence; both the
    sentence and the table must read in source order."""
    paragraph = _fixture_paragraph("section-243-4")
    text = paragraph["text"]
    assert text.index("of the table.") < text.index("Subsection (1)(a)") < text.index(
        "References in this subsection"
    )
    assert paragraph["trailing_text"] == ""


def test_nested_provision_between_two_para_containers_is_emitted():
    """A P3 sitting between two P2paras (a sibling of both) must come out as
    a point of its P2, not vanish."""
    inner = (
        '<P2 id="r-1"><Pnumber>1</Pnumber><P2para><Text>LEAD</Text></P2para>'
        '<P3 id="r-1-a"><Pnumber>a</Pnumber><P3para><Text>SIBLING POINT</Text></P3para></P3>'
        "<P2para><Text>CLOSE</Text></P2para></P2>"
    )
    paragraph = parse_articles(doc(p1group("5", "T", inner)))[0].paragraphs[0]
    assert [p.text for p in paragraph.points] == ["SIBLING POINT"]
    assert (paragraph.text, paragraph.trailing_text) == ("LEAD", "CLOSE")


@pytest.mark.parametrize(
    "between",
    [
        "<Formula><Text>A &#215; B</Text></Formula>",
        "<Tabular><table><tbody><tr><td>x</td><td>y</td></tr></tbody></table></Tabular>",
    ],
)
def test_formula_or_table_between_subsections_is_emitted_in_source_order(between):
    """A <Formula> or <Tabular> between two P2s of a provision with numbered
    subsections used to be dropped: the P2 path never looked at it."""
    xml = (
        f'<Legislation xmlns="{NS}"><Primary><Body><P1group><Title>T</Title>'
        '<P1 id="section-1"><Pnumber>1</Pnumber><P1para>'
        '<P2 id="section-1-1"><Pnumber>1</Pnumber><P2para><Text>First.</Text></P2para></P2>'
        f"{between}"
        '<P2 id="section-1-2"><Pnumber>2</Pnumber><P2para><Text>Second.</Text></P2para></P2>'
        "</P1para></P1></P1group></Body></Primary></Legislation>"
    )
    first, middle, second = parse_articles(ET.fromstring(xml))[0].paragraphs
    assert first.text == "First." and first.trailing_text == ""
    assert middle.text in ("A × B", "x | y |")  # its own unit: not part of subsection (1)
    assert (middle.number, middle.label, middle.id) == ("", "regulation 1", "section-1-text-1")
    assert second.text == "Second."
    assert [p.ordinal for p in (first, middle, second)] == [1, 2, 3]
