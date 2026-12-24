"""Annex item labels: built from what the document prints (annex, part/section heading, point as printed), never
from the id's heading-group ordinal or a dash-bullet counter; checked against the source by the gate."""

import copy
from pathlib import Path

from gateway.adapters import eu
from sources.eu.export import to_json
from sources.eu.invariants import check_eu_document

FIXTURE = Path(__file__).parent / "fixtures" / "annex_labels.html"


def _units():
    data = to_json(FIXTURE)
    return data, {u["id"]: u for u in eu._build(data, "x", None)[0]}


def test_item_labels_cite_annex_heading_and_printed_point():
    _, units = _units()
    labels = {i: u["label"] for i, u in units.items() if ".point_" in i}
    assert labels == {
        "anx_II.002.point_1": "Annex II, SECTION A, Services and activities, point (1)",
        "anx_II.002.point_1.point_a": "Annex II, SECTION A, Services and activities, point (1)(a)",
        "anx_II.002.point_1.point_b": "Annex II, SECTION A, Services and activities, point (1)(b)",
        "anx_II.002.point_2": "Annex II, SECTION A, Services and activities, point (2)",
        # a heading that is wholly a parenthesised cross-reference is not cited
        "anx_II.004.point_1": "Annex II, SECTION B, point 1",
        # dash items print no number: position words, marked as position, never "point bullet_1"
        "anx_II.004.point_1.point_bullet_1": "Annex II, SECTION B, point 1, unnumbered item (position 1)",
        "anx_II.004.point_1.point_bullet_2": "Annex II, SECTION B, point 1, unnumbered item (position 2)",
        # "Part C: <title>" is cited as the printed "Part C"
        "anx_II.005.point_bullet_1": "Annex II, Part C, unnumbered item (position 1)",
        "anx_II.005.point_2": "Annex II, Part C, point 2",
        # no heading printed: the annex alone is named
        "anx_III.001.point_a": "Annex III, point (a)",
        # an enclosing Part carries over until a Part replaces it; a numbered group nests under it
        "anx_IV.002.point_1": "Annex IV, PART I, I. Structure, point 1",
        "anx_IV.003.point_2": "Annex IV, PART I, II. Scope, point 2",
        "anx_IV.004.point_3": "Annex IV, PART I, II. Scope, II.1. Detail, point 3",
        "anx_IV.006.point_4": "Annex IV, PART II, III. Remarks, point 4",
        # a Part printed as the annex title line governs the first part's items
        "anx_V.001.point_a": "Annex V, Part I, point (a)",
        "anx_V.002.point_a": "Annex V, Part II, point (a)",
        # a numbered heading printed as prose ("1." then its line) in a wrapper div
        "anx_VI.001.point_a": "Annex VI, 1. Type of form (tick the relevant box), point (a)",
        "anx_VI.001.point_b": "Annex VI, 1. Type of form (tick the relevant box), point (b)",
    }
    assert not any(u["label"] == u["id"] for u in units.values())


def test_the_printed_marker_is_kept_on_annex_items_only():
    data, _ = _units()
    items = data["annexes"][0]["parts"][1]["items"]
    assert [p["marker"] for p in items] == ["(1)", "(2)"]
    assert [p["marker"] for p in items[0]["sub_points"]] == ["(a)", "(b)"]
    assert data["annexes"][0]["parts"][3]["items"][0]["sub_points"][0]["marker"] == "—"
    assert "marker" not in to_json(FIXTURE.parent / "lettered_points.html")["articles"][0]["paragraphs"][0]["points"][0]


def test_the_ids_do_not_change():
    _, units = _units()
    assert "anx_II.004.point_1.point_bullet_2" in units and "anx_III.001.point_a" in units


def test_the_gate_checks_labels_against_the_source():
    html = FIXTURE.read_text(encoding="utf-8")
    data = to_json(FIXTURE)
    assert check_eu_document(html, data) == []

    wrong = copy.deepcopy(data)
    wrong["annexes"][0]["parts"][1]["items"][1]["label"] = "Annex II, SECTION A, point (3)"
    assert any("label" in p for p in check_eu_document(html, wrong))

    ordinal = copy.deepcopy(data)  # the heading-group ordinal shown as an item number
    ordinal["annexes"][0]["parts"][4]["items"][1]["label"] = "Annex II, point 5"
    assert any("label" in p for p in check_eu_document(html, ordinal))

    marker = copy.deepcopy(data)
    marker["annexes"][0]["parts"][1]["items"][0]["marker"] = "(9)"
    assert any("marker" in p for p in check_eu_document(html, marker))

    missing = copy.deepcopy(data)
    missing["annexes"][1]["parts"][0]["items"].clear()
    assert any("item(s) served" in p for p in check_eu_document(html, missing))


def test_the_gate_fails_when_an_enclosing_heading_is_dropped_from_a_label():
    html = FIXTURE.read_text(encoding="utf-8")
    data = to_json(FIXTURE)
    annexes = {a["id"]: a for a in data["annexes"]}
    for annex_id, part, index, dropped in (
        ("anx_IV", 2, 0, "PART I, "),  # the Part above a numbered group
        ("anx_V", 0, 0, "Part I, "),  # the Part printed as the annex title
        ("anx_VI", 0, 0, "1. Type of form (tick the relevant box), "),  # a heading printed as prose
    ):
        broken = copy.deepcopy(data)
        item = {a["id"]: a for a in broken["annexes"]}[annex_id]["parts"][part]["items"][index]
        assert dropped in item["label"], (annex_id, item["label"])
        item["label"] = item["label"].replace(dropped, "")
        assert any("label" in p for p in check_eu_document(html, broken)), annex_id
