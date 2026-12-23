"""UK citation labels (#127), pending wording (#128) and prelim text (#106).

The shapes are cut from real documents: FSMA 2000 / the Financial Promotion
Order schedules ("PART II"), the Companies Act 2006 Schedule 2 (Chapters inside
a Part), Schedule 1 paragraph 28 of the FSMA (definition lists inside a schedule
paragraph) and the Regulated Activities Order Schedule 2 Part 4. Whole-document
checks on the cached originals skip when `source_documents/uk/` is absent.
"""

import json
import re

import pytest

from common.invariants import check_uk_document
from common.paths import SOURCE_DIR
from sources.uk.clml import load, parse_annexes
from sources.uk.export import to_json

NS = "http://www.legislation.gov.uk/namespaces/legislation"

HEAD = (
    f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2001/1" '
    'IdURI="http://www.legislation.gov.uk/id/uksi/2001/1" NumberOfProvisions="0">'
    "<Secondary><Schedules>"
)
TAIL = "</Schedules></Secondary><Commentaries/></Legislation>"


def schedule(body):
    return (
        '<Schedule id="schedule-1"><Number>SCHEDULE 1</Number>'
        f"<TitleBlock><Title>T</Title></TitleBlock><ScheduleBody>{body}</ScheduleBody></Schedule>"
    )


def p1(pid, number, inner):
    return (
        f'<P1 id="{pid}"><Pnumber>{number}</Pnumber><P1para>{inner}</P1para></P1>'
    )


def definitions(*items):
    entries = "".join(f"<ListItem><Para><Text>{i}</Text></Para></ListItem>" for i in items)
    return f'<UnorderedList Class="Definition">{entries}</UnorderedList>'


def parse(tmp_path, body):
    path = tmp_path / "uksi-2001-1.xml"
    path.write_text(HEAD + schedule(body) + TAIL, encoding="utf-8")
    return load(path), to_json(path)


def part(pid, number, inner):
    return f'<Part id="{pid}"><Number>{number}</Number><Title>Title</Title>{inner}</Part>'


def labels(data):
    out = []

    def walk(node):
        if isinstance(node, dict):
            if "label" in node and "id" in node:
                out.append((node["id"], node["label"]))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data["annexes"])
    return dict(out)


@pytest.mark.parametrize(
    "printed,label",
    [
        ("PART II", "Schedule 1, Part II"),
        ("PART IV", "Schedule 1, Part IV"),
        ("PART 3A", "Schedule 1, Part 3A"),
        ("Part 9", "Schedule 1, Part 9"),
    ],
)
def test_part_label_keeps_the_numeral_as_printed(tmp_path, printed, label):
    root, data = parse(tmp_path, part("schedule-1-part-1", printed, p1("schedule-1-paragraph-1", "1", "<Text>x</Text>")))
    assert [p["label"] for p in data["annexes"][0]["parts"]] == [label]
    assert labels(data)["schedule-1-paragraph-1"] == f"{label}, paragraph 1"


def test_gate_expects_the_part_label_independently(tmp_path):
    root, data = parse(tmp_path, part("schedule-1-part-1", "PART II", p1("schedule-1-paragraph-1", "1", "<Text>x</Text>")))
    assert check_uk_document(root, data) == []
    data["annexes"][0]["parts"][0]["label"] = "Schedule 1, Part Ii"  # the old, wrong, parser output
    assert any("not in source order" in p for p in check_uk_document(root, data))


DEFS = definitions(
    "“<Term id=\"t-a\">alpha</Term>” means a;",
    "...",
    "“<Term id=\"t-b\">beta</Term>” means b;",
    "“<Term id=\"t-b2\">beta</Term>” means something else;",
)


def test_unnumbered_definition_items_keep_a_term_label_inside_a_schedule_paragraph(tmp_path):
    body = part("schedule-1-part-1", "PART II", p1("schedule-1-paragraph-28", "28", f"<Text>In this Part—</Text>{DEFS}"))
    root, data = parse(tmp_path, body)
    got = labels(data)
    base = "Schedule 1, Part II, paragraph 28"
    assert got["schedule-1-paragraph-28"] == base
    assert got["schedule-1-paragraph-28-def1"] == f"{base}, “alpha”"
    assert got["schedule-1-paragraph-28-def2"] == f"{base}, definition 2"  # repealed entry: no term to name it
    assert got["schedule-1-paragraph-28-def3"] == f"{base}, “beta”"
    assert got["schedule-1-paragraph-28-def4"] == f"{base}, “beta”, definition 4"  # the same term defined twice
    assert not any("()" in label for label in got.values())
    assert check_uk_document(root, data) == []


def test_lettered_sub_points_of_a_schedule_paragraph_still_hang_off_the_paragraph_label(tmp_path):
    inner = (
        "<Text>lead</Text>"
        '<P2 id="schedule-1-paragraph-3-1"><Pnumber>1</Pnumber><P2para><Text>x</Text>'
        '<P3 id="schedule-1-paragraph-3-1-a"><Pnumber>a</Pnumber><P3para><Text>y</Text></P3para></P3>'
        "</P2para></P2>"
    )
    _, data = parse(tmp_path, part("schedule-1-part-1", "PART 1", p1("schedule-1-paragraph-3", "3", inner)))
    assert labels(data)["schedule-1-paragraph-3-1-a"] == "Schedule 1, Part 1, paragraph 3(1)(a)"


def test_paragraphs_in_different_chapters_of_one_part_have_different_labels(tmp_path):
    def chapter(n, pid):
        return (
            f'<Chapter id="schedule-1-part-1-chapter-{n}"><Title>(X)</Title>'
            f"{p1(pid, '1', '<Text>x</Text>')}</Chapter>"
        )

    body = part("schedule-1-part-1", "PART 1", chapter(1, "c1p1") + chapter(2, "c2p1"))
    root, data = parse(tmp_path, body)
    got = labels(data)
    assert got["c1p1"] == "Schedule 1, Part 1, Chapter 1, paragraph 1"
    assert got["c2p1"] == "Schedule 1, Part 1, Chapter 2, paragraph 1"
    assert check_uk_document(root, data) == []


def test_gate_fails_on_empty_brackets_and_on_two_units_sharing_a_label(tmp_path):
    body = part("schedule-1-part-1", "PART 1", p1("p1a", "1", "<Text>x</Text>") + p1("p1b", "2", "<Text>y</Text>"))
    root, data = parse(tmp_path, body)
    items = data["annexes"][0]["parts"][0]["items"]
    items[0]["label"] += "()"
    assert any("empty brackets" in p for p in check_uk_document(root, data))
    items[0]["label"] = items[1]["label"]
    assert any("more than one unit" in p for p in check_uk_document(root, data))


def test_number_in_punc_before_gives_the_point_its_key(tmp_path):
    # GDPR Article 13(5)(a) as the source prints it: <Pnumber PuncBefore="(a" PuncAfter=")"/>, no text
    body = part(
        "schedule-1-part-1",
        "PART 1",
        '<P1 id="p1"><Pnumber>1</Pnumber><P1para><Text>lead</Text>'
        '<P2 id="p1-a"><Pnumber PuncBefore="(a" PuncAfter=")"/><P2para><Text>the controller</Text></P2para></P2>'
        "</P1para></P1>",
    )
    _, data = parse(tmp_path, body)
    assert labels(data)["p1-a"] == "Schedule 1, Part 1, paragraph 1(a)"


def cached(slug):
    path = SOURCE_DIR / "uk" / f"{slug}.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched")
    return path


@pytest.mark.documents
@pytest.mark.parametrize("slug", ["uksi-2005-1529", "uksi-2011-99", "uksi-2001-544"])
def test_cached_document_has_clean_labels_and_passes_its_gate(slug):
    path = cached(slug)
    data = to_json(path)
    got = labels(data)
    assert not [i for i, label in got.items() if "()" in label]
    assert not [label for label in got.values() if re.search(r"\bPart I[a-z]", label)]
    assert check_uk_document(load(path), data) == []


@pytest.mark.documents
def test_fpo_schedule_one_part_ii_and_its_definition_labels():
    data = to_json(cached("uksi-2005-1529"))
    got = labels(data)
    assert "Schedule 1, Part II, paragraph 12" in got.values() or any(
        label.startswith("Schedule 1, Part II, ") for label in got.values()
    )
    assert got["schedule-1-paragraph-4C-9-def1"] == "Schedule 1, Part I, paragraph 4C(9), definition 1"  # no <Term> markup in this inserted text


def test_preliminary_and_explanatory_notes_keep_word_boundaries(tmp_path):
    # The prelims of eur/2016/679: sibling elements with no whitespace between them (#106)
    path = tmp_path / "eur-2016-679.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/eur/2016/679" '
        'IdURI="http://www.legislation.gov.uk/id/eur/2016/679" NumberOfProvisions="0"><EUPrelims>'
        "<Title>of the European Parliament and of the Council</Title><Number>of 27 April 2016</Number>"
        "<Text>on the protection of natural persons</Text></EUPrelims>"
        "<ExplanatoryNotes><P><Text>Para</Text><Emphasis>graph</Emphasis></P>"
        "<P><Text>one</Text><Text>two</Text></P></ExplanatoryNotes></Legislation>",
        encoding="utf-8",
    )
    from sources.uk.clml import parse_explanatory_notes, parse_preliminary

    root = load(path)
    assert parse_preliminary(root) == (
        "of the European Parliament and of the Council of 27 April 2016 on the protection of natural persons"
    )
    # sibling elements are separated; an inline run inside one paragraph is not split mid-word
    assert parse_explanatory_notes(root)[1] == "one two"


REPEAL = '<Repeal ChangeId="c-1" CommentaryRef="c1" RetainText="true" SubstitutionRef="{ref}">{old}</Repeal>'
ADDITION = '<Addition ChangeId="{ref}" CommentaryRef="c1">{new}</Addition>'


def pending_doc(tmp_path, text_children):
    """uksi/2005/1529 article 12(1), cut down: a word-level substitution enacted but not in force."""
    path = tmp_path / "uksi-2005-1529.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2005/1529" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2005/1529" NumberOfProvisions="1"><Secondary><Body>'
        '<P1group><Title>Persons outside the UK</Title><P1 id="article-12"><Pnumber>12</Pnumber><P1para>'
        '<P2 id="article-12-1"><Pnumber>1</Pnumber><P2para>'
        f"<Text>{text_children}</Text></P2para></P2></P1para></P1></P1group></Body></Secondary>"
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words in art. 12(1) substituted (not yet in force)'
        "</Text></Para></Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    return path


def unit(data, unit_id):
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("id") == unit_id and "status" in node:
                found.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data["articles"])
    return found[0]


def test_inline_pending_substitution_is_one_marked_text_with_a_pending_status(tmp_path):
    path = pending_doc(
        tmp_path,
        "Subject to "
        + REPEAL.format(ref="r-1", old="paragraphs (2) and (7)")
        + " "
        + ADDITION.format(ref="r-1", new="paragraphs (2), (7) and (8)")
        + ", the financial promotion restriction does not apply—",
    )
    data = to_json(path)
    paragraph = unit(data, "article-12-1")
    assert paragraph["text"] == (
        "Subject to ⟦paragraphs (2) and (7) ⇒paragraphs (2), (7) and (8)⟧, "
        "the financial promotion restriction does not apply—"
    )
    assert paragraph["status"] == "amended_pending"
    assert unit(data, "article-12")["status"] == ""  # the neighbouring provision is not affected
    assert check_uk_document(load(path), data) == []


def test_several_repealed_spans_sharing_one_replacement_are_one_pair(tmp_path):
    # FSMA 2000 section 22(3): "subsection (1)" and "or (1A)" are both replaced by "subsections (1) to (1B)"
    path = pending_doc(
        tmp_path,
        "powers conferred by "
        + REPEAL.format(ref="r-1", old="subsection (1) ")
        + REPEAL.format(ref="r-1", old="or (1A)")
        + " "
        + ADDITION.format(ref="r-1", new="subsections (1) to (1B)")
        + " .",
    )
    data = to_json(path)
    assert unit(data, "article-12-1")["text"] == "powers conferred by ⟦subsection (1) or (1A) ⇒subsections (1) to (1B)⟧ ."
    assert check_uk_document(load(path), data) == []


def test_gate_fails_when_a_pending_substitution_reads_as_in_force(tmp_path):
    path = pending_doc(
        tmp_path,
        REPEAL.format(ref="r-1", old="old") + " " + ADDITION.format(ref="r-1", new="new") + " words",
    )
    data = to_json(path)
    root = load(path)
    unit(data, "article-12-1")["status"] = ""
    assert any("status says it is in force" in p for p in check_uk_document(root, data))
    unit(data, "article-12-1")["status"] = "amended_pending"
    unit(data, "article-12-1")["text"] = "old new words"  # the markers were lost
    assert any("output marks 0" in p for p in check_uk_document(root, data))


@pytest.mark.documents
def test_fpo_article_12_1_marks_its_pending_wording():
    data = to_json(cached("uksi-2005-1529"))
    paragraph = unit(data, "article-12-1")
    assert paragraph["status"] == "amended_pending"
    assert "⟦paragraphs (2) and (7) ⇒paragraphs (2), (7) and (8)⟧" in paragraph["text"]
    assert "⟦11 ⇒11A⟧" in unit(data, "article-11-1-b")["text"]


@pytest.mark.documents
def test_rao_investment_advice_is_defined():
    data = to_json(cached("uksi-2001-544"))
    assert "investment advice" in {d["term"] for d in data["definitions"]}
    assert data["unextracted_definitions"] == []
