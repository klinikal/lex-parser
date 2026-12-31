"""Publisher oddities that stopped three real documents from ingesting (#195), on hand-written fixtures.

Each shape is tolerated only as observed, and the tolerance is recorded in the output: a dangling nested
commentary reference (ukpga/2002/29), two crossheadings numbering paragraphs from 1 (ukpga/2000/11),
terms marked inside table cells (uksi/2019/855), unnumbered repealed schedule paragraphs and a retained
repeal replaced by new sub-points (ukpga/2002/29). A shape outside what was observed still fails.
"""

import urllib.request
from unittest.mock import MagicMock

import pytest

from sources.uk.export import to_json
from sources.uk.fetch import FetchFailed, fetch
from sources.uk.invariants import check_uk_document
from sources.uk.clml import load

HEAD = (
    "<?xml version='1.0' encoding='utf-8'?>"
    '<Legislation xmlns="http://www.legislation.gov.uk/namespaces/legislation" '
    'xmlns:ukm="http://www.legislation.gov.uk/namespaces/metadata" xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:dct="http://purl.org/dc/terms/" xmlns:xhtml="http://www.w3.org/1999/xhtml" '
    'DocumentURI="http://www.legislation.gov.uk/ukpga/2099/1" IdURI="http://www.legislation.gov.uk/id/ukpga/2099/1" '
    'NumberOfProvisions="{n}" SchemaVersion="1.0"><ukm:Metadata><dc:identifier>http://www.legislation.gov.uk/ukpga/2099/1'
    "</dc:identifier><dc:title>Test Act 2099</dc:title><dct:valid>2026-01-01</dct:valid><ukm:PrimaryMetadata>"
    '<ukm:DocumentClassification><ukm:DocumentCategory Value="primary"/><ukm:DocumentMainType '
    'Value="UnitedKingdomPublicGeneralAct"/><ukm:DocumentStatus Value="revised"/></ukm:DocumentClassification>'
    "</ukm:PrimaryMetadata></ukm:Metadata>"
)


def parse(tmp_path, body, commentaries="", n=1):
    xml = HEAD.format(n=n) + body + (f"<Commentaries>{commentaries}</Commentaries>" if commentaries else "") + "</Legislation>"
    path = tmp_path / "doc.xml"
    path.write_text(xml, encoding="utf-8")
    data = to_json(path)
    return data, check_uk_document(load(path), data)


def units(data):
    out = []

    def walk(node):
        if isinstance(node, dict):
            if "id" in node and "label" in node:
                out.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk([data["articles"], data["annexes"]])
    return {u["id"]: u for u in out}


def section(inner, ident="section-1", number="1"):
    return (
        f'<P1group><Title>T</Title><P1 id="{ident}"><Pnumber>{number}</Pnumber><P1para>{inner}</P1para></P1></P1group>'
    )


NOTE = '<Commentary id="c1" Type="I"><Para><Text>S. 1 inserted by Act 2020</Text></Para></Commentary>'


# ---- ukpga/2002/29: an inner amendment wrapper whose commentary the publisher left out -------------------

NESTED = (
    '<Addition ChangeId="a-1" CommentaryRef="c1"><Addition ChangeId="b-1" CommentaryRef="{inner}">'
    "by officers</Addition></Addition>"
)


def test_a_dangling_inner_commentary_ref_is_tolerated_and_recorded(tmp_path):
    body = "<Primary><Body>" + section(f"<Text>{NESTED.format(inner='gone')}</Text>") + "</Body></Primary>"
    data, problems = parse(tmp_path, body, NOTE)
    assert problems == []
    assert data["unresolved_commentary_refs"] == [{"ref": "gone", "id": "section-1"}] * 1
    assert units(data)["section-1"]["amendments"][0]["ref"] == "c1"  # the outer note still cites the change


def test_a_dangling_ref_with_no_resolving_outer_wrapper_still_fails(tmp_path):
    inner = '<Addition ChangeId="b-1" CommentaryRef="gone">by officers</Addition>'
    body = "<Primary><Body>" + section(f"<Text>{inner}</Text>") + "</Body></Primary>"
    with pytest.raises(KeyError, match="does not resolve"):
        parse(tmp_path, body, NOTE)


def test_a_ref_dangling_both_nested_and_bare_still_fails(tmp_path):
    bare = '<Addition ChangeId="b-2" CommentaryRef="gone">x</Addition>'
    body = (
        "<Primary><Body>"
        + section(f"<Text>{NESTED.format(inner='gone')}</Text>")
        + section(f"<Text>{bare}</Text>", "section-2", "2")
        + "</Body></Primary>"
    )
    with pytest.raises(KeyError):
        parse(tmp_path, body, NOTE, n=2)


def test_output_has_no_unresolved_key_when_nothing_dangles(tmp_path):
    body = "<Primary><Body>" + section("<Text>plain</Text>") + "</Body></Primary>"
    data, problems = parse(tmp_path, body)
    assert problems == [] and "unresolved_commentary_refs" not in data


# ---- ukpga/2000/11: two crossheadings of one Part each number their paragraphs from 1 --------------------

def pblock(name, slug, ids):
    paras = "".join(
        f'<P1 id="schedule-9-part-I-crossheading-{slug}_paragraph-{i}" shortId="schedule-9-paragraph-{i}"><Pnumber>{i}</Pnumber>'
        f"<P1para><Text>{name} item {i}</Text></P1para></P1>"
        for i in ids
    )
    return f'<Pblock id="schedule-9-part-I-crossheading-{slug}"><Title> {name}</Title>{paras}</Pblock>'


def schedule(parts):
    return (
        '<Schedules><Schedule id="schedule-9"><Number>SCHEDULE 9</Number><TitleBlock><Title>Offences</Title></TitleBlock>'
        f"<ScheduleBody>{parts}</ScheduleBody></Schedule></Schedules>"
    )


def test_paragraph_one_of_two_crossheadings_gets_a_distinct_label(tmp_path):
    part = f'<Part id="schedule-9-part-I"><Number>PART I</Number>{pblock("Offences", "offences", [1, 2])}{pblock("Notes", "notes", [1])}</Part>'
    data, problems = parse(tmp_path, "<Primary><Body/>" + schedule(part) + "</Primary>", n=3)
    assert problems == []
    found = units(data)
    assert found["schedule-9-part-I-crossheading-offences_paragraph-1"]["label"] == "Schedule 9, Part I, “Offences”, paragraph 1"
    assert found["schedule-9-part-I-crossheading-notes_paragraph-1"]["label"] == "Schedule 9, Part I, “Notes”, paragraph 1"
    assert found["schedule-9-part-I-crossheading-offences_paragraph-2"]["label"] == "Schedule 9, Part I, paragraph 2"  # no clash


def test_a_paragraph_number_used_once_keeps_the_plain_label(tmp_path):
    part = f'<Part id="schedule-9-part-I"><Number>PART I</Number>{pblock("Offences", "offences", [1, 2])}{pblock("Notes", "notes", [3])}</Part>'
    data, problems = parse(tmp_path, "<Primary><Body/>" + schedule(part) + "</Primary>", n=3)
    assert problems == []
    assert units(data)["schedule-9-part-I-crossheading-notes_paragraph-3"]["label"] == "Schedule 9, Part I, paragraph 3"


# ---- ukpga/2002/29 Schedule 1: repealed paragraphs that lost their printed number -------------------------

def test_unnumbered_repealed_schedule_paragraphs_are_cited_by_the_number_in_their_id(tmp_path):
    paras = "".join(
        f'<P1 id="schedule-1-paragraph-{i}"><Pnumber PuncAfter=""><CommentaryRef Ref="c1"/></Pnumber>'
        f"<P1para><Text>. . . . . . . . . .</Text></P1para></P1>"
        for i in (1, 2)
    )
    sched = (
        '<Schedules><Schedule id="schedule-1"><Number>SCHEDULE 1</Number><TitleBlock><Title>Gone</Title></TitleBlock>'
        f"<ScheduleBody>{paras}</ScheduleBody></Schedule></Schedules>"
    )
    data, problems = parse(tmp_path, "<Primary><Body/>" + sched + "</Primary>", NOTE, n=2)
    assert problems == []
    found = units(data)
    assert [found[f"schedule-1-paragraph-{i}"]["label"] for i in (1, 2)] == ["Schedule 1, paragraph 1", "Schedule 1, paragraph 2"]
    assert found["schedule-1-paragraph-1"]["key"] == ""  # the number was not printed: it is not invented as the key


# ---- uksi/2019/855: <Term> marked inside a table cell ----------------------------------------------------

TABLE = (
    "<Tabular><xhtml:table><xhtml:tr><xhtml:td>1</xhtml:td><xhtml:td>Computers having an “<Term>Adjusted Peak "
    "Performance</Term>” above 1</xhtml:td></xhtml:tr></xhtml:table></Tabular>"
)


def table_schedule(inner):
    return (
        '<Schedules><Schedule id="schedule-2"><Number>SCHEDULE 2</Number><TitleBlock><Title>Goods</Title></TitleBlock>'
        f"<ScheduleBody>{inner}</ScheduleBody></Schedule></Schedules>"
    )


def test_a_term_in_a_table_cell_is_recorded_and_tolerated(tmp_path):
    data, problems = parse(tmp_path, "<Primary><Body/>" + table_schedule(TABLE) + "</Primary>", n=0)
    assert problems == []
    assert [u["term"] for u in data["unextracted_definitions"]] == ["Adjusted Peak Performance"]


def test_a_term_outside_a_table_with_no_definition_text_still_fails(tmp_path):
    orphan = '<P1group><Title>“<Term id="term-orphan">orphan term</Term>”</Title></P1group>'
    data, problems = parse(tmp_path, "<Primary><Body>" + orphan + "</Body></Primary>", n=0)
    assert any("no definition text can be found" in p for p in problems)


def test_the_gate_refuses_a_table_term_the_output_does_not_record(tmp_path):
    body = "<Primary><Body/>" + table_schedule(TABLE) + "</Primary>"
    data, _ = parse(tmp_path, body, n=0)
    data["unextracted_definitions"] = []
    problems = check_uk_document(load(tmp_path / "doc.xml"), data)
    assert any("not recorded in unextracted_definitions" in p for p in problems)


# ---- ukpga/2002/29 s 362B(7)(a): retained words replaced by new sub-points -------------------------------

PENDING = (
    '<P1 id="section-1"><Pnumber>1</Pnumber><P1para><P3 id="section-1-a"><Pnumber>a</Pnumber><P3para>'
    "<Text>a person other than "
    '<Repeal ChangeId="r-1" CommentaryRef="c1" RetainText="true" SubstitutionRef="r-2">the UK or an EEA State,</Repeal>'
    "</Text>"
    '<P4 id="section-1-a-i"><Pnumber><Addition ChangeId="r-2" CommentaryRef="c1">i</Addition></Pnumber><P4para><Text>'
    '<Addition ChangeId="r-2" CommentaryRef="c1">the UK, or</Addition></Text></P4para></P4>'
    '<P4 id="section-1-a-ii"><Pnumber><Addition ChangeId="r-2" CommentaryRef="c1">ii</Addition></Pnumber><P4para><Text>'
    '<Addition ChangeId="r-2" CommentaryRef="c1">an EEA state,</Addition></Text></P4para></P4>'
    "</P3para></P3></P1para></P1>"
)


def test_retained_words_replaced_by_new_subpoints_serve_both_wordings(tmp_path):
    data, problems = parse(tmp_path, "<Primary><Body><P1group><Title>T</Title>" + PENDING + "</P1group></Body></Primary>", NOTE)
    assert problems == []
    found = units(data)
    lead = found["section-1-a"]
    assert lead["text"] == "a person other than the UK or an EEA State,"
    assert lead["pending_text"] == "a person other than" and lead["status"] == "amended_pending"
    assert found["section-1-a-i"]["status"] == "insertion_pending"


# ---- the fetcher names a bot challenge ----------------------------------------------------------------

def test_a_202_waf_challenge_says_so(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    response = MagicMock()
    response.__enter__.return_value.status = 202
    response.__enter__.return_value.headers = {"x-amzn-waf-action": "challenge"}
    response.__enter__.return_value.read.return_value = b""
    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: response)
    with pytest.raises(FetchFailed, match="bot-challenge"):
        fetch("ukpga/2002/29")
    assert not (tmp_path / "uk").exists()


def test_a_202_with_a_challenge_script_body_says_so(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    response = MagicMock()
    response.__enter__.return_value.status = 202
    response.__enter__.return_value.headers = {}
    response.__enter__.return_value.read.return_value = b"<html><script src='https://x.awswaf.com/challenge.js'></script>"
    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: response)
    with pytest.raises(FetchFailed, match="bot-challenge"):
        fetch("ukpga/2002/29")


# ---- negatives for the retained-words rule ------------------------------------------------------------

def pending_doc(repeals, sub_ref="r-2"):
    sub = (
        f'<P4 id="section-1-a-i"><Pnumber><Addition ChangeId="{sub_ref}" CommentaryRef="c1">i</Addition></Pnumber><P4para><Text>'
        f'<Addition ChangeId="{sub_ref}" CommentaryRef="c1">the UK, or</Addition></Text></P4para></P4>'
    )
    return (
        "<Primary><Body><P1group><Title>T</Title>"
        '<P1 id="section-1"><Pnumber>1</Pnumber><P1para><P3 id="section-1-a"><Pnumber>a</Pnumber><P3para>'
        f"<Text>a person other than {repeals}</Text>{sub}</P3para></P3></P1para></P1></P1group></Body></Primary>"
    )


def retained(ref, words):
    return f'<Repeal ChangeId="x-{ref}" CommentaryRef="c1" RetainText="true" SubstitutionRef="{ref}">{words}</Repeal>'


def test_an_unrelated_retained_repeal_beside_an_answered_one_fails_the_gate(tmp_path):
    both = '<Addition ChangeId="w" CommentaryRef="c1">' + retained("r-2", "the UK ") + retained("zzz", "or something ") + "</Addition>"
    _, problems = parse(tmp_path, pending_doc(both), NOTE)
    assert problems  # "zzz" has no replacement anywhere


def test_retained_words_with_no_replacement_fail_the_gate(tmp_path):
    _, problems = parse(tmp_path, pending_doc(retained("zzz", "the UK or an EEA State,")), NOTE)
    assert problems


def test_a_subpoint_holding_another_change_does_not_answer_the_retained_words(tmp_path):
    data, problems = parse(tmp_path, pending_doc(retained("r-2", "the UK or an EEA State,"), sub_ref="other"), NOTE)
    assert problems
    assert "the UK or an EEA State," in units(data)["section-1-a"]["text"]  # the words stay served as in force


# ---- the quoted <Term> -----------------------------------------------------------------------------------

def test_a_term_with_quotes_inside_is_answered_by_its_own_unquoted_entry_only(tmp_path):
    body = (
        "<Primary><Body><P1group><Title>T</Title>"
        '<P1 id="section-1"><Pnumber>1</Pnumber><P1para><P2 id="section-1-1"><Pnumber>1</Pnumber><P2para>'
        '<Text>In this section <Term>“relevant authority”</Term> means the Agency.</Text></P2para></P2></P1para></P1>'
        "</P1group></Body></Primary>"
    )
    data, problems = parse(tmp_path, body)
    assert problems == []
    data["definitions"] = [d for d in data["definitions"] if "relevant authority" not in d["term"]]
    assert any("produced no glossary entry" in p for p in check_uk_document(load(tmp_path / "doc.xml"), data))


# ---- existing labels do not move -------------------------------------------------------------------------

def test_existing_label_forms_are_unchanged(tmp_path):
    part = (
        f'<Part id="schedule-9-part-I"><Number>PART I</Number>{pblock("Offences", "offences", [1])}'
        f'{pblock("Notes", "notes", [2])}</Part>'
    )
    plain = (
        '<Schedule id="schedule-2"><Number>SCHEDULE 2</Number><TitleBlock><Title>X</Title></TitleBlock><ScheduleBody>'
        '<P1 id="schedule-2-paragraph-1"><Pnumber>1</Pnumber><P1para><Text>One</Text></P1para></P1></ScheduleBody></Schedule>'
    )
    sched = schedule(part).replace("</Schedules>", plain + "</Schedules>")
    data, problems = parse(tmp_path, "<Primary><Body/>" + sched + "</Primary>", n=3)
    assert problems == []
    found = units(data)
    assert found["schedule-9-part-I-crossheading-notes_paragraph-2"]["label"] == "Schedule 9, Part I, paragraph 2"
    assert found["schedule-2-paragraph-1"]["label"] == "Schedule 2, paragraph 1"
