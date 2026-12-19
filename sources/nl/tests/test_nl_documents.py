"""Whole-document verification of every ingested Dutch instrument (marker `documents`).

Run when adding or re-checking a document:
    .venv/bin/python -m pytest sources/nl -m documents -n auto
Each case needs the cached toestand under source_documents/nl/ (ingest it with
scripts/ingest_nl_cli.py) and skips cleanly without it. Spot-checked strings were
read off the real toestand named in `toestand_id`; if BWB amends the provision
the test says so rather than passing quietly.
"""

import json

import pytest

from common.invariants import check_nl_document
from common.paths import SOURCE_DIR
from gateway.adapters import nl as nl_adapter
from sources.nl import bwb, export

pytestmark = pytest.mark.documents

# bwbr -> (provisions that must exist: (label, substring of its text), minimum article count)
SPOT = {
    "BWBR0020368": (
        [
            ("artikel 3:17, eerste lid", "beheerste en integere uitoefening"),
            ("artikel 1:5, onderdeel a", "uitgifte van betaalinstrumenten"),
            ("artikel 1:31", "Vervallen"),
            ("artikel 2:62a", "klasse 1-bijkantoor"),
        ],
        1600,
    ),
    "BWBR0024282": (
        [
            ("artikel 3, eerste lid", "verricht ter voorkoming van witwassen en financieren van terrorisme cliëntenonderzoek"),
            ("artikel 2a, eerste lid", "meldt zij verrichte of voorgenomen ongebruikelijke transacties"),
        ],
        110,
    ),
    "BWBR0020421": ([("artikel 1", "In dit besluit en de daarop berustende bepalingen wordt verstaan onder:")], 480),
    "BWBR0020420": ([("artikel 3", "Vervallen")], 270),
    "BWBR0020537": ([("artikel 1, eerste alinea", "In deze regeling wordt verstaan onder:")], 35),
}


def _cached(bwbr):
    xml = SOURCE_DIR / "nl" / f"{bwbr}.xml"
    if not xml.exists():
        pytest.skip(f"{xml} not fetched (scripts/ingest_nl_cli.py {bwbr})")
    return xml


@pytest.mark.parametrize("bwbr", SPOT)
def test_document_is_complete_and_says_what_it_is(bwbr):
    xml = _cached(bwbr)
    data = export.to_json(xml)
    units = nl_adapter._build(data, bwbr)
    assert check_nl_document(bwb.load(xml), data, units) == []
    doc = data["document"]
    assert doc["language"] == "nl" and doc["id"] == bwbr and data["definitions"] == []
    assert doc["toestand"]["toestand_id"].endswith(f"/{doc['toestand']['valid_from']}/0") or doc["toestand"]["toestand_id"] == ""
    spot, minimum = SPOT[bwbr]
    assert len(data["articles"]) >= minimum
    for label, needle in spot:
        text = " ".join(u["text"] for u in units if u["label"] == label)
        assert needle in text, f"{bwbr}: {label!r} no longer contains {needle!r}"


@pytest.mark.parametrize("bwbr", SPOT)
def test_written_output_matches_a_fresh_parse(bwbr):
    """output/nl/<id>.json is a regenerable cache: it must equal what the cached toestand parses to now."""
    from common.paths import OUTPUT_DIR

    out = OUTPUT_DIR / "nl" / f"{bwbr}.json"
    xml = _cached(bwbr)
    if not out.exists():
        pytest.skip(f"{out} not written")
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(json.dumps(export.to_json(xml)))


def test_footnote_and_graphics_of_the_uitvoeringsregeling():
    data = export.to_json(_cached("BWBR0020537"))
    # five footnotes; their printed numbers restart in each bijlage, the ids (noot-N) do not
    assert [n["number"] for n in data["footnotes"]] == ["1", "2", "1", "2", "3"]
    assert [n["id"] for n in data["footnotes"]] == [f"noot-{i}" for i in range(1, 6)]
    assert len(data["graphics_omitted"]) == 1
    units = nl_adapter._build(data, "BWBR0020537")
    assert any("[noot 1]" in u["text"] for u in units) and any(u["region"] == "footnote" for u in units)


def test_no_two_nodes_share_a_citation_in_any_document():
    for bwbr in SPOT:
        data = export.to_json(_cached(bwbr))
        units = nl_adapter._build(data, bwbr)
        assert check_nl_document(bwb.load(_cached(bwbr)), data, units) == []  # includes "label is shared by"


def test_fixed_citations_of_the_wft():
    dated = SOURCE_DIR / "nl" / "BWBR0020368@2026-09-29.xml"
    data = export.to_json(dated if dated.exists() else _cached("BWBR0020368"))
    units = {u["id"]: u for u in nl_adapter._build(data, "BWBR0020368")}
    labels = {u["label"] for u in units.values()}
    assert 'artikel 1:1, onder "aanbieden", onderdeel a' in labels  # definition + its list
    assert "artikel 1:6, derde lid, onder 1°" in labels  # numbered top-level item: onder, not onderdeel
    assert "artikel 1:5a, tweede lid, onderdeel l, tweede alinea, onder 1°" in labels  # list after an intervening al
    assert 'artikel 1:111, eerste lid, onder "variabele beloning"' in labels  # keyless definition items
    # the repealed and the re-inserted 3:267d: told apart by date, in ids and labels
    arts = {a["id"]: a for a in data["articles"]}
    assert arts["artikel-3:267d@2019-01-01"]["type"] == "vervallen" and arts["artikel-3:267d@2019-01-01"]["ceases"] == "2019-01-01"
    assert arts["artikel-3:267d"]["label"] == "artikel 3:267d" and "artikel 3:267d (vervallen per 2019-01-01)" in labels
    assert not any("-dup" in i for i in arts)
    assert "bijlage 2, divisie 1" in labels and not any("divisie, divisie" in label for label in labels)

    # These status and text assertions were checked against the 2026-09-29 source markup.
    expected = "http://wetten.overheid.nl/id/BWBR0020368/2026-09-29/0"
    if data["document"]["toestand"]["toestand_id"] != expected:
        return
    units = {u["label"]: u for u in units.values()}
    nested = units["artikel 3:17, tweede lid, onderdeel b, onder 1°"]
    assert nested["text"] == "belangenverstrengeling;"
    assert "artikel 3:17, tweede lid, onderdeel b" in nested["ancestor_refs"]
    assert "artikel 3:17, tweede lid" in nested["ancestor_refs"]
    pending = units["artikel 2:62a"]
    assert pending["status"] == "nog_niet_in_werking" and pending["in_force_from"] == "2027-01-11"
    repealed = units["artikel 3:267d (vervallen per 2019-01-01)"]
    assert repealed["text"] == "Vervallen" and repealed["status"] == "vervallen"
    assert repealed["ceases"] == "2019-01-01"
    table = units["artikel 1:81, tweede lid, tabel 1"]
    assert table["text"].startswith("Categorie | Basisbedrag | Minimumbedrag | Maximumbedrag\n")
    assert "artikel 1:81, tweede lid" in table["ancestor_refs"]
    assert data["footnotes"] == []  # this Wft toestand contains no footnotes to inspect


def test_fixed_citations_of_the_besluiten_and_regeling():
    bgfo = {u["label"] for u in nl_adapter._build(export.to_json(_cached("BWBR0020421")), "BWBR0020421")}
    assert "artikel 7, tabel 1" in bgfo and "artikel 1, onder \"afsluitprovisie\", onder 1°" in bgfo
    assert not any(", alinea 1" in label and "tabel" in label for label in bgfo)
    wwft = export.to_json(_cached("BWBR0024282"))
    assert wwft["annexes"][0]["number"] == "" and wwft["annexes"][0]["label"] == "bijlage"
    ur = export.to_json(_cached("BWBR0020537"))
    dashes = [u["label"] for u in nl_adapter._build(ur, "BWBR0020537") if "gedachtestreepje" in u["label"]]
    assert any(label.endswith("gedachtestreepje 1") for label in dashes) and not any(label.endswith("gedachtestreepje 12") for label in dashes)
    labels = [n["label"] for n in ur["footnotes"]]
    assert labels[:3] == ["noot 1, bijlage A", "noot 2, bijlage A", "noot 1, bijlage B"]
    assert export.to_json(_cached("BWBR0020537"))["closing"].endswith("De Minister van Financiën, G. Zalm")


@pytest.mark.parametrize("bwbr", SPOT)
def test_matches_the_official_html(bwbr):
    """Independent rendering of the same toestand (sources/nl/verify_html.py): every served article's words, in
    order, equal wetten.overheid.nl's. Skips until the page is cached (visible Chrome; the site refuses scripts)."""
    from sources.nl import verify_html

    xml = _cached(bwbr)
    page = verify_html.html_path(bwbr)
    if not page.exists():
        pytest.skip(f"no wetten.overheid.nl page cached for {bwbr} (python -m sources.nl.verify_html --browser {bwbr})")
    data = export.to_json(xml)
    report = verify_html.compare(data, page.read_text(encoding="utf-8", errors="replace"), verify_html.pending_labels(xml))
    assert report["compared"] and not report["mismatches"], report["mismatches"][:5]
    assert not report["not_in_html"] and not report["only_in_html"], (report["not_in_html"][:5], report["only_in_html"][:5])
