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
    "BWBR0020537": ([("artikel 1", "In deze regeling wordt verstaan onder:")], 35),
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
