"""Per-change tests for sources/ie: a handful, on one small real fixture per shape.

Whole-document checks over every fetched instrument are in test_documents.py (the `documents`
tier). What is here: the reference resolver, the cache/fallback rules of fetch, the shape of the
parsed output, and the mutation nets (a dropped, moved or reordered provision must fail the gate).
"""

import copy
import json
import urllib.error

import pytest

from sources.ie import fetch as fetch_module
from sources.ie.levels import Item, build
from sources.ie.resolve import ALIASES, UnresolvableReference, resolve
from sources.ie.tests.conftest import ACT_ENACTED, ACT_REVISED, SI, gate

# ---------------------------------------------------------------------------- resolve


@pytest.mark.parametrize(
    "reference,slug",
    [
        ("act/2010/6", "act-2010-6"),
        ("si/2018/6", "si-2018-6"),
        ("act/2010/6@enacted", "act-2010-6@enacted"),
        ("S.I. No. 6 of 2018", "si-2018-6"),
        ("SI 183/2011", "si-2011-183"),
        ("Act 6 of 2010", "act-2010-6"),
        ("https://revisedacts.lawreform.ie/eli/2010/act/6/revised/en/xml", "act-2010-6"),
        ("https://www.irishstatutebook.ie/eli/2010/act/6/section/25/enacted/en/html", "act-2010-6@enacted"),
        ("http://www.irishstatutebook.ie/2010/en/act/pub/0006/index.html", "act-2010-6"),
        ("https://www.irishstatutebook.ie/eli/2025/si/80/made/en/pdf", "si-2025-80"),
        ("Data Protection Act 2018", "act-2018-7"),
        ("Data Protection Act 2018 (Ireland)", "act-2018-7"),
    ],
)
def test_resolve(reference, slug):
    assert resolve(reference).slug == slug


@pytest.mark.parametrize(
    "reference",
    [
        "https://www.legislation.gov.uk/uksi/2017/752",
        "https://eur-lex.europa.eu/eli/reg/2023/1114/oj",
        "https://example.com/eli/2010/act/6/enacted",
        "https://www.irishstatutebook.ie/eli/2018/si/6/revised/en/html",  # S.I.s are never revised
        "https://www.irishstatutebook.ie/eli/2018/si/6/enacted/en/html",
        "https://www.irishstatutebook.ie/eli/2010/act/6/2020-01-01/en/xml",  # no point-in-time
        "https://www.irishstatutebook.ie/eli/2010/act/6/enacted/ga/xml",
        "Payment Services Regulations",
        "",
    ],
)
def test_resolve_refuses_what_it_cannot_serve(reference):
    with pytest.raises(UnresolvableReference):
        resolve(reference)


def test_aliases_resolve_to_their_numbers():
    assert {resolve(name).id for name in ALIASES} == {
        "act/2010/6", "act/2018/7", "act/2013/26", "act/2021/3", "si/2018/6", "si/2011/183",
        "si/2024/607", "si/2017/375", "act/2023/5",
    }


# ---------------------------------------------------------------------------- fetch


def _not_found(url):
    raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


def test_fetch_falls_back_to_the_enacted_text_when_no_revision_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    xml = ACT_ENACTED.read_bytes()

    def download(url):
        if "revisedacts" in url:
            _not_found(url)
        return b"%PDF-stub %%EOF" if url.endswith("/pdf") else xml

    monkeypatch.setattr(fetch_module, "_download", download)
    path = fetch_module.fetch("act/2021/3")
    assert path.name == "act-2021-3.enacted.xml" and path.read_bytes() == xml
    # a second call is served from the cache and never asks the revised host again
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("cached"))
    assert fetch_module.fetch("act/2021/3") == path


def test_fetching_the_enacted_text_does_not_stand_in_for_the_revised_id(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    enacted, revised = b"<act>enacted</act>", b"<act>revised</act>"
    calls = []

    def download(url):
        calls.append(url)
        return revised if "revisedacts" in url else enacted

    monkeypatch.setattr(fetch_module, "_download", download)
    assert fetch_module.fetch("act/2010/6@enacted").read_bytes() == enacted
    path = fetch_module.fetch("act/2010/6")
    assert path.name == "act-2010-6.revised.xml" and path.read_bytes() == revised
    assert any("revisedacts" in url for url in calls)


def test_fetch_never_caches_an_error_page(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "_download", lambda url: b"<html>Service unavailable</html>")
    with pytest.raises(fetch_module.FetchFailed):
        fetch_module.fetch("act/2010/6")
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------- levels


def test_marker_tree_nests_by_marker_kind_not_by_position():
    items = [Item(text=t) for t in (
        "(1) A person shall—",
        "(a) do this,",
        "(i) first,",
        "(ii) second,",
        "(b) do that, or",
        "(2) Another rule.",
    )]
    paragraphs, _, warnings, gaps = build("SEC9", "section 9", items)
    assert not warnings and not gaps
    assert [p.number for p in paragraphs] == ["1", "2"]
    assert [pt.key for pt in paragraphs[0].points] == ["a", "b"]
    assert [pt.key for pt in paragraphs[0].points[0].sub_points] == ["i", "ii"]
    assert paragraphs[0].points[0].sub_points[1].label == "section 9(1)(a)(ii)"


# ---------------------------------------------------------------------------- output shape


def _flat(paragraphs):
    out = []

    def walk(node):
        out.append(node)
        for child in getattr(node, "points", []) + getattr(node, "sub_points", []):
            walk(child)

    for paragraph in paragraphs:
        walk(paragraph)
    return out


def test_builder_ids_connectors_closing_text_and_omitted_shells():
    items = [
        Item(text="Where a person—"),
        Item(text="(a) does x;"), Item(text="and"),
        Item(text="(b) does y,"),
        Item(text="the Bank may act."),
        Item(text="(2) [repealed]", amendments=["note"]),
        Item(text="(3)"),
    ]
    paragraphs, _, warnings, _ = build("SEC9", "section 9", items)
    ids = [n.id for n in _flat(paragraphs)]
    assert warnings == [] and len(ids) == len(set(ids)) and "SEC9" not in ids  # the lead has its own id
    lead = paragraphs[0]
    assert [p.key for p in lead.points] == ["a", "b"]
    assert lead.points[0].text == "does x; and"          # the connector stays with the item it follows
    assert lead.trailing_text == "the Bank may act."    # closing words are trailing_text, not a point
    assert not [n for n in _flat(paragraphs) if n.text in ("and", "or")]


def test_a_list_with_a_quote_in_its_lead_is_not_an_amending_quotation():
    # "inserting the appropriate information" is not an amendment; it must not swallow (a)/(b)
    items = [
        Item(text="(1) The texts are the following, inserting the appropriate information:", indent=0.5),
        Item(text="(a) in respect of x: \u201cWarning one\u201d;", indent=1.5),
        Item(text="(b) in respect of y: \u201cWarning two\u201d.", indent=1.5),
        Item(text="(2) Regulation 4 is substituted by the following:", indent=0.5),
        Item(text="\u201c4. Text.\u201d", indent=1.0),
    ]
    paragraphs, _, warnings, _ = build("REG1", "Regulation 1", items)
    assert warnings == [] and [p.number for p in paragraphs] == ["1", "2"]
    assert [q.key for q in paragraphs[0].points] == ["a", "b"]
    assert paragraphs[1].points[0].id.endswith("-q1")


def test_schedule_sub_items_nest_under_their_paragraph():
    from common.schema import Point
    from sources.ie.levels import nest_schedule_items

    flat = [Point(id="", key=k, text=t, label="Schedule") for k, t in [
        ("3", "3. Execution:"), ("a", "(a) direct debits;"), ("b", "(b) cards."), ("4", "4. Other."),
    ]]
    top = nest_schedule_items(flat, "SCHED", "Schedule", [0])
    assert [t.key for t in top] == ["3", "4"] and [c.label for c in top[0].sub_points] == [
        "Schedule, paragraph 3(a)", "Schedule, paragraph 3(b)"]
    assert top[0].text == "Execution:"


def test_amendment_type_follows_the_note_and_disagreement_is_counted():
    from sources.ie.amendments import ChangeTracker, note_type

    assert [note_type(n) for n in ("Inserted (1.1.2020) by x", "Substituted Deleted (1.1.2020)",
                                    "Deleted (1.1.2020)", "Repealed (1.1.2020)", "Commenced")] == [
        "addition", "substitution", "repeal", "repeal", None]
    tracker = ChangeTracker({"1": "Inserted (1.1.2020) by x", "2": "no verb here"})
    assert tracker._amendment("1", "subs").type == "addition" and tracker.disagreements == {"1": ("substitution", "addition")}
    assert tracker._amendment("2", "subs").type == "substitution"


def test_si_source_typos_are_repaired_only_where_the_pdf_shows_the_correction():
    from sources.ie.sihtml import Block, repair_blocks

    def block(text):
        b = Block()
        b.text = text
        return b

    blocks = [block("on 25st March, 2025 vis--vis anti- corruption 0.5,where (i)the name"), block("on 1st May 2nd June")]
    pdf = "on 25th March, 2025 vis-\u00e0-vis anti\u2010corruption 0.5, where (i) the name"
    repairs = repair_blocks(blocks, pdf)
    assert blocks[0].text == "on 25th March, 2025 vis-\u00e0-vis anti-corruption 0.5, where (i) the name"
    assert blocks[1].text == "on 1st May 2nd June" and {r["rule"] for r in repairs} == {
        "ordinal", "lost_letter", "hyphen_space", "punctuation_space", "marker_space"}
    assert repair_blocks([block("25st March")], "") == []  # nothing is changed without evidence


def test_a_line_opening_with_a_decimal_is_not_a_regulation_heading():
    from sources.ie.sihtml import _REG_RE

    assert not _REG_RE.match("1.3(a) of the Minimum Competency Code;")  # a line of S.I. 2017/391 text
    for heading in ("2A. (1) In this", "12.(1) Where", "12. The Bank", "76 (1) An investment firm"):
        assert _REG_RE.match(heading), heading
    # a digit straight after the dot ("3.2021") is deliberately not a heading: it reads as a decimal
    assert not _REG_RE.match("3.2021 per cent of the amount")


def test_a_repair_does_not_read_stale_offsets_after_an_earlier_repair_in_the_block():
    from sources.ie.sihtml import Block, repair_blocks

    block = Block()
    block.text = "the companys internal rule (i)where it applies"
    repair_blocks([block], "the company\u2019s internal rule (i) where it applies")
    assert block.text == "the company\u2019s internal rule (i) where it applies"


def test_the_gate_names_duplicate_ids_bare_connectors_and_stray_marks(act):
    broken = copy.deepcopy(act)
    paragraph = broken["articles"][0]["paragraphs"][0]
    paragraph["id"] = broken["articles"][0]["id"]
    paragraph["text"] = "means the >Criminal Justice Act 25st"
    paragraph["points"].append({**copy.deepcopy(paragraph["points"][0] if paragraph["points"] else paragraph),
                                "id": "X-u1", "key": "", "text": "and", "points": [], "sub_points": []})
    from sources.ie.invariants import check_shape

    text = " ".join(check_shape(broken))
    assert "duplicate ids" in text and "connector" in text and "stray '>'" in text and "ordinals" in text


def test_revised_act_shape(act):
    doc = act["document"]
    assert (doc["version"], doc["authoritative"], doc["language"]) == ("revised", False, "en")
    assert doc["updated_to"] == "2026-08-10" and doc["notice"]
    assert [a["label"] for a in act["articles"]] == [f"section {n}" for n in range(1, 6)]
    # defined terms are extracted from section 2 and used elsewhere in the instrument
    assert any(d["term"] == "money laundering" for d in act["definitions"])
    assert act["footnotes"] and act["annexes"][0]["id"] == "SCHED2"
    assert act["parse_notes"]["warnings"] == []
    assert gate(ACT_REVISED, act) == []


def test_enacted_act_keeps_quoted_amending_text_out_of_the_numbering(enacted):
    doc = enacted["document"]
    assert (doc["version"], doc["authoritative"], doc["updated_to"]) == ("as_made", True, None)
    quoted = [p for a in enacted["articles"] for p in _walk(a) if p["id"].count("-q")]
    assert quoted and all(p["key"] == "" for p in quoted)
    # text quoted from another instrument is never mined for this instrument's definitions
    assert not any("Fifth Money Laundering Directive" == d["term"] for d in enacted["definitions"])
    # This abbreviated fixture cannot contain all registry entries of the full Act.
    assert gate(ACT_ENACTED, enacted) == ["defects: Act stray > repairs differ from the registry"]


def test_statutory_instrument_shape(si):
    doc = si["document"]
    assert (doc["version"], doc["authoritative"], doc["id"]) == ("as_made", True, "si/2025/80")
    assert [a["label"] for a in si["articles"]][:2] == ["Regulation 1", "Regulation 2"]
    assert si["articles"][1]["paragraphs"][0]["label"] == "Regulation 2(1)"
    assert si["structure"] and si["contents"] is not None
    assert gate(SI, si) == []


def _walk(node):
    for key in ("paragraphs", "points", "sub_points"):
        for child in node.get(key, []):
            yield child
            yield from _walk(child)


# ---------------------------------------------------------------------------- mutation nets


def _drop_article(data):
    del data["articles"][2]


def _swap_articles(data):
    data["articles"][1], data["articles"][2] = data["articles"][2], data["articles"][1]


def _swap_paragraphs(data):
    article = next(a for a in data["articles"] if len(a["paragraphs"]) > 1)
    article["paragraphs"][0], article["paragraphs"][1] = article["paragraphs"][1], article["paragraphs"][0]


def _drop_a_sentence(data):
    article = next(a for a in data["articles"] if a["paragraphs"] and len(a["paragraphs"][0]["text"].split()) > 8)
    words = article["paragraphs"][0]["text"].split()
    article["paragraphs"][0]["text"] = " ".join(words[:2] + words[5:])


MUTATIONS = [_drop_article, _swap_articles, _swap_paragraphs, _drop_a_sentence]


@pytest.mark.parametrize("mutation", MUTATIONS, ids=lambda m: m.__name__)
@pytest.mark.parametrize("fixture,path", [("act", ACT_REVISED), ("si", SI)])
def test_the_gate_catches_a_dropped_moved_or_reordered_provision(request, fixture, path, mutation):
    data = copy.deepcopy(request.getfixturevalue(fixture))
    mutation(data)
    assert gate(path, data), f"{mutation.__name__} went unnoticed in the {fixture} fixture"


def test_si_gate_catches_invented_words(si):
    data = copy.deepcopy(si)
    data["articles"][0]["paragraphs"][0]["text"] += " The Bank may waive any requirement of these Regulations."
    assert gate(SI, data)


# ---------------------------------------------------------------------------- gateway adapter


def test_gateway_adapter_serves_version_and_every_word(tmp_path, monkeypatch, act, si):
    from gateway.adapters import ie

    monkeypatch.setattr(ie, "IE_OUTPUT_DIR", tmp_path)
    (tmp_path / "act-2010-6.json").write_text(json.dumps(act), encoding="utf-8")
    (tmp_path / "si-2025-80.json").write_text(json.dumps(si), encoding="utf-8")
    assert ie.documents() == ["act/2010/6", "si/2025/80"]
    assert ie.resolve("S.I. No. 80 of 2025") == ("si/2025/80", None)
    assert ie.resolve("uksi/2017/752") is None and ie.resolve("COBS 4.12A.1") is None
    units = ie.provisions("act/2010/6")
    assert {u["authoritative"] for u in units} == {False} and units[0]["version"] == "revised"
    assert "section 2(1)" in {u["label"] for u in units}
    for doc_id, data in (("act/2010/6", act), ("si/2025/80", si)):
        assert ie.unserved_text(data, ie.provisions(doc_id)) == []
    assert any(d["term"] == "money laundering" for d in ie.definitions("act/2010/6"))
    assert ie.provisions("zz9999") is None


def test_ambiguous_commencement_does_not_set_a_date():
    from sources.ie.commencement import apply_explicit_commencements

    target = {"number": "5", "in_force_from": "", "paragraphs": []}
    commencement = {"number": "1", "title": "Citation and commencement", "paragraphs": [
        {"text": "These Regulations other than Regulation 5 shall come into operation on 1 July 2024.", "points": []},
        {"text": "Regulation 5 shall come into operation on a day appointed by the Minister.", "points": []},
    ]}
    apply_explicit_commencements([commencement, target])
    assert not target["in_force_from"]


def test_a_plural_list_of_regulations_with_one_date_sets_each():
    from sources.ie.commencement import apply_explicit_commencements

    targets = [{"number": n, "in_force_from": "", "paragraphs": []} for n in ("5", "6", "7")]
    commencement = {"number": "1", "title": "Citation and commencement", "paragraphs": [
        {"text": "Regulations 5 and 6 shall come into operation on 1 January 2024.", "points": []},
    ]}
    apply_explicit_commencements([commencement, *targets])
    assert [t["in_force_from"] for t in targets] == ["2024-01-01", "2024-01-01", ""]
