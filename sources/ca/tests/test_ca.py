"""Canadian federal law: the per-change tier. One committed real-text slice, in memory.

Whole-document runs over the real Acts and regulations are in test_ca_documents.py
(`-m documents`).
"""

import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from sources.ca.invariants import check_ca_document
from sources.ca.export import to_json
from sources.ca.laws import Parser, load
from sources.ca.resolve import UnresolvableReference, resolve

FIXTURE = Path(__file__).parent / "fixtures" / "rpaa-pcmltfa-slice.xml"


@pytest.fixture(scope="module")
def parsed():
    return load(FIXTURE), to_json(FIXTURE)


def _find(nodes, **want):
    return next(n for n in nodes if all(n.get(k) == v for k, v in want.items()))


def test_slice_parses_and_passes_the_invariant(parsed):
    root, data = parsed
    assert check_ca_document(root, data) == []
    document = data["document"]
    assert document["language"] == "en" and document["authoritative_languages"] == ["en", "fr"]
    assert document["licence"].startswith("Open Government Licence")


def test_structure_labels_status_and_glossary(parsed):
    _root, data = parsed
    by_number = {a["number"]: a for a in data["articles"]}
    assert by_number["99"]["status"] == "not_in_force"
    assert by_number["13"]["status"] == "repealed" and "[Repealed" in by_number["13"]["paragraphs"][0]["text"]
    assert by_number["2"]["title"] == "Definitions" and by_number["2"]["label"] == "section 2"
    para = next(p for p in by_number["3"]["paragraphs"] if p["points"])
    point = para["points"][0]
    assert point["label"].startswith(para["label"] + "(") and point["key"]
    # one glossary entry per definition site, each non-empty, each pointing at a served id
    assert len(data["definitions"]) >= 10
    assert all(d["text"].strip() and d["citation_id"] for d in data["definitions"])
    assert any(p["terms_used"] for a in data["articles"] for p in a["paragraphs"])
    table = next(a for a in data["annexes"] if a["label"] == "Schedule IV")
    assert any(" | " in item["text"] for part in table["parts"] for item in part["items"])
    structured = table["parts"][0]["tables"][0]  # the same rows, cell by cell, in column order
    by_id = {i["id"]: i["text"] for i in table["parts"][0]["items"]}
    assert structured["rows"] and structured["header_rows"]
    for ids, rows in ((structured["row_ids"], structured["rows"]), (structured["header_row_ids"], structured["header_rows"])):
        assert [by_id[i] for i in ids] == [" | ".join(r) for r in rows]
    nif = next(a for a in data["annexes"] if a["id"].startswith("schedule-nifprovs"))
    assert any("[quoted text]" in i["label"] for p in nif["parts"] for it in p["items"] for i in it["sub_points"])


def test_fixed_qa_findings_on_real_text(parsed):
    """One example per finding, taken from the real Bank Act / PCMLTFA / PCMLTFR text in the fixture."""
    _root, data = parsed
    by_number = {a["number"]: a for a in data["articles"]}
    glossary = {d["citation_id"]: d for d in data["definitions"]}
    # 1. "subsidiary of a foreign bank ... the definition foreign bank in section 2" cites a definition, defines nothing
    assert "section-396-3" not in glossary and by_number["396"]["paragraphs"][0]["text"]
    # 2. a repealed definition keeps its term, says so, and a space separates the term from the stub
    repealed = next(d for d in data["definitions"] if d["term"] == "registrant")
    assert repealed["status"] == "repealed" and repealed["text"] == "registrant [Repealed, 2005, c. 54, s. 27]"
    assert not any(d["status"] for d in data["definitions"] if d["term"] != "registrant")
    lead = by_number["13"]["paragraphs"][0]  # the lead paragraph of a repealed section is repealed too
    assert by_number["13"]["status"] == lead["status"] == "repealed"
    # 4. "*83": the number is 83, the marker and its footnote stay
    sec = by_number["83"]
    assert sec["label"] == "section 83" and sec["footnote_marker"] == "*" and sec["footnote_ref"]
    assert sec["trailing_text"].startswith("* [Note:")
    # 3. each caption is its own table group's; titles and captions are not folded into the part's trailing text
    sched = next(a for a in data["annexes"] if a["label"] == "Schedule")
    tables = sched["parts"][0]["tables"]
    assert [t["caption"] for t in tables] == ["PART 1", "PART 2"]
    assert sched["parts"][0]["trailing_text"] == "(Sections 3 and 4)"
    # 6. quoted text is not tagged and its label has one marker and a separator
    quoted = [i for p in next(a for a in data["annexes"] if a["id"].startswith("schedule-nifprovs"))["parts"]
              for it in p["items"] for i in it["sub_points"]]
    assert quoted and all(not q["terms_used"] and q["quoted"] for q in quoted)
    assert all(q["label"].count("[quoted text]") == 1 and "](" not in q["label"] for q in quoted)


def _words(data):
    return next(a for a in data["articles"] if a["number"] == "99")["paragraphs"]


def _drop(data):
    p = _words(data)[1]
    p["text"] = " ".join(p["text"].split()[:-3])


def _inject(data):
    _words(data)[1]["text"] += " and the Bank may do anything"


def _move(data):  # a span moved to the next node: right words, wrong place
    a, b = _words(data)[1], _words(data)[2]
    tail = a["text"].split()[-2:]
    a["text"] = " ".join(a["text"].split()[:-2])
    b["text"] += " " + " ".join(tail)


def _reorder_subsections(data):  # two whole nodes of one section swap places
    paras = _words(data)
    paras[1], paras[2] = paras[2], paras[1]


def _swap_words(data):  # same words, one node, two of them exchanged
    p = _words(data)[1]
    w = p["text"].split()
    w[2], w[5] = w[5], w[2]
    p["text"] = " ".join(w)


def _sibling_word(data):  # a word replaced by one that a sibling uses
    p, q = _words(data)[1], _words(data)[3]
    w = p["text"].split()
    w[4] = next(x for x in q["text"].split() if x not in w)
    p["text"] = " ".join(w)


def _schedule_move(data):  # words moved between two items of ONE schedule
    items = next(a for a in data["annexes"] if a["label"] == "Schedule IV")["parts"][0]["items"]
    first, second = items[1], items[2]
    tail = first["text"].split(" | ")[-1].split()[-1:]
    first["text"] = first["text"].rsplit(" ", 1)[0]
    second["text"] += " " + " ".join(tail)


def _table_cells(data):  # structured table: two cells of one row exchanged
    table = next(a for a in data["annexes"] if a["label"] == "Schedule IV")["parts"][0]["tables"][0]
    row = next(r for r in table["rows"] if len(set(r)) > 1)
    row[0], row[1] = row[1], row[0]


def _table_rows(data):  # structured table: two body rows reordered
    table = next(a for a in data["annexes"] if a["label"] == "Schedule IV")["parts"][0]["tables"][0]
    table["rows"][0], table["rows"][1] = table["rows"][1], table["rows"][0]


def _caption_shift(data):  # each caption moves to the previous table: the words are all still there
    tables = next(a for a in data["annexes"] if a["label"] == "Schedule")["parts"][0]["tables"]
    tables[0]["caption"], tables[1]["caption"] = "", tables[0]["caption"]


def _dup_id(data):
    data["articles"][1]["id"] = data["articles"][0]["id"]


def _empty_definition(data):
    data["definitions"][0]["text"] = ""


def _drop_status(data):
    next(a for a in data["articles"] if a["number"] == "99")["status"] = ""


@pytest.mark.parametrize("mutate", [_drop, _inject, _move, _reorder_subsections, _swap_words, _sibling_word, _schedule_move,
     _table_cells, _table_rows, _caption_shift, _dup_id, _empty_definition, _drop_status])
def test_each_mutation_of_a_real_parse_is_caught(parsed, mutate):
    root, data = parsed
    broken = copy.deepcopy(data)
    mutate(broken)
    assert check_ca_document(root, broken), mutate.__name__


def test_unknown_element_fails_loud_with_tag_and_nearest_id():
    root = ET.fromstring(
        '<Statute xmlns:lims="http://justice.gc.ca/lims"><Body><Section lims:id="77"><Label>1</Label>'
        "<Mystery/></Section></Body></Statute>"
    )
    with pytest.raises(NotImplementedError, match=r"<Mystery>.*nearest id 77"):
        Parser(root).parse()


@pytest.mark.parametrize(
    "ref,expected",
    [
        ("B-1.01", ("B-1.01", "eng/acts/B-1.01.xml")),
        ("https://laws-lois.justice.gc.ca/eng/acts/P-24.501/index.html", ("P-24.501", "eng/acts/P-24.501.xml")),
        ("SOR/2002-184", ("SOR/2002-184", "eng/regulations/SOR-2002-184.xml")),
        ("SOR-2002-184", ("SOR/2002-184", "eng/regulations/SOR-2002-184.xml")),
        ("C.R.C., c. 870", ("C.R.C., c. 870", "eng/regulations/C.R.C.,_c._870.xml")),
    ],
)
def test_resolve(ref, expected):
    _kind, document_id, path, _pin = resolve(ref)
    assert (document_id, path) == expected


def test_resolve_rejects_other_jurisdictions():
    for ref in ("uksi/2017/752", "Regulation (EU) 2023/1114", "COBS 4.12A.1", "FFFS 2017:2"):
        with pytest.raises(UnresolvableReference):
            resolve(ref)


def test_gateway_serves_the_slice(parsed, tmp_path, monkeypatch):
    from gateway import verbs
    from gateway.adapters import ca

    _root, data = parsed
    monkeypatch.setattr(ca, "CA_OUTPUT_DIR", tmp_path)
    (tmp_path / "R-7.36.json").write_text(json.dumps(data), encoding="utf-8")
    units = ca.provisions("R-7.36")
    assert ca.unserved_text(data, units) == []
    rows = [u for u in units if "table_row" in u]
    assert rows and all(u["text"] == " | ".join(u["table_row"]["cells"]) for u in rows)
    assert {u["table_row"]["section"] for u in rows} == {"header", "body"}
    got = verbs.get("R-7.36 s 99", source="ca")
    assert got["status"] == "ok" and all(u["status"] == "not_in_force" for u in got["provisions"])
    term = data["definitions"][0]["term"]
    assert verbs.define(term, source="ca")["status"] == "ok"
    quote = verbs.validate("R-7.36", quote="registered payment service provider", provision="section 99", source="ca")
    assert quote["result"]["quote_found"] is True
    # a table's caption and title are served once, as a unit just before its first row
    notes = [u for u in units if u["id"].endswith("-caption")]
    assert [u["text"].split()[:2] for u in notes] == [["PART", "1"], ["PART", "2"]]
    assert units.index(notes[0]) + 1 < units.index(notes[1])
