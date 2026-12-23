"""Whole-document verification of every fetched Irish instrument (the `documents` tier).

Run with `-m documents` when adding or re-checking an instrument. Each test skips when the
instrument has not been fetched into source_documents/ie/ (scripts/ingest_ie_cli.py fetches it).
"""

import copy
import json

import pytest

from sources.ie.export import to_json
from sources.ie.invariants import check_ie_document
from sources.ie.tests.conftest import IE_SOURCE_DIR

pytestmark = pytest.mark.documents

# file -> (regulations or sections, annexes) as served at the time of writing
DOCUMENTS = {
    "act-2010-6.revised.xml": (221, 4),
    "act-2018-7.revised.xml": (234, 3),
    "act-2013-26.revised.xml": (98, 5),
    "act-2021-3.enacted.xml": (30, 0),
    "si-2018-6.made.html": (145, 1),
    "si-2011-183.made.html": (82, 1),
    "si-2025-80.made.html": (14, 0),
    "si-2025-81.made.html": (420, 9),
    "si-2024-607.made.html": (23, 0),
    "si-2024-147.made.html": (12, 3),
    "si-2017-375.made.html": (148, 5),
    "si-2017-391.made.html": (17, 1),
    "si-2023-10.made.html": (107, 1),
    "act-2023-5.enacted.xml": (98, 0),
}


@pytest.fixture(scope="module", params=DOCUMENTS)
def parsed(request):
    path = IE_SOURCE_DIR / request.param
    if not path.exists():
        pytest.skip(f"{path} not fetched: run scripts/ingest_ie_cli.py")
    return request.param, path, to_json(path)


def test_every_document_passes_its_gate_with_the_expected_counts(parsed):
    name, path, data = parsed
    notes = []
    assert check_ie_document(path, data, notes=notes) == []
    assert (len(data["articles"]), len(data["annexes"])) == DOCUMENTS[name]
    assert data["parse_notes"]["warnings"] == []


def test_every_document_is_served_whole_by_the_gateway_adapter(parsed, tmp_path, monkeypatch):
    from collections import Counter
    from gateway.adapters import ie

    name, _path, data = parsed
    monkeypatch.setattr(ie, "IE_OUTPUT_DIR", tmp_path)
    doc = data["document"]["id"]
    (tmp_path / (doc.replace("/", "-") + ".json")).write_text(json.dumps(data), encoding="utf-8")
    units = ie.provisions(doc)
    assert ie.unserved_text(data, units) == []
    # Closing words belong to the labelled provision and are projected separately.
    labels = Counter(unit["label"] for unit in units if not unit["id"].endswith("-closing"))
    if name == "act-2010-6.revised.xml":
        assert all(count == 1 for count in labels.values())
        assert labels["section 40H(2), expression “personal data”"] == 1
        assert labels["section 24(1), definition of “member” (in relation to the Irish Taxation Institute)"] == 1
    elif name == "si-2025-81.made.html":
        assert all(count == 1 for label, count in labels.items() if label.startswith("Schedule"))
    elif name == "si-2018-6.made.html":
        assert labels["Regulation 12, text block 1"] == 1
        assert all(count == 1 for label, count in labels.items() if label.startswith(("Regulation 12,", "Regulation 13(1),", "Regulation 14(1),")))
    elif name == "si-2024-147.made.html":
        by_label = {unit["label"]: unit for unit in units}
        for label in ("Regulation 5(1)", "Regulation 5(2)", "Regulation 6(3)", "Regulation 6(5)",
                      "Regulation 10(2)", "Regulation 10(2)(a)"):
            assert by_label[label]["in_force_from"] == "2025-07-01"


def test_every_document_gate_catches_a_drop_a_move_and_a_swap(parsed):
    name, path, data = parsed
    n = len(data["articles"])
    for label, mutate in (
        ("drop", lambda d: d["articles"].pop(n // 2)),
        ("move", lambda d: d["articles"].insert(2, d["articles"].pop(n - 2))),
        ("swap", lambda d: d["articles"].__setitem__(slice(1, 3), d["articles"][1:3][::-1])),
    ):
        broken = copy.deepcopy(data)
        mutate(broken)
        assert check_ie_document(path, broken), f"{label} went unnoticed in {name}"


def test_regeneration_is_deterministic(parsed):
    name, path, data = parsed
    assert json.dumps(to_json(path), sort_keys=True) == json.dumps(data, sort_keys=True)


@pytest.mark.network
def test_live_ingest_of_an_act_with_no_revision(tmp_path, monkeypatch):
    from sources.ie import fetch, ingest

    monkeypatch.setattr(fetch, "IE_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest, "IE_OUTPUT_DIR", tmp_path / "out")
    result = ingest.ingest("act/2021/3")
    assert result["status"] == "ok", result
    assert (tmp_path / "src" / "act-2021-3.enacted.xml").exists()


def test_gate_catches_an_unrecorded_or_invented_source_repair(parsed):
    name, path, data = parsed
    broken = copy.deepcopy(data)
    notes = broken["parse_notes"]
    notes["source_repairs"] = notes.get("source_repairs", []) + [
        {"rule": "possessive_apostrophe", "was": "invented", "now": "invented", "where": "nowhere"}]
    assert check_ie_document(path, broken), f"an invented repair went unnoticed in {name}"


def test_gate_catches_a_dropped_declared_repair(parsed):
    name, path, data = parsed
    if not data["parse_notes"].get("source_repairs"):
        pytest.skip("this document has no declared repairs")
    broken = copy.deepcopy(data)
    broken["parse_notes"]["source_repairs"] = broken["parse_notes"]["source_repairs"][1:]
    assert check_ie_document(path, broken), f"a dropped repair went unnoticed in {name}"


def test_gate_catches_a_wrong_picture_account(parsed):
    name, path, data = parsed
    graphics = data["parse_notes"].get("graphics")
    if graphics is None:
        pytest.skip("not an Act")
    broken = copy.deepcopy(data)
    broken["parse_notes"]["graphics"]["decorative"] += 1
    assert check_ie_document(path, broken), f"a wrong picture count went unnoticed in {name}"

@pytest.mark.documents
def test_documented_source_defects_are_checked():
    """Removing either publisher's evidence must make the defect check fail."""
    from sources.ie import source_defects
    from common.paths import SOURCE_DIR

    for name, ext in (("si-2024-607.made", "html"), ("si-2023-10.made", "html"),
                      ("si-2018-6.made", "html"), ("act-2023-5.enacted", "xml")):
        source = SOURCE_DIR / "ie" / f"{name}.{ext}"
        pdf = SOURCE_DIR / "ie" / f"{name}.txt"
        if not source.exists() or not pdf.exists():
            pytest.skip(f"{name} has not been fetched")
        raw, text = source.read_text(), pdf.read_text()
        slug = name.split(".")[0]
        assert not source_defects.check_documented_text(slug, raw, text)
        assert source_defects.check_documented_text(slug, "", text)
        assert source_defects.check_documented_text(slug, raw, "")


def test_act_stray_gt_registry_detects_missing_artefact():
    from sources.ie import source_defects, xmlact
    from sources.ie.sihtml import pdf_text_for

    path = IE_SOURCE_DIR / "act-2021-3.enacted.xml"
    if not path.exists() or not path.with_suffix(".pdf").exists():
        pytest.skip("act/2021/3 has not been fetched")
    root = xmlact.load(path)
    pdf = pdf_text_for(path)
    assert not source_defects.check_act_stray_gt(root, "act-2021-3", pdf)
    assert source_defects.check_act_stray_gt(root, "act-2021-3", "")
    for el in root.iter():
        if el.text and ">Criminal" in el.text:
            el.text = el.text.replace(">Criminal", "Criminal", 1)
            break
    else:
        pytest.fail("expected source artefact was not found")
    assert source_defects.check_act_stray_gt(root, "act-2021-3", pdf)


def test_explicit_commencement_dates_on_target_units():
    path = IE_SOURCE_DIR / "si-2024-147.made.html"
    if not path.exists():
        pytest.skip("si/2024/147 has not been fetched")
    data = to_json(path)
    articles = {a["number"]: a for a in data["articles"]}
    assert articles["5"]["in_force_from"] == "2025-07-01"
    for number, sub in (("6", "3"), ("6", "5"), ("10", "2")):
        target = next(p for p in articles[number]["paragraphs"] if p["number"] == sub)
        assert target["in_force_from"] == "2025-07-01"
    assert not articles["6"]["in_force_from"]
    assert "in_force_from" not in next(p for p in articles["6"]["paragraphs"] if p["number"] == "1")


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
