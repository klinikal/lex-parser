"""Document facts (#156): what the index keeps beside each document, and `get` returns on `document.facts`.

Made-up documents only. A fact the document does not state is absent, never guessed.
"""

import json

from gateway import index, verbs
from gateway.adapters import eu, fca, guidance, uk
from test_index import _connection, _uk_doc, _write, corpus  # noqa: F401  (corpus is a fixture)

TITLE_BLOCK = """<html><body>
<p class="oj-doc-ti">DIRECTIVE (EU) 2099/1 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL</p>
<p class="oj-doc-ti">of 5 June 2099</p>
<p class="oj-doc-ti">on made-up things</p>
<p class="oj-doc-ti">(Text with EEA relevance)</p></body></html>"""


def _eu_corpus(tmp_path, monkeypatch, html=None, **extra):
    source = tmp_path / "src"
    source.mkdir(exist_ok=True)
    if html is not None:
        (source / "act.html").write_text(html, encoding="utf-8")
    monkeypatch.setattr(eu, "SOURCE_DIR", source)
    data = {"celex": "32099L0001", "recitals": [], "articles": [], "annexes": [], "definitions": [], **extra}
    monkeypatch.setattr(eu, "_paths", lambda: {"act": _write(tmp_path / "out", "act.json", data)})


def test_eu_facts_read_the_title_block_and_carry_the_source_check(tmp_path, monkeypatch):
    report = {"words_compared": 12, "excluded_words": {"footnote bodies": 3}}
    _eu_corpus(tmp_path, monkeypatch, TITLE_BLOCK, source_check=report)
    assert eu.facts("act") == {
        "celex": "32099L0001", "act": "DIRECTIVE (EU) 2099/1 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL",
        "title": "on made-up things", "date": "2099-06-05", "source_check": report}


def test_eu_facts_leave_out_what_the_source_does_not_state(tmp_path, monkeypatch):
    _eu_corpus(tmp_path, monkeypatch, html=None)  # no cached page, no source_check in the output
    assert eu.facts("act") == {"celex": "32099L0001"}
    _eu_corpus(tmp_path, monkeypatch, TITLE_BLOCK.replace("of 5 June 2099", "of the fifth"))
    assert "date" not in eu.facts("act") and eu.facts("act")["title"] == "on made-up things"


CLML = """<Legislation xmlns="http://www.legislation.gov.uk/namespaces/legislation"
  xmlns:ukm="http://www.legislation.gov.uk/namespaces/metadata"><ukm:Metadata><ukm:SecondaryMetadata>
  <ukm:Made Date="2099-05-01"/><ukm:Laid Date="2099-05-02" Class="UnitedKingdomParliament"/>
  <ukm:ComingIntoForce><ukm:DateTime Date="2099-06-01"/></ukm:ComingIntoForce>
  </ukm:SecondaryMetadata></ukm:Metadata><Secondary><Body>{body}</Body></Secondary></Legislation>"""
REPEALED = '<P1group Status="Repealed"><Title>x</Title><P1><Pnumber>1</Pnumber></P1></P1group>'
LIVE = '<P1group><Title>x</Title><P1><Pnumber>2</Pnumber></P1></P1group>'
DOT_FILL_ONLY = '<P1group><Title>x</Title><P1><Pnumber>3</Pnumber><P1para><Text>...</Text></P1para></P1></P1group>'


def _uk_source(tmp_path, monkeypatch, body, recitals=()):
    out = _write(tmp_path / "uk", "uksi-2099-9.json", {
        "document": {"title": "The Example Regulations 2099", "type": "secondary", "made": "1st May 2099",
                     "valid_date": "2099-06-01", "source_url": "http://example.test/x", "extent": None, "laid": ""},
        "articles": [], "annexes": [], "recitals": list(recitals)})
    (tmp_path / "src" / "uk").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "uk" / "uksi-2099-9.xml").write_text(CLML.format(body=body), encoding="utf-8")
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", out.parent)
    monkeypatch.setattr(uk, "SOURCE_DIR", tmp_path / "src")
    uk._SOURCE_META.clear()
    return uk.facts("uksi/2099/9")


def test_uk_facts_add_iso_dates_from_the_metadata_beside_the_prose(tmp_path, monkeypatch):
    found = _uk_source(tmp_path, monkeypatch, LIVE)
    assert found["made"] == "1st May 2099" and found["made_date"] == "2099-05-01"
    assert found["laid_date"] == "2099-05-02" and found["coming_into_force_date"] == "2099-06-01"
    assert "laid" not in found and "coming_into_force" not in found  # the output states no prose: absent
    assert found["title"] == "The Example Regulations 2099" and "extent" not in found


def test_uk_dates_are_absent_without_the_source_xml(tmp_path, monkeypatch):
    _uk_source(tmp_path, monkeypatch, LIVE)
    (tmp_path / "src" / "uk" / "uksi-2099-9.xml").unlink()
    found = uk.facts("uksi/2099/9")
    assert "made_date" not in found and "all_provisions_repealed" not in found and found["made"] == "1st May 2099"


def test_all_provisions_repealed_needs_every_provision_marked_in_the_source(tmp_path, monkeypatch):
    assert _uk_source(tmp_path, monkeypatch, REPEALED + REPEALED)["all_provisions_repealed"] is True
    assert "all_provisions_repealed" not in _uk_source(tmp_path, monkeypatch, REPEALED + LIVE)
    # a provision that is only dot fill, with no CLML status, is not counted as repealed
    assert "all_provisions_repealed" not in _uk_source(tmp_path, monkeypatch, REPEALED + DOT_FILL_ONLY)
    assert "status" not in uk.facts("uksi/2099/9")


def test_all_provisions_repealed_is_not_claimed_while_recitals_are_live(tmp_path, monkeypatch):
    found = _uk_source(tmp_path, monkeypatch, REPEALED, recitals=[{"id": "r1", "text": "Whereas"}])
    assert "all_provisions_repealed" not in found


def test_guidance_facts_follow_the_lifecycle_block(tmp_path, monkeypatch):
    path = _write(tmp_path, "g.json", {"document": {
        "title": "Made-up consultation", "reference": "CP99/1", "issuer": "FCA", "doc_type": "consultation",
        "legal_weight": "non_binding", "tags": {},
        "lifecycle": {"status": "consultation_open", "status_as_of": "2099-01-02", "published": "2099-01-01",
                      "published_precision": "day", "published_basis": "the version date, not first publication",
                      "responses_close": "2099-03-01", "updated": None}}})
    monkeypatch.setattr(guidance, "_paths", lambda: {"g": path})
    assert guidance.facts("g") == {
        "title": "Made-up consultation", "reference": "CP99/1", "issuer": "FCA", "doc_type": "consultation",
        "legal_weight": "non_binding", "lifecycle_status": "consultation_open", "status_as_of": "2099-01-02",
        "published": "2099-01-01", "published_precision": "day",
        "published_basis": "the version date, not first publication", "responses_close": "2099-03-01"}


def test_fca_facts_name_the_chapter_and_sourcebook(monkeypatch):
    chapter = {"_meta": {"timeline_date": "2099-01-01"},
               "provision": [{"ChapterName": "ABC 1 Made up", "SourcebookName": "ABC Made-up sourcebook"}]}
    monkeypatch.setattr(fca, "cached_chapter", lambda _id: chapter)
    assert fca.facts("abc1") == {"title": "ABC 1 Made up", "sourcebook": "ABC Made-up sourcebook",
                                 "timeline_date": "2099-01-01"}
    monkeypatch.setattr(fca, "cached_chapter", lambda _id: None)
    assert fca.facts("abc1") == {}


def test_get_returns_the_facts_from_the_index_and_from_the_json_alike(corpus, monkeypatch):  # noqa: F811
    doc = _uk_doc()
    doc["document"].update(type="secondary", valid_date="2099-01-01")
    _write(corpus / "uk", "uksi-2099-1.json", doc)
    want = {"title": "The Example Regulations 2099", "type": "secondary", "valid_date": "2099-01-01",
            "source_url": "http://example.test/uksi/2099/1"}
    index.refresh({"uk"})
    stored = json.loads(_connection().execute(
        "SELECT facts FROM documents WHERE source='uk' AND document_id='uksi/2099/1'").fetchone()[0])
    assert stored == want
    indexed = verbs.get("uksi/2099/1", source="uk")
    assert indexed["document"] == {"facts": want}
    monkeypatch.setenv("LEX_INDEX", "off")
    assert verbs.get("uksi/2099/1", source="uk")["document"] == {"facts": want}
    # granularity "document" keeps the source's own tree and adds the facts beside it
    tree = verbs.get("uksi/2099/1", source="uk", granularity="document")["document"]
    assert tree["facts"] == want and "articles" in tree


def test_sources_lists_a_sources_documents_with_their_facts(corpus):  # noqa: F811
    listed = verbs.list_sources("uk")["result"]["document_facts"]
    assert listed["uksi/2099/1"]["title"] == "The Example Regulations 2099"
    assert "document_facts" not in verbs.list_sources()["result"]
    assert verbs.list_sources("nowhere")["status"] == "error"


def test_the_eu_title_block_is_parsed_once_per_file_version(tmp_path, monkeypatch):
    import sources.eu.core as core

    _eu_corpus(tmp_path, monkeypatch, TITLE_BLOCK)
    eu._TITLE_BLOCKS.clear()
    calls = []
    real = core.load
    monkeypatch.setattr(core, "load", lambda page: calls.append(page) or real(page))
    assert eu.facts("act") == eu.facts("act")
    assert len(calls) == 1
    (tmp_path / "src" / "act.html").write_text(TITLE_BLOCK.replace("made-up", "changed"), encoding="utf-8")
    assert eu.facts("act")["title"] == "on changed things" and len(calls) == 2


def test_uk_acts_carry_enacted_date_from_the_metadata(tmp_path, monkeypatch):
    for name, date in (("ukpga-2000-8", "2000-06-14"), ("ukpga-2006-46", "2006-11-08")):
        xml = CLML.replace("<ukm:Made Date=\"2099-05-01\"/>", f'<ukm:EnactmentDate Date="{date}"/>')
        (tmp_path / "uk").mkdir(exist_ok=True)
        (tmp_path / "uk" / f"{name}.xml").write_text(xml.format(body=LIVE), encoding="utf-8")
        _write(tmp_path / "out", f"{name}.json", {"document": {"title": "An Act"}, "articles": [], "annexes": []})
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(uk, "SOURCE_DIR", tmp_path)
    uk._SOURCE_META.clear()
    assert uk.facts("ukpga/2000/8")["enacted_date"] == "2000-06-14"
    assert uk.facts("ukpga/2006/46")["enacted_date"] == "2006-11-08"
    uk._SOURCE_META.clear()
    (tmp_path / "uk" / "ukpga-2000-8.xml").write_text(CLML.format(body=LIVE), encoding="utf-8")
    assert "enacted_date" not in uk.facts("ukpga/2000/8")


def test_fca_facts_date_the_chapter_by_its_own_fetch_day(monkeypatch):
    from gateway.adapters import fca

    chapter = {"_meta": {"timeline_date": "2099-01-01", "fetched_at": "2099-02-03"}, "provision": []}
    monkeypatch.setattr(fca, "cached_chapter", lambda _id: chapter)
    assert fca.facts("abc1") == {"timeline_date": "2099-01-01", "fetched_at": "2099-02-03"}


def test_uk_facts_count_unapplied_effects_only_where_there_are_any(monkeypatch, tmp_path):
    from pathlib import Path

    from gateway.adapters import uk
    from sources.uk.export import to_json

    fixtures = Path(__file__).parents[1] / "sources/uk/tests/fixtures"
    monkeypatch.setattr(uk, "_source_facts", lambda _id: ({}, False))
    monkeypatch.setattr(uk, "document", lambda _id: to_json(fixtures / "unapplied-effects.xml", as_at="2026-12-31"))
    assert uk.facts("x")["unapplied_effects"] == {
        "as_at": "2026-12-31", "count": 6, "in_force": 3, "pending": 1, "undated": 2, "document_wide": 1, "unplaced": 1}
    monkeypatch.setattr(uk, "document", lambda _id: to_json(fixtures / "schedule-mixed-order.xml"))
    assert "unapplied_effects" not in uk.facts("x")
    # only effects the publisher will never apply: the text is not behind, so there is nothing to count
    never = (fixtures / "unapplied-effects.xml").read_text(encoding="utf-8").replace("<ukm:UnappliedEffect ", '<ukm:UnappliedEffect RequiresApplied="false" ')
    (tmp_path / "uksi-2099-2.xml").write_text(never, encoding="utf-8")
    data = to_json(tmp_path / "uksi-2099-2.xml", as_at="2026-12-31")
    assert len(data["unapplied_effects"]["not_to_be_applied"]) == 6  # none dropped: several, missing and document-wide targets
    monkeypatch.setattr(uk, "document", lambda _id: data)
    assert "unapplied_effects" not in uk.facts("x")
