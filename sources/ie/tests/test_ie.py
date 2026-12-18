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
from sources.ie.resolve import ALIASES, AMBIGUOUS_TITLES, UnresolvableReference, resolve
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
        "Data Protection Act 2018",  # also a UK Act: needs "(Ireland)"
        "",
    ],
)
def test_resolve_refuses_what_it_cannot_serve(reference):
    with pytest.raises(UnresolvableReference):
        resolve(reference)


def test_aliases_resolve_to_their_numbers():
    assert {resolve(name + (" (Ireland)" if name in AMBIGUOUS_TITLES else "")).id for name in ALIASES} == {
        "act/2010/6", "act/2018/7", "act/2013/26", "act/2021/3", "si/2018/6", "si/2011/183",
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
        return xml

    monkeypatch.setattr(fetch_module, "_download", download)
    path = fetch_module.fetch("act/2021/3")
    assert path.name == "act-2021-3.enacted.xml" and path.read_bytes() == xml
    # a second call is served from the cache and never asks the revised host again
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("cached"))
    assert fetch_module.fetch("act/2021/3") == path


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
    assert gate(ACT_ENACTED, enacted) == []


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
