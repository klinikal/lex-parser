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


def test_uk_facts_state_a_repeal_only_when_every_provision_is_repealed():
    base = {"document": {"title": "The Example Regulations 2099", "type": "secondary", "made": "1st May 2099",
                         "valid_date": "2099-06-01", "source_url": "http://example.test/x", "extent": None, "laid": ""}}
    live = {**base, "articles": [{"status": "repealed"}, {"status": ""}], "annexes": []}
    gone = {**base, "articles": [{"status": "repealed"}], "annexes": [{"status": "repealed"}]}
    for data, status in ((live, None), (gone, "repealed")):
        uk.document = lambda _id, data=data: data  # noqa: E731 (restored below)
        try:
            found = uk.facts("x")
        finally:
            del uk.document
            uk.document = _real_uk_document
        assert found.get("status") == status
        assert found["title"] == "The Example Regulations 2099" and found["made"] == "1st May 2099"
        assert "laid" not in found and "extent" not in found  # empty or null: absent


_real_uk_document = uk.document


def test_guidance_facts_follow_the_lifecycle_block(tmp_path, monkeypatch):
    path = _write(tmp_path, "g.json", {"document": {
        "title": "Made-up consultation", "reference": "CP99/1", "issuer": "FCA", "doc_type": "consultation",
        "legal_weight": "non_binding", "tags": {},
        "lifecycle": {"status": "consultation_open", "status_as_of": "2099-01-02", "published": "2099-01-01",
                      "published_precision": "day", "responses_close": "2099-03-01", "updated": None}}})
    monkeypatch.setattr(guidance, "_paths", lambda: {"g": path})
    assert guidance.facts("g") == {
        "title": "Made-up consultation", "reference": "CP99/1", "issuer": "FCA", "doc_type": "consultation",
        "legal_weight": "non_binding", "lifecycle_status": "consultation_open", "status_as_of": "2099-01-02",
        "published": "2099-01-01", "published_precision": "day", "responses_close": "2099-03-01"}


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
