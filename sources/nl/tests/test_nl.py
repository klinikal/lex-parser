"""Default-tier tests for sources/nl: one real-text slice of the Wft, in memory, no network.

Whole-document verification of each ingested instrument is in
test_nl_documents.py (marker `documents`). The ingest-time invariant
(common/invariants.py::check_nl_document) is the proof for a document; here it
is only shown to be clean on the slice and to catch the three ways text goes wrong.
"""

import copy
import xml.etree.ElementTree as ET

import pytest

from common.invariants import check_nl_document
from gateway.verbs import _select
from sources.nl import bwb
from sources.nl.resolve import UnresolvableReference, resolve

REFERENCES = {
    "BWBR0020368": ("BWBR0020368", None),
    "BWBR0020368@2025-01-01": ("BWBR0020368@2025-01-01", None),
    "Wft": ("BWBR0020368", None),
    "Wet op het financieel toezicht": ("BWBR0020368", None),
    "Wft 3:17a": ("BWBR0020368", "artikel 3:17a"),
    "artikel 3:17, tweede lid, onderdeel b Wft": ("BWBR0020368", "artikel 3:17, tweede lid, onderdeel b"),
    "Wwft artikel 23": ("BWBR0024282", "artikel 23"),
    "jci1.3:c:BWBR0020368&artikel=3:17a&lid=2&g=2025-01-01": ("BWBR0020368@2025-01-01", "artikel 3:17a, tweede lid"),
    "https://wetten.overheid.nl/BWBR0020368/2025-01-01/0/Titeldeel3/Artikel3:17a": ("BWBR0020368@2025-01-01", "artikel 3:17a"),
}


@pytest.mark.parametrize("ref", REFERENCES)
def test_resolve(ref):
    _bwbr, slug, pin = resolve(ref)
    assert (slug, pin) == REFERENCES[ref]


@pytest.mark.parametrize("ref", ["", "COBS 4.12A.1", "2017:630", "uksi/2017/752", "Wft banana", "https://example.com/BWBR0020368",
                                 "BWBR0020368@2025-13-01", "jci1.3:c:BWBR0020368&z=2025-01-01"])
def test_resolve_refuses_what_is_not_dutch_or_not_selectable(ref):
    with pytest.raises(UnresolvableReference):
        resolve(ref)


def test_the_slice_maps_to_dutch_citations_and_statuses(slice_data, slice_units):
    assert slice_data["document"]["language"] == "nl"
    by_label = {}
    for u in slice_units:
        by_label.setdefault(u["label"], u)
    # leden are cited with ordinal words, list items as onderdeel / onder
    assert "artikel 3:17, tweede lid, onderdeel b" in by_label
    assert any(label.startswith("artikel 1:21, ") and ", onder " in label for label in by_label)
    # a definition is cited by its term, its list items beneath it; a numbered item is "onder 1°"
    assert not any(", onderdeel 1°" in label for label in by_label)
    arts = {a["number"]: a for a in slice_data["articles"]}
    assert arts["1:31"]["ceases"] and not arts["1:31"]["in_force_from"]
    # repealed and not-yet-in-force provisions are kept, with a status, never dropped
    assert arts["1:31"]["type"] == "vervallen" and arts["1:31"]["paragraphs"][0]["text"] == "Vervallen"
    assert arts["2:62a"]["type"] == "nog_niet_in_werking" and arts["2:62a"]["in_force_from"] == "2027-01-11"
    assert {u["status"] for u in slice_units if u["id"].startswith("artikel-2:62a")} == {"nog_niet_in_werking"}
    # a citation selects the lid and its list items, and nothing from a sibling lid
    selected, _ = _select(slice_units, "artikel 3:17, tweede lid", None)
    assert {u["id"].split("/")[1] for u in selected} == {"lid-2"} and len(selected) > 2
    # the table is flattened (like UK) but kept
    assert any(" | " in u["text"] for u in slice_units if u["id"].startswith("artikel-1:81"))
    # numbers stay strings
    assert all(isinstance(a["number"], str) for a in slice_data["articles"])


DEFINITIONS = """<toestand bwb-id="BWBR1"><wetgeving><wet-besluit><wettekst>
<artikel><kop><nr>1</nr></kop>
<al>In deze wet wordt verstaan onder:</al>
<al><nadruk type="cur">aanbieden:</nadruk> handelen in:</al>
<lijst><li><li.nr>a.</li.nr><al>x;</al></li><li><li.nr>b.</li.nr><al>y.</al></li></lijst>
<al><nadruk type="cur">tweede:</nadruk> iets.</al>
<lijst type="ongemarkeerd"><li><al>kaal;</al></li><li><al>kaler.</al></li></lijst>
<table><title>Tabel 1. Kolommen</title><tgroup><tbody><row><entry><al>a</al></entry></row></tbody></tgroup></table>
</artikel></wettekst></wet-besluit></wetgeving></toestand>"""


def test_definitions_unnumbered_items_and_tables_have_distinct_honest_labels():
    walker = bwb.Walker(ET.fromstring(DEFINITIONS))
    article = walker.article(walker.root.find(".//artikel"))
    found = [article.label] + [p.label for p in article.paragraphs] + [x.label for p in article.paragraphs for x in p.points]
    assert found == [
        "artikel 1", "artikel 1", 'artikel 1, onder "aanbieden"', 'artikel 1, onder "tweede"',
        'artikel 1, onder "aanbieden", onderdeel a', 'artikel 1, onder "aanbieden", onderdeel b',
        "artikel 1, onder \"tweede\", ongemarkeerd onderdeel (positie 1)",
        "artikel 1, onder \"tweede\", ongemarkeerd onderdeel (positie 2)", 'artikel 1, onder "tweede", tabel 1',
    ]
    assert article.paragraphs[1].points[-1].type == "" and article.paragraphs[3 - 1].points[-1].type == "table"


def _mutations(root):
    """(name, mutated copy): text dropped, text injected, a duplicate id."""
    drop = copy.deepcopy(root)
    al = next(a for a in drop.iter("al") if a.text and len(a.text) > 40)
    al.text = al.text[: len(al.text) // 2]
    inject = copy.deepcopy(root)
    next(a for a in inject.iter("al") if a.text).text += " invented"
    return [("dropped", drop), ("injected", inject)]


def test_invariant_is_clean_on_the_slice_and_catches_each_failure(slice_xml, slice_data, slice_units):
    assert check_nl_document(slice_xml, slice_data, slice_units) == []
    # the source text changed after parsing == the output lost / gained words
    for name, mutated in _mutations(slice_xml):
        assert check_nl_document(mutated, slice_data, slice_units), name
    duplicated = slice_units + [dict(slice_units[0])]
    assert any("duplicate unit id" in p for p in check_nl_document(slice_xml, slice_data, duplicated))
    # two nodes under one citation
    clash = [dict(u) for u in slice_units]
    clash[-1]["label"] = next(u["label"] for u in clash if "/lid-" in u["id"] and not u["id"].endswith("/closing") and u["id"] != clash[-1]["id"])
    assert any("is shared by" in p for p in check_nl_document(slice_xml, slice_data, clash))
    # and a unit dropped from what is served
    assert check_nl_document(slice_xml, slice_data, [u for u in slice_units if "lid-2" not in u["id"]])


def test_unknown_element_fails_loud_naming_tag_and_place(slice_xml):
    root = copy.deepcopy(slice_xml)
    art = next(a for a in root.iter("artikel") if a.findtext("kop/nr") == "3:17")
    ET.SubElement(art, "nieuw-element")
    with pytest.raises(NotImplementedError, match=r"nieuw-element.*Artikel3:17"):
        bwb.parse(root)


SRU = """<?xml version="1.0"?><searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>1</numberOfRecords><records><record><recordData>
<gzd xmlns="http://standaarden.overheid.nl/sru" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:overheidbwb="http://standaarden.overheid.nl/bwb/terms/"><originalData><overheidbwb:meta>
<owmskern><dcterms:identifier>BWBR0020368</dcterms:identifier><dcterms:title>Wet op het financieel toezicht</dcterms:title></owmskern>
<bwbipm><overheidbwb:toestand>http://wetten.overheid.nl/id/BWBR0020368/2026-09-29/0</overheidbwb:toestand>
<overheidbwb:geldigheidsperiode_startdatum>2026-09-29</overheidbwb:geldigheidsperiode_startdatum><overheidbwb:geldigheidsperiode_einddatum>9999-12-31</overheidbwb:geldigheidsperiode_einddatum>
<overheidbwb:zichtperiode_startdatum>2026-09-29</overheidbwb:zichtperiode_startdatum><overheidbwb:zichtperiode_einddatum>9999-12-31</overheidbwb:zichtperiode_einddatum></bwbipm></overheidbwb:meta></originalData>
<enrichedData><overheidbwb:locatie_toestand>https://repository.officiele-overheidspublicaties.nl/bwb/BWBR0020368/2026-09-29_0/xml/BWBR0020368_2026-09-29_0.xml</overheidbwb:locatie_toestand></enrichedData></gzd></recordData></record></records></searchRetrieveResponse>"""


def test_ingest_end_to_end_offline_records_which_toestand_was_served(tmp_path, monkeypatch):
    import json

    from sources.nl import fetch, ingest
    from sources.nl.tests.conftest import FIXTURE

    asked = []

    def download(url):
        asked.append(url)
        return SRU.encode() if "zoekservice" in url else FIXTURE.read_bytes()

    monkeypatch.setattr(fetch, "_download", download)
    monkeypatch.setattr(fetch, "NL_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest, "NL_OUTPUT_DIR", tmp_path / "out")
    result = ingest.ingest("Wft", date="2026-10-01")
    assert result["status"] == "ok" and result["id"] == "BWBR0020368@2026-10-01", result
    assert "geldigheidsdatum=2026-10-01" in asked[0].replace("%3D", "=") or "2026-10-01" in asked[0]
    toestand = json.loads((tmp_path / "out" / "BWBR0020368@2026-10-01.json").read_text(encoding="utf-8"))["document"]["toestand"]
    assert toestand["geldigheidsdatum"] == "2026-10-01" and toestand["geldigheid_start"] == "2026-09-29" and toestand["zichtdatum"]
    assert ingest.ingest("Wft", date="2026-10-01")["status"] == "ok" and len(asked) == 2  # cached: no second download
