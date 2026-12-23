"""The EU runtime gate (`sources/eu/invariants.py`) on the committed real-text fixtures: it passes each one,
catches each kind of damage, and a failing ingest is not served. No fetched data needed."""

import copy
import json
import re
from pathlib import Path

import pytest

import sources.eu.ingest as ingest_module
from sources.eu.export import to_json
from sources.eu.invariants import check_eu_document, eu_source_check
from sources.eu.tests.test_fixture_oracles import ORACLE_NAMES

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name):
    path = FIXTURES / f"{name}.html"
    return path.read_text(encoding="utf-8"), to_json(path)


@pytest.mark.parametrize("name", ORACLE_NAMES)
def test_the_gate_passes_every_fixture(name):
    html, data = _load(name)
    assert check_eu_document(html, data) == []


def test_declared_exclusions_are_counted_in_the_report():
    html, data = _load("consolidated_4mld")
    problems, report = eu_source_check(html, data)
    assert problems == []
    assert report["excluded_words"]["amendment markers"] > 0 and report["words_compared"] > 5000


def _drop_paragraph(html, data):
    del data["articles"][0]["paragraphs"][0]


def _drop_table_cell(html, data):
    data["annexes"][0]["data_table"][1].pop()


def _invent_a_word(html, data):
    data["articles"][0]["paragraphs"][0]["text"] += " invented"


def _swap_two_paragraphs(html, data):
    paragraphs = data["articles"][0]["paragraphs"]
    paragraphs[0], paragraphs[1] = paragraphs[1], paragraphs[0]


def _duplicate_a_unit(html, data):
    data["articles"].append(copy.deepcopy(data["articles"][0]))


def _text_outside_every_unit(html, data):
    return html.replace("</body>", '<p class="mystery">Words no unit holds.</p></body>'), data


def _picture_in_a_unit(html, data):
    return html.replace("</div>", '<img src="formula.png"/></div>', 1), data


def _move_continuation_into_the_previous_point(html, data):
    """The WRONG PLACEMENT this gate once missed: the sentence between two lists glued to the last point above."""
    def walk(node):
        for item in node.pop("interstitial", None) or []:
            owner = [p for p in _points(node) if p["id"] == item["after"]][0]
            owner["trailing_text"] = (owner["trailing_text"] + " " + item["text"]).strip()
            return True
        return any(walk(child) for child in _points(node))
    assert any(walk(paragraph) for paragraph in data["articles"][0]["paragraphs"])


def _delete_the_continuation(html, data):
    data["articles"][0]["paragraphs"][0]["interstitial"] = []


def _points(node):
    return node.get("points") or node.get("sub_points") or []


def _dash_in_prose(html, data):
    data["articles"][0]["paragraphs"][0]["text"] += " \u2014"


def _slash_in_prose(html, data):
    data["articles"][0]["paragraphs"][0]["text"] += " /"


def _generic_frame_text_between_articles(html, data):
    return re.sub(r'(<div[^>]*id="art_3")', r'<p class="oj-normal">Law hidden between articles.</p>\1', html, count=1), data


@pytest.mark.parametrize(
    "fixture, mutate",
    [
        ("wrapper_div_unnumbered_article", _drop_paragraph),
        ("literal_data_table", _drop_table_cell),
        ("wrapper_div_unnumbered_article", _invent_a_word),
        ("wrapper_div_unnumbered_article", _swap_two_paragraphs),
        ("wrapper_div_unnumbered_article", _duplicate_a_unit),
        ("wrapper_div_unnumbered_article", _text_outside_every_unit),
        ("wrapper_div_unnumbered_article", _picture_in_a_unit),
        ("bridging_text_nested", _move_continuation_into_the_previous_point),
        ("duplicate_point_ids", _move_continuation_into_the_previous_point),
        ("duplicate_point_ids", _delete_the_continuation),
        ("wrapper_div_unnumbered_article", _dash_in_prose),
        ("wrapper_div_unnumbered_article", _slash_in_prose),
        ("consolidated_4mld", _generic_frame_text_between_articles),
    ],
    ids=["dropped paragraph", "dropped table cell", "invented word", "swapped paragraphs", "duplicated unit",
         "undeclared frame text", "undeclared picture", "continuation moved into nested point",
         "continuation moved into the point above", "continuation deleted", "stray dash in prose", "stray slash in prose",
         "generic frame text between articles"],
)
def test_the_gate_catches_each_kind_of_damage(fixture, mutate):
    html, data = _load(fixture)
    assert check_eu_document(html, data) == []
    changed = mutate(html, data)
    if changed:
        html, data = changed
    assert check_eu_document(html, data)


def test_two_source_paragraphs_between_the_lists_match_one_joined_continuation():
    """MiFID II Art 58(4) prints two paragraphs between its lists; they are served joined in one continuation."""
    html, _ = _load("duplicate_point_ids")
    block = re.search(r'(  <p class="oj-normal">\s*For the purposes of the first subparagraph.*?</p>)', html, re.S).group(1)
    html = html.replace(block, block + '\n  <p class="oj-normal">A second paragraph between the lists.</p>')
    path = FIXTURES.parent / "_two_between.html"
    try:
        path.write_text(html, encoding="utf-8")
        data = to_json(path)
    finally:
        path.unlink(missing_ok=True)
    (between,) = data["articles"][0]["paragraphs"][0]["interstitial"]
    assert between["text"].endswith("shall mean any of the following: A second paragraph between the lists.")
    assert check_eu_document(html, data) == []


def test_a_declared_exclusion_the_source_does_not_hold_fails():
    html, data = _load("wrapper_div_unnumbered_article")
    assert any("footnote bodies" in p for p in check_eu_document(html, data, declared=("footnote bodies",)))
    assert any("images" in p for p in check_eu_document(html, data, declared=("images",)))


def _ingest_with(monkeypatch, tmp_path, fixture, problems=None):
    ondemand = tmp_path / "ondemand"
    monkeypatch.setattr(ingest_module, "ONDEMAND_DIR", ondemand)
    monkeypatch.setattr(ingest_module, "CONVERSION_INDEX_PATH", tmp_path / "none.json")
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32023R1114")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: (FIXTURES / f"{fixture}.html", None))
    if problems is not None:
        real = ingest_module.eu_source_check
        monkeypatch.setattr(ingest_module, "eu_source_check", lambda *a, **k: (problems, real(*a, **k)[1]))
    return ondemand


def test_a_passing_ingest_is_served_with_its_source_check(monkeypatch, tmp_path):
    ondemand = _ingest_with(monkeypatch, tmp_path, "wrapper_div_unnumbered_article")
    assert ingest_module.ingest("x")["status"] == "ok"
    served = json.loads((ondemand / "32023R1114.json").read_text(encoding="utf-8"))
    assert served["source_check"]["words_compared"] > 0


def test_a_failing_ingest_is_not_served_and_keeps_the_previous_file(monkeypatch, tmp_path):
    ondemand = _ingest_with(monkeypatch, tmp_path, "wrapper_div_unnumbered_article")
    assert ingest_module.ingest("x")["status"] == "ok"
    before = (ondemand / "32023R1114.json").read_text(encoding="utf-8")
    _ingest_with(monkeypatch, tmp_path, "wrapper_div_unnumbered_article", problems=["art_1: a word is missing"])
    result = ingest_module.ingest("x", force=True)
    assert result["status"] == "gate_failed" and "art_1: a word is missing" in result["error"]
    assert result["kept_existing"] is True
    assert (ondemand / "32023R1114.json").read_text(encoding="utf-8") == before
    assert (ondemand / "_failed" / "32023R1114.json").exists()
