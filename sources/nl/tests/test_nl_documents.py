"""Whole-document verification of every ingested Dutch instrument (marker `documents`).

Run when adding or re-checking a document:
    .venv/bin/python -m pytest sources/nl -m documents -n auto
Each case needs the cached toestand under source_documents/nl/ (ingest it with
scripts/ingest_nl_cli.py) and skips cleanly without it. Spot-checked strings were
read off the real toestand named in `toestand_id`; if BWB amends the provision
the test says so rather than passing quietly.
"""

import copy
import json

import pytest

from sources.nl.invariants import check_nl_document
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
    # a divisie is cited by its printed number or its own title, never by BWB's path counter ("divisie 6")
    assert "bijlage 2, Deel Gedragstoezicht financiële markten, artikel 5:88a" in labels
    assert "bijlage 2, divisie 1" not in labels and not any("divisie, divisie" in label for label in labels)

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


# --------------------------------------------------------------------------- sense check of the Wft (issue #37)
WFT = "BWBR0020368"
ABBREVIATION = {WFT: "Wft", "BWBR0024282": "Wwft", "BWBR0020421": "BGfo", "BWBR0020420": "Bpr", "BWBR0020537": "BWBR0020537"}


@pytest.fixture(scope="module")
def wft():
    xml = _cached(WFT)
    data = export.to_json(xml)
    return bwb.load(xml), data, nl_adapter._build(data, WFT)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """The adapter reading each document from a scratch output folder, so `resolve` and `get` run for real."""
    folder = tmp_path_factory.mktemp("nl-out")
    patch = pytest.MonkeyPatch()
    patch.setattr(nl_adapter, "NL_OUTPUT_DIR", folder)
    for bwbr in ABBREVIATION:
        (folder / f"{bwbr}.json").write_text(json.dumps(export.to_json(_cached(bwbr)), ensure_ascii=False), encoding="utf-8")
    yield folder
    patch.undo()


@pytest.mark.parametrize("bwbr", ABBREVIATION)
def test_every_label_the_gateway_serves_can_be_typed_back(bwbr, served):
    """The round trip: type each served label after the document's name and it resolves to that very label, and
    selecting it returns a unit that bears it (a heading, a definition, a bijlage entry included)."""
    from gateway.verbs import _select

    units = nl_adapter.provisions(bwbr)
    for label in sorted({u["label"] for u in units}):
        resolved = nl_adapter.resolve(f"{ABBREVIATION[bwbr]} {label}")
        assert resolved is not None and resolved[1] == label, label
    for u in units[:: max(1, len(units) // 400)]:
        selected, _ = _select(units, u["label"], None)
        assert any(x["label"] == u["label"] for x in selected), u["label"]


def test_the_laws_own_citations_resolve(served):
    from gateway import verbs

    ok = lambda ref: verbs.validate(ref)["result"]["exists"]  # noqa: E731
    assert ok("Wft artikel 3A:93") and ok("Wft 3a:93") and ok("Wft 3A:93")  # the act cites its Deel 3a in capitals
    assert all(ok(f"Wft artikel {n}") for n in ("3:288i1", "4:62o.a", "5:25kbis"))  # the numbers the old pattern rejected
    assert verbs.get("Wft artikel 1:75a, eerste lid, onderdeel a")["provisions"][0]["text"].startswith("vereisen dat")
    assert ok("Wft artikel 1:1, onder bank") and ok('Wft artikel 1:1, onder "bank"')
    assert ok("Wft Hoofdstuk 3.2") and ok("Wft § 3.3.7.4") and ok("Wft Titeldeel 3") and ok("Wft Deel 3")
    assert not ok("Wft artikel 3:17zz")


def test_a_citation_names_the_whole_definition(served):
    from gateway import verbs

    for term, clause in (("dochteronderneming", "waarbij een dochteronderneming van een dochteronderneming"),
                         ("schadeverzekering", "met dien verstande dat voor de toepassing van deze wet een verzekering")):
        got = verbs.get(f'Wft artikel 1:1, onder "{term}"', limit=0)["provisions"]
        assert got[-1]["text"].startswith(clause) and got[-1]["kind"] == "continuation", term
    assert not any(u["label"].startswith("artikel 1:1, alinea") for u in nl_adapter.provisions(WFT))


def test_a_repeated_lid_number_returns_both_and_says_so(served):
    from gateway import verbs

    got = verbs.get("Wft artikel 4:8, zevende lid", limit=0)
    assert [u["label"] for u in got["provisions"]] == ["artikel 4:8, zevende lid", "artikel 4:8, zevende lid (herhaald nummer, 2e)"]
    assert any("twice" in w for w in got["result"]["warnings"])
    quote = "Deze afdeling is niet van toepassing op bemiddelaars in verzekeringen en herverzekeringsbemiddelaars met zetel in Nederland"
    assert verbs.validate("Wft artikel 4:8, zevende lid", quote=quote)["result"]["quote_found"] is True


def test_validate_says_when_a_provision_is_not_law_in_force(served):
    from gateway import verbs

    repealed = verbs.validate("Wft artikel 1:12")["result"]
    assert repealed["exists"] and repealed["in_force"] is False and repealed["status"] == "vervallen" and repealed["status_date"]
    assert repealed["toestand"] and any("not law in force" in w for w in repealed["warnings"])
    assert verbs.validate("Wft artikel 3:17")["result"]["in_force"] is True
    pending = verbs.validate("Wft artikel 3:111bb")["result"]
    assert pending["in_force"] is False and pending["status"] == "nog_niet_in_werking"
    got = verbs.get("Wft artikel 3:17", limit=0)
    assert any("toestand" in w and "authentic" in w for w in got["result"]["warnings"]) and got["provisions"][0]["url"].endswith("&g=" + got["result"]["toestand"])
    assert "artikel=3:17&" in got["provisions"][0]["url"]


def test_bijlagen_2_and_3_are_entries_under_their_heading(wft):
    _root, data, units = wft
    by_label = {u["label"]: u for u in units}
    entry = by_label["bijlage 2, Deel Gedragstoezicht financiële markten, artikel 5:88a"]
    assert entry["kind"] == "entry" and entry["text"] == "5:88a"
    refs = entry["ancestor_refs"]
    assert "bijlage 2, Deel Gedragstoezicht financiële markten" in refs and "bijlage-2" in refs
    lead_in = next(u for u in units if u["text"] == "Overtreding van voorschriften, gesteld bij of krachtens artikel:" and u["id"].startswith("bijlage-2/"))
    assert lead_in["id"] in refs  # the sentence that gives the number its meaning is in its ancestry
    entries = [u for u in units if u["kind"] == "entry"]
    assert len(entries) > 1290 and all(u["id"].startswith(("bijlage-2/", "bijlage-3/")) and ", artikel " in u["label"] for u in entries)
    assert not any(", divisie " in u["label"] and u["label"].startswith(("bijlage 2", "bijlage 3")) for u in units if u["region"] == "annex")


def test_bwb_remarks_and_flags_are_served(wft):
    root, data, units = wft
    assert len(_remarks(root)) == 114 + 0 and sum(1 for u in units if u.get("notes")) > 114
    four_eight = [u for u in units if u["id"].startswith("artikel-4:8/")]
    assert four_eight and all("tweede lid 7" in " ".join(u["notes"]) for u in four_eight)
    r = next(u for u in units if u["label"] == 'artikel 1:1, onder "financiële onderneming", onderdeel r')
    assert r["status"] == "vervallen"
    assert any(u.get("caveats") for u in units if u["label"] == "§ 3.3.7.4")
    assert all(u.get("caveats") for u in units if u["region"] in ("aanhef", "closing", "intitule"))
    assert all(u["kind"] == "heading" for u in units if u["id"].startswith(("hoofdstuk-", "titeldeel-", "afdeling-", "paragraaf-")) and "/" not in u["id"])
    assert not any(not u["id"].isascii() or "–" in u["id"] for u in units if "dash" in u["id"] or u["id"].endswith(("–1", "–2")))
    assert {a["bron"] for a in data["pending_amendments"]} >= {"Stb.2026-219"}
    afwikkeling = next(u for u in units if u["id"] == "artikel-3a:77/p1/i1")
    assert afwikkeling["label"] == 'artikel 3a:77, onder "afwikkelingsinstrument"'


def _remarks(root):
    return [o for o in root.iter("opmerkingen-inhoud")]


def test_a_second_list_of_a_lid_is_cited_by_its_own_marker(wft):
    _root, _data, units = wft
    labels = {u["label"] for u in units}
    assert "artikel 1:75a, eerste lid, onderdeel a" in labels and "artikel 1:75a, eerste lid, tweede alinea, onderdeel a" not in labels
    # the markers of 1:5a's two lists collide (1°, 2° twice): there the intervening text stays the way in
    assert "artikel 1:5a, tweede lid, onderdeel l, tweede alinea, onder 1°" in labels


def test_search_finds_the_definition_first_and_the_compounds(served):
    from gateway import verbs

    first = verbs.search(["bank"], source="nl", limit=5)["provisions"][0]["label"]
    assert first == 'artikel 1:1, onder "bank"'
    assert verbs.search(["crypto"], source="nl", limit=5)["provisions"]
    assert verbs.search(["dochteronderneming"], source="nl", limit=1)["provisions"][0]["label"] == 'artikel 1:1, onder "dochteronderneming"'


def test_the_gate_catches_each_way_the_new_checks_can_fail(wft, monkeypatch):
    from sources.nl import source_defects

    root, data, units = wft
    assert check_nl_document(root, data, units) == []

    def run(mutate_data=None, mutate_units=None, mutate_root=None):
        d, u, r = copy.deepcopy(data), copy.deepcopy(units), copy.deepcopy(root)
        if mutate_data:
            mutate_data(d)
        if mutate_units:
            mutate_units(u)
        if mutate_root:
            mutate_root(r)
        return check_nl_document(r, d, u)

    def orphan_the_closing_clause(u):  # the clause served as a unit of its own again
        closing = next(x for x in u if x["id"] == "artikel-1:1/p75/closing")
        closing["label"] = "artikel 1:1, alinea 76"
        closing["ancestor_refs"] = []

    assert any("definition 'dochteronderneming'" in p for p in run(mutate_units=orphan_the_closing_clause))
    assert any("BWB remarks" in p for p in run(mutate_data=lambda d: next(a for a in d["articles"] if a["notes"])["notes"].pop()))
    assert any("pending amending acts" in p for p in run(mutate_data=lambda d: d["pending_amendments"].pop()))
    assert any("carry the article's BWB remarks" in p for p in run(mutate_units=lambda u: next(x for x in u if x.get("notes")).pop("notes")))
    assert any("no known kind" in p for p in run(mutate_units=lambda u: u[5].pop("kind")))
    assert any("same citation" in p for p in run(mutate_units=lambda u: u[7].update(label=u[8]["label"].upper() if u[8]["label"] != u[7]["label"] else u[7]["label"] + " ")))

    def unmark_repealed(d):
        art = next(a for a in d["articles"] if a["number"] == "1:1")
        stack = [pt for p in art["paragraphs"] for pt in p["points"]]
        while stack:
            pt = stack.pop()
            if pt.get("status") == "vervallen":
                pt["status"] = ""
            stack.extend(pt["sub_points"])

    assert any("repealed leden/items" in p for p in run(mutate_data=unmark_repealed))

    # the declared defects are held to the source in both directions (current consolidation only)
    monkeypatch.setattr(source_defects, "DEFECTS", [d for d in source_defects.DEFECTS if d["kind"] != "empty_heading"])
    assert any("source defect not declared" in p and "§ 3.3.7.4" in p for p in check_nl_document(root, data, units))
    monkeypatch.setattr(source_defects, "DEFECTS", source_defects.DEFECTS + [{"doc": WFT, "kind": "empty_heading", "subject": "§ 9.9", "where": "", "source_says": "", "note": ""}])
    assert any("no longer in the source" in p for p in check_nl_document(root, data, units))
