"""A bare provision number and "SI yyyy/n" citations on UK instruments (#120, #121); tiny synthetic documents."""

import json

import pytest

from gateway import verbs
from gateway.adapters import uk as uk_adapter

from conftest import only_adapters


def _doc(kind, number, extra=()):
    articles = [{"id": f"{kind}-{n}", "label": f"{kind} {n}", "number": n, "title": f"T{n}",
                 "paragraphs": [{"id": f"{kind}-{n}-1", "label": f"{kind} {n}(1)", "text": f"text of {kind} {n}"}]}
                for n in (*extra, "3", "73ZA")]
    return {"document": {"source_url": f"https://www.legislation.gov.uk/{number}"}, "articles": articles, "annexes": []}


@pytest.fixture(params=["off", ""], ids=["json", "index"])
def held(monkeypatch, tmp_path, request):
    uk = tmp_path / "uk"
    uk.mkdir()
    for slug, doc in {"uksi-2005-1529": _doc("article", "uksi/2005/1529"),
                      "uksi-2017-692": _doc("regulation", "uksi/2017/692"),
                      "ukpga-2000-8": _doc("section", "ukpga/2000/8"),
                      "uksi-2026-1219": _doc("regulation", "uksi/2026/1219"),
                      "uksi-2020-5": {**_doc("regulation", "uksi/2020/5"), "articles": _doc("regulation", "x")["articles"]
                                      + _doc("article", "x")["articles"]}}.items():
        (uk / f"{slug}.json").write_text(json.dumps(doc))
    monkeypatch.setattr(uk_adapter, "UK_OUTPUT_DIR", uk)
    only_adapters(monkeypatch, "uk", "ie")
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "index" / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    monkeypatch.setenv("LEX_INDEX", request.param)


def first(answer):
    assert answer["status"] == "ok", answer
    return answer["provisions"][0]["id"]


def test_a_bare_number_is_the_instruments_own_kind(held):
    # Order, Regulations, Act: the same number inside the reference already worked, the explicit argument did not
    for ref, bare, want in (("uksi/2005/1529", "73ZA", "article-73ZA-1"), ("uksi/2017/692", "3", "regulation-3-1"),
                            ("ukpga/2000/8", "3", "section-3-1")):
        assert first(verbs.get(ref, provision=bare)) == want
        assert verbs.validate(ref, provision=bare)["result"]["exists"] is True
    assert verbs.get("uksi/2017/692", provision="999")["status"] == "not_found"


def test_a_bare_number_two_kinds_hold_is_ambiguous_never_picked(held):
    for answer in (verbs.get("uksi/2020/5", provision="3"), verbs.validate("uksi/2020/5", provision="3")):
        assert answer["status"] == "ambiguous"
        assert answer["result"]["candidates"] == ["article 3", "regulation 3"]


@pytest.mark.parametrize("written", ["SI 2026/1219", "S.I. 2026/1219", "SI 2026 No. 1219", "s.i. 2026 no 1219"])
def test_si_forms_resolve_to_uksi_with_or_without_a_provision(held, written):
    assert first(verbs.get(f"{written} reg 3")) == "regulation-3-1"
    assert verbs.get(written)["provisions"][0]["document_id"] == "uksi/2026/1219"
    assert verbs.validate(f"{written} reg 3")["result"]["exists"] is True
    found = verbs.search(f"{written} reg 3", mode="auto", source="uk")
    assert found["result"]["answered_by"] == "citation"


def test_an_si_not_held_is_not_cached_and_other_series_never_match_uksi(held):
    for ref in ("SI 2026/9999 reg 3", "SSI 2026/1219 reg 3", "WSI 2026/1219", "SR 2026/1219"):
        assert verbs.get(ref)["status"] == "not_cached", ref
    assert "ssi/2026/1219" in verbs.get("SSI 2026/1219")["error"]


def test_ireland_does_not_read_a_uk_year_number_as_its_number_year():
    from sources.ie import resolve as ie

    with pytest.raises(ie.UnresolvableReference):
        ie.resolve("SI 2026/1219")  # was read as S.I. 1219 of 2026
    assert ie.resolve("S.I. 6/2018").number == "6"
