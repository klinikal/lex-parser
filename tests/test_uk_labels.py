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

from sources.uk.invariants import check_uk_document
from common.paths import OUTPUT_DIR, SOURCE_DIR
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
    assert got["schedule-1-paragraph-28-def3"] == f"{base}, “beta”, definition 3"  # the same term defined twice:
    assert got["schedule-1-paragraph-28-def4"] == f"{base}, “beta”, definition 4"  # both are numbered
    assert not any("()" in label for label in got.values())
    assert check_uk_document(root, data) == []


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
    assert got["schedule-1-paragraph-4C-9-def1"] == "Schedule 1, Part I, paragraph 4C(9), “assignment”"  # no <Term> markup in this inserted text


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


def test_inline_pending_substitution_serves_the_wording_in_force_and_the_pending_wording(tmp_path):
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
    assert paragraph["text"] == "Subject to paragraphs (2) and (7), the financial promotion restriction does not apply—"
    assert paragraph["pending_text"] == "Subject to paragraphs (2), (7) and (8), the financial promotion restriction does not apply—"
    assert paragraph["status"] == "amended_pending"
    assert unit(data, "article-12")["status"] == ""  # the neighbouring provision is not affected
    assert unit(data, "article-12")["pending_text"] == ""
    assert not re.search("[⟦⇒⟧]", json.dumps(data, ensure_ascii=False))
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
        + ".",
    )
    data = to_json(path)
    paragraph = unit(data, "article-12-1")
    assert paragraph["text"] == "powers conferred by subsection (1) or (1A)."
    assert paragraph["pending_text"] == "powers conferred by subsections (1) to (1B)."
    assert check_uk_document(load(path), data) == []


def test_pending_status_sits_on_the_unit_whose_own_text_holds_the_pair(tmp_path):
    # RAO article 3 shape: the lead-in has a pair, the unit has no text of its own but a loose `-text-1` paragraph
    path = tmp_path / "uksi-2005-1529.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2005/1529" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2005/1529" NumberOfProvisions="1"><Secondary><Body>'
        '<P1group><Title>Interpretation</Title><P1 id="article-3"><Pnumber>3</Pnumber><P1para>'
        f'<Text>In this Order {REPEAL.format(ref="r-1", old="old")} {ADDITION.format(ref="r-1", new="new")} words apply.</Text>'
        "</P1para></P1></P1group></Body></Secondary>"
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words substituted (not yet in force)</Text></Para>'
        "</Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    data = to_json(path)
    article = data["articles"][0]
    assert article["status"] == "" and article["pending_text"] == ""
    only = article["paragraphs"][0]
    assert (only["text"], only["pending_text"], only["status"]) == (
        "In this Order old words apply.", "In this Order new words apply.", "amended_pending"
    )
    assert check_uk_document(load(path), data) == []


def test_a_pending_pair_in_a_heading_serves_title_and_pending_title(tmp_path):
    path = tmp_path / "ukpga-2006-46.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/ukpga/2006/46" '
        'IdURI="http://www.legislation.gov.uk/id/ukpga/2006/46" NumberOfProvisions="1"><Primary><Body>'
        f'<P1group><Title>Filing obligations of {REPEAL.format(ref="r-1", old="companies subject to small companies regime")}'
        f'{ADDITION.format(ref="r-1", new="small companies other than micro-entities")}</Title>'
        '<P1 id="section-444"><Pnumber>444</Pnumber><P1para><Text>Text.</Text></P1para></P1></P1group></Body></Primary>'
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words substituted (not yet in force)</Text></Para>'
        "</Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    data = to_json(path)
    article = data["articles"][0]
    assert article["title"] == "Filing obligations of companies subject to small companies regime"
    assert article["pending_title"] == "Filing obligations of small companies other than micro-entities"
    assert article["status"] == "amended_pending"
    assert check_uk_document(load(path), data) == []


def test_a_definition_with_a_pending_pair_serves_both_wordings(tmp_path):
    path = pending_doc(
        tmp_path,
        "In this article “<Term>widget</Term>” means "
        + REPEAL.format(ref="r-1", old="a thing")
        + " "
        + ADDITION.format(ref="r-1", new="another thing")
        + ".",
    )
    data = to_json(path)
    entry = next(d for d in data["definitions"] if d["term"] == "widget")
    assert entry["text"].endswith("means a thing.") and entry["pending_text"].endswith("means another thing.")
    assert entry["status"] == "amended_pending"
    assert check_uk_document(load(path), data) == []


def test_gate_fails_when_a_pending_substitution_reads_as_in_force(tmp_path):
    path = pending_doc(
        tmp_path,
        REPEAL.format(ref="r-1", old="old") + " " + ADDITION.format(ref="r-1", new="new") + " words",
    )
    data = to_json(path)
    root = load(path)
    paragraph = unit(data, "article-12-1")
    assert (paragraph["text"], paragraph["pending_text"]) == ("old words", "new words")
    paragraph["status"] = ""
    assert any("does not match its pending wording" in p for p in check_uk_document(root, data))
    paragraph["status"] = "amended_pending"
    paragraph["pending_text"] = ""  # the pending wording was lost
    assert any("pending substitutions" in p for p in check_uk_document(root, data))
    paragraph["pending_text"] = "newer words"  # ...or is not what the source says
    assert any("pending" in p for p in check_uk_document(root, data))


def test_get_serves_pending_text_and_pending_title_and_warns(tmp_path, monkeypatch):
    from gateway import verbs
    from gateway.adapters import uk as uk_adapter

    uk = tmp_path / "uk"
    uk.mkdir()
    src = tmp_path / "src"
    src.mkdir()
    pending = pending_doc(
        src,
        "Subject to " + REPEAL.format(ref="r-1", old="paragraphs (2) and (7)") + " "
        + ADDITION.format(ref="r-1", new="paragraphs (2), (7) and (8)") + ", the restriction does not apply—",
    )
    (uk / "uksi-2005-1529.json").write_text(json.dumps(to_json(pending)))
    heading = src / "ukpga-2006-46.xml"
    heading.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/ukpga/2006/46" '
        'IdURI="http://www.legislation.gov.uk/id/ukpga/2006/46" NumberOfProvisions="1"><Primary><Body>'
        f'<P1group><Title>Filing obligations of {REPEAL.format(ref="r-1", old="companies subject to small companies regime")}'
        f'{ADDITION.format(ref="r-1", new="small companies other than micro-entities")}</Title>'
        '<P1 id="section-444"><Pnumber>444</Pnumber><P1para><Text>Text.</Text></P1para></P1></P1group></Body></Primary>'
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words substituted (not yet in force)</Text></Para>'
        "</Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    (uk / "ukpga-2006-46.json").write_text(json.dumps(to_json(heading)))
    monkeypatch.setattr(uk_adapter, "UK_OUTPUT_DIR", uk)
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX", "off")
    got = verbs.get("uksi/2005/1529", source="uk", provision="regulation 12(1)")
    unit_ = got["provisions"][0]
    assert unit_["status"] == "amended_pending" and unit_["pending_text"] and unit_["pending_text"] != unit_["text"]
    assert any("not yet in force" in w for w in got["result"]["warnings"])
    ca = verbs.get("ukpga/2006/46", source="uk", provision="regulation 444")
    assert ca["provisions"][0]["pending_title"] == "Filing obligations of small companies other than micro-entities"


@pytest.mark.documents
def test_fpo_article_12_1_serves_its_pending_wording():
    data = to_json(cached("uksi-2005-1529"))
    paragraph = unit(data, "article-12-1")
    assert paragraph["status"] == "amended_pending"
    assert "paragraphs (2) and (7)," in paragraph["text"] and "paragraphs (2), (7) and (8)," in paragraph["pending_text"]
    assert "(2), (7) and (8)" not in paragraph["text"]
    assert not re.search("[⟦⇒⟧]", json.dumps(data, ensure_ascii=False))


@pytest.mark.documents
def test_rao_article_3_status_sits_on_the_text_unit_and_credit_agreement_has_both_wordings():
    data = to_json(cached("uksi-2001-544"))
    article = next(a for a in data["articles"] if a["id"] == "article-3")
    assert article["status"] == ""
    assert any(p["id"] == "article-3-text-1" and p["status"] == "amended_pending" for p in article["paragraphs"])
    credit = [d for d in data["definitions"] if d["term"] == "credit agreement" and d["status"] == "amended_pending"]
    assert credit and all(d["pending_text"] for d in credit)


@pytest.mark.documents
def test_companies_act_title_serves_both_wordings():
    data = to_json(cached("ukpga-2006-46"))
    article = next(a for a in data["articles"] if a["pending_title"])
    assert article["title"] != article["pending_title"] and article["status"] == "amended_pending"


@pytest.mark.documents
def test_rao_investment_advice_is_defined():
    data = to_json(cached("uksi-2001-544"))
    assert "investment advice" in {d["term"] for d in data["definitions"]}
    assert data["unextracted_definitions"] == []


def test_a_term_defined_by_reference_counts_as_extracted(tmp_path):
    body = part(
        "schedule-1-part-1", "PART 1",
        p1("schedule-1-paragraph-1", "1", "<Text>In this Part—</Text>" + definitions(
            "“<Term id=\"t-x\">gadget</Term>” has the meaning given in paragraph 2;"
        )),
    )
    root, data = parse(tmp_path, body)
    assert [d["term"] for d in data["definitions"]] == ["gadget"]
    assert data["unextracted_definitions"] == []
    assert check_uk_document(root, data) == []


def test_entry_labels_name_the_term_whether_or_not_it_is_tagged(tmp_path):
    items = definitions(
        "“<Term id=\"t-a\">alpha</Term>” means a;",
        "“control”, in subsection (1)(a), is to be read as in section 450,",  # no <Term> markup in the source
        "...",
        "“beta” means one thing;",
        "“beta” means another;",
    )
    body = part("schedule-1-part-1", "PART 1", p1("schedule-1-paragraph-1", "1", f"<Text>In this Part—</Text>{items}"))
    root, data = parse(tmp_path, body)
    got = labels(data)
    base = "Schedule 1, Part 1, paragraph 1"
    assert got["schedule-1-paragraph-1-def1"] == f"{base}, “alpha”"
    assert got["schedule-1-paragraph-1-def2"] == f"{base}, “control”"
    assert got["schedule-1-paragraph-1-def3"] == f"{base}, definition 3"
    assert got["schedule-1-paragraph-1-def4"] == f"{base}, “beta”, definition 4"  # a genuine duplicate: both numbered
    assert got["schedule-1-paragraph-1-def5"] == f"{base}, “beta”, definition 5"
    assert check_uk_document(root, data) == []


def test_several_bare_wrappers_in_one_part_are_cited_by_position(tmp_path):
    def wrapper(n):
        return (f"<P><Text>lead {n}</Text><P2 id=\"w{n}\"><Pnumber>1</Pnumber><P2para><Text>x</Text></P2para></P2></P>")

    body = part("schedule-1-part-1", "PART 1", wrapper(1) + wrapper(2))
    root, data = parse(tmp_path, body)
    assert [p["label"] for p in data["annexes"][0]["parts"][0]["items"]] == ["Schedule 1, Part 1, item 1", "Schedule 1, Part 1, item 2"]
    assert check_uk_document(root, data) == []


def test_preliminary_text_attaches_punctuation_to_the_word_before_a_footnote_marker(tmp_path):
    path = tmp_path / "uksi-2005-1529.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2005/1529" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2005/1529" NumberOfProvisions="0"><SecondaryPrelims>'
        '<Title>The Order</Title><Number>of 27 April 2016</Number><Text>Act 2000 <CommentaryRef Ref="c1"/>, hereby make</Text>'
        "</SecondaryPrelims></Legislation>",
        encoding="utf-8",
    )
    from sources.uk.clml import parse_preliminary

    assert parse_preliminary(load(path)) == "The Order of 27 April 2016 Act 2000, hereby make"


@pytest.mark.documents
def test_fpo_art_61_supplier_serves_its_pending_wording_unglued():
    data = to_json(cached("uksi-2005-1529"))
    supplier = next(d for d in data["definitions"] if d["term"] == "supplier")
    assert "paragraphs 3 to 7, 10BA and 10BB of Schedule 1" in supplier["text"]
    assert "paragraphs 3 to 7, 10BA, 10BB and 11A of Schedule 1" in supplier["pending_text"]
    assert supplier["status"] == "amended_pending"


@pytest.mark.documents
@pytest.mark.parametrize("slug", ["ukpga-2000-8", "ukpga-2006-46", "uksi-2001-544", "uksi-2005-1529"])
def test_pending_wording_has_no_space_before_punctuation_the_text_lacks(slug):
    data = to_json(cached(slug))
    found = []

    def check(unit_id, now, after):
        strip = lambda t: re.sub(r"\s*(?:\.\s?){3}", "", t)  # source dot fill, ". . ." and "..."
        for m in re.finditer(r" [,;:.]", strip(after)):
            seq = strip(after)[max(0, m.start() - 12) : m.end() + 3]
            if seq not in strip(now):
                found.append((unit_id, seq))

    def walk(node):
        if isinstance(node, dict):
            if node.get("pending_text"):
                check(node["id"], node.get("text", ""), node["pending_text"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk([data["articles"], data["annexes"]])
    for entry in data["definitions"]:
        if entry.get("pending_text"):
            check(entry["citation_id"], entry["text"], entry["pending_text"])
    assert not found


def _article_12_1_with_points(tmp_path):
    """Article 12(1) with a pending pair in its lead-in and two sub-paragraphs whose own words do not change."""
    path = tmp_path / "uksi-2005-1529.xml"
    lead = ("Subject to " + REPEAL.format(ref="r-1", old="paragraphs (2) and (7)") + " "
            + ADDITION.format(ref="r-1", new="paragraphs (2), (7) and (8)") + ", the restriction does not apply—")
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2005/1529" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2005/1529" NumberOfProvisions="1"><Secondary><Body>'
        '<P1group><Title>Persons outside the UK</Title><P1 id="article-12"><Pnumber>12</Pnumber><P1para>'
        f'<P2 id="article-12-1"><Pnumber>1</Pnumber><P2para><Text>{lead}</Text>'
        '<P3 id="article-12-1-a"><Pnumber>a</Pnumber><P3para><Text>first limb;</Text></P3para></P3>'
        '<P3 id="article-12-1-b"><Pnumber>b</Pnumber><P3para><Text>second limb.</Text></P3para></P3>'
        "</P2para></P2></P1para></P1></P1group></Body></Secondary>"
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words in art. 12(1) substituted (not yet in force)'
        "</Text></Para></Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    return path


def test_a_sub_unit_does_not_inherit_amended_pending_but_does_inherit_repealed(tmp_path):
    """uksi/2005/1529 art 12(1) is amended_pending; its limbs (a) and (b), whose own text is unchanged, are not."""
    from gateway.adapters import uk as uk_adapter

    data = to_json(_article_12_1_with_points(tmp_path))
    by_id = {u["id"]: u for u in uk_adapter._build(data, "uksi/2005/1529")[0]}
    assert by_id["article-12-1"]["status"] == "amended_pending" and by_id["article-12-1"]["pending_text"]
    for limb in ("article-12-1-a", "article-12-1-b"):
        assert not by_id[limb].get("status") and not by_id[limb].get("pending_text"), by_id[limb]
    repealed = {"id": "p", "text": "x", "points": [{"id": "p-a", "text": "y", "sub_points": []}]}
    out = []
    uk_adapter._add_node(repealed, repealed["points"], "d", None, out, set(), None, "repealed")
    assert [u["status"] for u in out] == ["repealed", "repealed"]


def test_get_warns_for_the_pending_unit_and_not_for_a_limb_whose_words_do_not_change(tmp_path, monkeypatch):
    from gateway import verbs
    from gateway.adapters import uk as uk_adapter

    uk = tmp_path / "uk"
    uk.mkdir()
    (uk / "uksi-2005-1529.json").write_text(json.dumps(to_json(_article_12_1_with_points(tmp_path))))
    monkeypatch.setattr(uk_adapter, "UK_OUTPUT_DIR", uk)
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX", "off")
    whole = verbs.get("uksi/2005/1529", source="uk", provision="regulation 12(1)")
    assert any("not yet in force" in w for w in whole["result"]["warnings"])
    limb = verbs.get("uksi/2005/1529", source="uk", provision="regulation 12(1)(a)")
    assert limb["provisions"] and not (limb["result"] or {}).get("warnings")
    assert not limb["provisions"][0].get("status")


@pytest.mark.documents
def test_fpo_article_12_1_is_pending_and_its_limbs_are_not():
    from gateway.adapters import uk as uk_adapter

    data = to_json(cached("uksi-2005-1529"))
    by_id = {u["id"]: u for u in uk_adapter._build(data, "uksi/2005/1529")[0]}
    assert by_id["article-12-1"]["status"] == "amended_pending"
    assert not by_id["article-12-1-a"].get("status") and not by_id["article-12-1-b"].get("status")


def _replacement_items_doc(tmp_path):
    """FSMA s 347(8A) in miniature: the replacement items exist only in a pending Addition (ChangeId = the retained
    repeal's SubstitutionRef); art 12(2) has an item whose own text is unchanged."""
    path = tmp_path / "uksi-2005-1529.xml"
    lead = REPEAL.format(ref="r-1", old="has the meaning given by section 59ZB.") + " " + ADDITION.format(ref="r-1", new="means—")
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2005/1529" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2005/1529" NumberOfProvisions="1"><Secondary><Body>'
        '<P1group><Title>T</Title><P1 id="article-12"><Pnumber>12</Pnumber><P1para>'
        f'<P2 id="article-12-1"><Pnumber>1</Pnumber><P2para><Text>“X” {lead}</Text>'
        '<UnorderedList Class="Definition">'
        f'<ListItem><Para><Text>{ADDITION.format(ref="r-1", new="“first” means one;")}</Text></Para></ListItem>'
        f'<ListItem><Para><Text>{ADDITION.format(ref="r-1", new="“second” means two.")}</Text></Para></ListItem>'
        '</UnorderedList></P2para></P2>'
        '<P2 id="article-12-2"><Pnumber>2</Pnumber><P2para><Text>Unchanged.</Text>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>“one” means 1;</Text></Para></ListItem></UnorderedList>'
        "</P2para></P2></P1para></P1></P1group></Body></Secondary>"
        '<Commentaries><Commentary id="c1" Type="F"><Para><Text>Words in art. 12(1) substituted (not yet in force)'
        "</Text></Para></Commentary></Commentaries></Legislation>",
        encoding="utf-8",
    )
    return path


def test_list_items_that_are_only_the_pending_replacement_are_insertion_pending_and_unchanged_ones_are_not(tmp_path):
    from gateway.adapters import uk as uk_adapter

    data = to_json(_replacement_items_doc(tmp_path))
    by_id = {u["id"]: u.get("status") or "" for u in uk_adapter._build(data, "uksi/2005/1529")[0]}
    replacement = [i for i in by_id if i.startswith("article-12-1-")]
    assert replacement and all(by_id[i] == "insertion_pending" for i in replacement), by_id
    assert by_id["article-12-1"] == "amended_pending"
    assert all(v == "" for i, v in by_id.items() if i.startswith("article-12-2")), by_id


def _units(data):
    from sources.uk.invariants import _iter_text_nodes

    return {n["id"]: n for n in _iter_text_nodes(data)}


def test_gate_passes_the_replacement_items_and_fails_when_the_flag_is_removed_or_added(tmp_path):
    path = _replacement_items_doc(tmp_path)
    root, data = load(path), to_json(path)
    assert check_uk_document(root, data) == []
    flagged = [u for i, u in _units(data).items() if u.get("status") == "insertion_pending" and "-def" in i]
    assert len(flagged) == 2
    for unit_ in flagged:  # the flag removed from an item that sits wholly inside the pending replacement
        unit_["status"] = ""
    assert any("insertion_pending" in p for p in check_uk_document(root, data))
    for unit_ in flagged:
        unit_["status"] = "insertion_pending"
    assert check_uk_document(root, data) == []
    _units(data)["article-12-2-def1"]["status"] = "insertion_pending"  # the flag added to an in-force item
    assert any("insertion_pending" in p for p in check_uk_document(root, data))


def test_a_grandchild_inherits_the_grandparents_status_through_an_amended_pending_parent():
    from gateway.adapters import uk as uk_adapter

    tree = {"id": "a", "text": "x", "sub_points": [
        {"id": "a-1", "text": "y", "status": "amended_pending", "pending_text": "z", "sub_points": [
            {"id": "a-1-a", "text": "w", "sub_points": []}]}]}
    out = []
    uk_adapter._add_node(tree, tree["sub_points"], "d", None, out, set(), None, "repealed")
    assert {u["id"]: u["status"] for u in out} == {"a": "repealed", "a-1": "amended_pending", "a-1-a": "repealed"}
    out = []  # an amended_pending ARTICLE: its paragraphs and their points carry nothing
    uk_adapter._add_node(tree["sub_points"][0], tree["sub_points"][0]["sub_points"], "d", None, out, set(), None, "amended_pending")
    assert [u["id"] for u in out if u.get("status")] == ["a-1"] and out[1].get("status") in (None, "")


@pytest.mark.documents
@pytest.mark.parametrize("slug", ["ukpga-2000-8", "ukpga-2006-46", "uksi-2001-544", "uksi-2005-1529"])
def test_the_gate_checks_insertion_pending_items_on_the_cached_documents(slug):
    path = cached(slug)
    root, data = load(path), to_json(path)
    assert check_uk_document(root, data) == []
    if slug == "ukpga-2000-8":
        units = _units(data)
        assert units["section-347-8A-def4-n1"]["status"] == units["section-347-8A-def4-n2"]["status"] == "insertion_pending"
        units["section-347-8A-def4-n1"]["status"] = ""
        assert any("insertion_pending" in p for p in check_uk_document(root, data))
