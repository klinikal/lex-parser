"""search() — one call across every cached source."""

import pytest

from common.paths import OUTPUT_DIR
from conftest import require_output_json
from gateway import verbs
from gateway.schema import provision


def test_search_reports_failed_documents_and_sources(monkeypatch):
    class Partial:
        NAME = "partial"
        CAPABILITIES = {"search", "define"}
        LAYERS = ("legislation",)

        @staticmethod
        def documents():
            return ["bad", "good"]

        @staticmethod
        def provisions(document_id):
            if document_id == "bad":
                raise OSError("broken document")
            return [provision("partial", "good", "1", "Article 1", "matching text")]

        @staticmethod
        def definitions(document_id):
            if document_id == "bad":
                raise ValueError("broken glossary")
            return [{"term": "matching", "aliases": []}]

    class Broken:
        NAME = "broken"
        CAPABILITIES = {"search", "define"}
        LAYERS = ("legislation",)

        @staticmethod
        def documents():
            raise OSError("source unavailable")

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"partial": Partial, "broken": Broken})
    result = verbs.search(["matching"])
    assert result["status"] == "partial"
    assert "incomplete" in result["error"]
    assert [hit["document_id"] for hit in result["provisions"]] == ["good"]
    assert result["provisions"][0]["text"] == "matching text"
    assert result["provisions"][0]["snippet"] == "**matching** text"
    assert result["result"]["skipped"] == [
        {"source": "partial", "document_id": "bad", "error": "OSError: broken document"},
        {"source": "broken", "document_id": None, "error": "OSError: source unavailable"},
    ]
    assert len(result) == 7
    assert verbs.search(["absent"])["status"] == "error"
    definitions = verbs.define("matching")
    assert definitions["status"] == "partial"
    assert len(definitions) == 7
    assert definitions["result"]["definitions"][0]["document_id"] == "good"
    assert definitions["result"]["skipped"] == [
        {"source": "partial", "document_id": "bad", "error": "ValueError: broken glossary"},
        {"source": "broken", "document_id": None, "error": "OSError: source unavailable"},
    ]
    assert verbs.define("absent")["status"] == "error"
    listed = verbs.list_sources()["result"]["sources"]
    assert listed["broken"]["documents"] is None
    assert listed["broken"]["error"] == "OSError: source unavailable"
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"broken": Broken})
    assert verbs.search(["matching"])["status"] == "error"


def _require_full_corpus():
    require_output_json("mica")
    if not (OUTPUT_DIR / "uk" / "uksi-2017-752.json").exists():
        pytest.skip("UK output not generated")
    if not (OUTPUT_DIR / "fca" / "cobs" / "cobs4.json").exists():
        pytest.skip("FCA cache not populated")


def test_search_returns_the_standard_envelope():
    require_output_json("mica")
    result = verbs.search(["crypto-asset"], source="eu")
    assert set(result) == {
        "status", "source", "provisions", "document", "result", "error", "hint"
    }
    assert result["status"] == "ok"


def test_search_spans_eu_uk_and_fca_in_one_call():
    # Success criterion S2. "client" appears in all three corpora.
    _require_full_corpus()
    result = verbs.search(["client", "clients"], limit=500)
    hit_sources = {p["source"] for p in result["provisions"]}
    assert {"eu", "uk", "fca"} <= hit_sources  # other sources (guidance, se) may add hits


def test_search_covers_secondary_legislation_not_just_top_level_output():
    # The old common/query.py gap: output/secondary/ was never indexed.
    require_output_json("mica")
    if not (OUTPUT_DIR / "secondary").exists():
        pytest.skip("output/secondary/ not generated")
    result = verbs.search(["fees"], source="eu", limit=500)
    document_ids = {p["document_id"] for p in result["provisions"]}
    assert any(d.startswith("3") for d in document_ids), "no secondary-legislation hits"


def test_source_filter_restricts_results():
    _require_full_corpus()
    result = verbs.search(["client"], source="fca", limit=100)
    assert result["provisions"]
    assert {p["source"] for p in result["provisions"]} == {"fca"}


def test_unknown_source_filter_is_an_error():
    result = verbs.search(["anything"], source="sweden")
    assert result["status"] == "error"


def test_results_carry_a_snippet_and_a_citation_label():
    require_output_json("mica")
    result = verbs.search(["crypto-asset white paper"], source="eu", limit=5)
    hit = result["provisions"][0]
    assert hit["snippet"]
    assert hit["label"]
    assert hit["id"]


def test_limit_is_respected():
    require_output_json("mica")
    assert len(verbs.search(["the"], source="eu", limit=3)["provisions"]) <= 3


def test_a_query_containing_a_double_quote_does_not_raise():
    # FTS5 phrase quoting: an embedded " must be doubled, or the query is
    # malformed syntax and sqlite3 raises. Real bug, fixed once already.
    require_output_json("mica")
    result = verbs.search(['crypto "asset"'], source="eu")
    assert result["status"] in ("ok", "not_found")


def test_a_corrupted_document_does_not_blank_out_the_rest_of_the_corpus(monkeypatch):
    # One adapter's read failure must not take down corpus-wide search —
    # the other sources still return hits.
    _require_full_corpus()
    from gateway.adapters import eu

    def boom(_document_id):
        raise OSError("cache unreadable")

    monkeypatch.setattr(eu, "provisions", boom)
    result = verbs.search(["client", "clients"], limit=500)
    # Hits with a skipped document are `partial`, never a clean `ok`
    # (gateway/verbs.py::_status): the answer may be missing that document.
    assert result["status"] == "partial"
    hit_sources = {p["source"] for p in result["provisions"]}
    assert "eu" not in hit_sources
    assert hit_sources & {"uk", "fca"}


def test_empty_query_list_is_an_error_not_a_crash():
    result = verbs.search([])
    assert result["status"] == "error"


def test_result_reports_how_many_documents_were_indexed():
    require_output_json("mica")
    result = verbs.search(["crypto-asset"], source="eu")
    assert result["result"]["documents_indexed"] >= 1


def test_a_compound_word_source_returns_the_same_hit_shape_as_every_other(monkeypatch):
    """A source with SEARCH_PREFIX (Dutch) adds definition-first and prefix rows to the
    result. Those rows must carry both `text` and `snippet`, like an exact match:
    a row one column short raised IndexError for any search that reached them."""

    class Compound:
        NAME = "nl"
        CAPABILITIES = {"search"}
        LAYERS = ("legislation",)
        SEARCH_PREFIX = True

        @staticmethod
        def documents():
            return ["doc"]

        @staticmethod
        def provisions(document_id):
            return [
                provision("nl", "doc", "a", 'artikel 1, onder "bank"', "bank: een kredietinstelling"),
                provision("nl", "doc", "b", "artikel 2", "de cryptoactivadienstverlener meldt"),
                provision("nl", "doc", "c", "artikel 3", "een bank meldt"),
            ]

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"nl": Compound})
    for query, first in (("bank", "a"), ("crypto", "b")):
        result = verbs.search([query])
        assert result["status"] == "ok"
        assert result["provisions"][0]["id"] == first
        for hit in result["provisions"]:
            assert hit["text"] and hit["snippet"]


def test_a_query_sqlite_cannot_parse_is_an_error_not_a_crash():
    result = verbs.search(["\x00"], source="fca")
    assert result["status"] == "error"


def _file_backed_adapter(path, calls):
    """A source whose one document is `path`; `calls` counts how often it is read."""

    class FileBacked:
        NAME = "filed"
        CAPABILITIES = {"search"}
        LAYERS = ("legislation",)

        @staticmethod
        def cache_files():
            return [path] if path.exists() else []

        @staticmethod
        def documents():
            return ["doc"] if path.exists() else []

        @staticmethod
        def provisions(document_id):
            calls.append(document_id)
            return [provision("filed", "doc", "1", "Article 1", path.read_text(encoding="utf-8"))]

    return FileBacked


def test_the_index_is_reused_only_while_every_file_it_was_built_from_is_unchanged(tmp_path, monkeypatch):
    """The staleness guarantee: a second search may reuse the index, but a rewritten, added
    or removed output file must be read again before anything is answered."""
    path, calls = tmp_path / "doc.json", []
    path.write_text("safeguarding of client funds", encoding="utf-8")
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": _file_backed_adapter(path, calls)})
    monkeypatch.setattr(verbs, "_INDEX_CACHE", {})
    monkeypatch.delenv("LEX_SEARCH_NO_CACHE", raising=False)

    assert verbs.search(["safeguarding"])["status"] == "ok"
    assert verbs.search(["client"])["status"] == "ok"
    assert len(calls) == 1, "the second search re-read an unchanged corpus"

    path.write_text("segregation of customer money", encoding="utf-8")  # regenerated: new size
    assert verbs.search(["safeguarding"])["status"] == "not_found", "answered from the old text"
    assert verbs.search(["segregation"])["status"] == "ok"
    assert len(calls) == 2

    stat = path.stat()  # same size, only the modification time differs
    path.write_text("segregation of customer funds", encoding="utf-8")
    import os
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))
    assert verbs.search(["funds"])["status"] == "ok"
    assert len(calls) == 3

    path.unlink()
    assert verbs.search(["segregation"])["status"] == "not_found"


def test_a_document_read_for_one_source_filter_is_not_read_again_for_another_until_a_file_changes(tmp_path, monkeypatch):
    """The JSON path builds one table per source filter; each document is read once between changes, never answered stale."""
    path, calls = tmp_path / "doc.json", []
    path.write_text("safeguarding of client funds", encoding="utf-8")
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": _file_backed_adapter(path, calls)})
    monkeypatch.setattr(verbs, "_INDEX_CACHE", {})
    monkeypatch.setattr(verbs, "_DIGESTS", (None, {}))
    monkeypatch.delenv("LEX_SEARCH_NO_CACHE", raising=False)

    assert verbs.search(["safeguarding"], source="filed")["status"] == "ok"
    verbs._INDEX_CACHE.clear()  # another filter, or an evicted table: the table is built again
    assert verbs.search(["client"])["status"] == "ok"
    assert len(calls) == 1, "an unchanged document was read again"

    path.write_text("segregation of customer money", encoding="utf-8")
    verbs._INDEX_CACHE.clear()
    assert verbs.search(["safeguarding"], source="filed")["status"] == "not_found", "answered from the old text"
    assert verbs.search(["segregation"])["status"] == "ok"
    assert len(calls) == 2


def test_a_file_changed_while_the_index_is_built_leaves_no_stale_rows_and_another_sources_change_drops_them_too(tmp_path, monkeypatch):
    path, other, calls = tmp_path / "doc.json", tmp_path / "other.json", []
    path.write_text("safeguarding of client funds", encoding="utf-8")
    other.write_text("unrelated", encoding="utf-8")
    adapter, sibling = _file_backed_adapter(path, calls), _file_backed_adapter(other, [])
    sibling.NAME = "sibling"
    read = adapter.provisions

    def mutating(document_id):  # the file is rewritten after it was read, inside the build
        units = read(document_id)
        path.write_text("segregation of customer money", encoding="utf-8")
        return units

    monkeypatch.setattr(adapter, "provisions", staticmethod(mutating))
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": adapter, "sibling": sibling})
    monkeypatch.setattr(verbs, "_INDEX_CACHE", {})
    monkeypatch.setattr(verbs, "_DIGESTS", (None, {}))
    monkeypatch.delenv("LEX_SEARCH_NO_CACHE", raising=False)
    verbs.search(["safeguarding"])
    monkeypatch.setattr(adapter, "provisions", staticmethod(read))
    assert verbs.search(["segregation"])["status"] == "ok", "rows read before the change were kept"
    assert verbs.search(["safeguarding"])["status"] == "not_found"

    verbs._INDEX_CACHE.clear()
    before = len(calls)
    other.write_text("a different sibling text", encoding="utf-8")  # another source's file
    assert verbs.search(["sibling"])["status"] == "ok"
    assert len(calls) == before + 1, "a change in another source did not drop the kept rows"


def test_the_index_is_not_reused_when_staleness_cannot_be_checked(tmp_path, monkeypatch):
    path, calls = tmp_path / "doc.json", []
    path.write_text("safeguarding", encoding="utf-8")
    adapter = _file_backed_adapter(path, calls)
    monkeypatch.setattr(verbs, "_INDEX_CACHE", {})
    monkeypatch.delenv("LEX_SEARCH_NO_CACHE", raising=False)

    # a source that does not say what it reads: every search reads it again
    del adapter.cache_files
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": adapter})
    verbs.search(["safeguarding"]), verbs.search(["safeguarding"])
    assert len(calls) == 2 and not verbs._INDEX_CACHE

    # an index built while a document could not be read is never kept
    class Broken:
        NAME, CAPABILITIES = "broken", {"search"}
        LAYERS = ("legislation",)
        cache_files = staticmethod(lambda: [])
        documents = staticmethod(lambda: ["x"])

        @staticmethod
        def provisions(document_id):
            raise OSError("unreadable")

    adapter.cache_files = staticmethod(lambda: [path])
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": adapter, "broken": Broken})
    assert verbs.search(["safeguarding"])["status"] == "partial"
    assert verbs.search(["safeguarding"])["status"] == "partial"
    assert not verbs._INDEX_CACHE

    # the switch
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": adapter})
    monkeypatch.setenv("LEX_SEARCH_NO_CACHE", "1")
    before = len(calls)
    verbs.search(["safeguarding"]), verbs.search(["safeguarding"])
    assert len(calls) == before + 2


def test_a_replaced_reader_is_a_different_corpus(tmp_path, monkeypatch):
    path, calls = tmp_path / "doc.json", []
    path.write_text("safeguarding", encoding="utf-8")
    adapter = _file_backed_adapter(path, calls)
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"filed": adapter})
    monkeypatch.setattr(verbs, "_INDEX_CACHE", {})
    monkeypatch.delenv("LEX_SEARCH_NO_CACHE", raising=False)
    assert verbs.search(["safeguarding"])["status"] == "ok"
    monkeypatch.setattr(adapter, "provisions", staticmethod(lambda document_id: [provision("filed", "doc", "1", "Article 1", "custody")]))
    assert verbs.search(["safeguarding"])["status"] == "not_found"


def test_every_registered_adapter_says_which_files_it_reads():
    """Without cache_files() on every adapter the index is silently never reused."""
    from gateway import registry

    for name, adapter in registry.ADAPTERS.items():
        assert callable(getattr(adapter, "cache_files", None)), name
        assert all(hasattr(path, "stat") for path in adapter.cache_files()), name


# ---------------------------------------------------------------- document, jurisdiction and issuer

def _scope_adapter(name, files, issuers=None, tags=None):
    """A source of made-up documents ({document_id: [(unit id, text)]}) written to `files`, indexable like a real one."""
    paths = {}

    class Adapter:
        NAME = name
        CAPABILITIES = {"get", "search"}
        LAYERS = ("legislation",)

        @staticmethod
        def documents():
            return sorted(files)

        @staticmethod
        def cache_paths():
            return dict(paths)

        @staticmethod
        def resolve(ref):
            base, _, label = ref.split(",")[0].partition("#")  # drops a ", Article 5" pinpoint, as the EU adapter does
            return (base, label or None) if base in files else None

        @staticmethod
        def provisions(document_id):
            extra = dict(issuer=issuers[document_id], doc_type="guidelines", legal_weight="x", lifecycle_status="in_force",
                         responses_close=None, title=document_id, references=[],
                         tags=(tags or {}).get(document_id, {"instruments": [], "firm_types": [], "topics": []})) if issuers else {}
            return [provision(name, document_id, uid, f"label {uid}", text, **extra) for uid, text in files[document_id]]

        @staticmethod
        def issuer_of(document_id):
            return issuers.get(document_id) if issuers else None

        @staticmethod
        def document(document_id):
            return {"document": {"reference": document_id, "title": document_id, "issuer": (issuers or {}).get(document_id),
                                 "doc_type": "guidelines", "tags": (tags or {}).get(document_id, {})}}

        @staticmethod
        def tags_of(document_id):
            return (tags or {}).get(document_id, {"instruments": [], "firm_types": [], "topics": []})

    Adapter.paths = paths
    return Adapter


def test_search_narrowed_by_document_jurisdiction_and_issuer(tmp_path, monkeypatch):
    """Each filter, alone and combined, reads exactly its documents before the limit applies; the index and the
    JSON path answer alike; a refused filter says what it was asked."""
    corpus = {
        "uk": {"ukdoc-a": [("1", "custody of client assets"), ("2", "custody custody custody")],
               "ukdoc-b": [("1", "custody of money")]},
        "eu": {"eudoc": [("1", "custody custody custody custody custody"), ("2", "unrelated")]},
        "guidance": {"eba-g": [("1", "custody guidance from the EBA")], "jmlsg-g": [("1", "custody guidance from JMLSG")]},
    }
    adapters = {}
    for name, files in corpus.items():
        adapters[name] = _scope_adapter(name, files, {"eba-g": "EBA", "jmlsg-g": "JMLSG"} if name == "guidance" else None,
                                  {"eba-g": {"instruments": ["eu-psd2"], "firm_types": ["bank"], "topics": ["safeguarding", "aml"]}} if name == "guidance" else None)
        for document_id in files:
            path = tmp_path / name / f"{document_id}.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text("{}")
            adapters[name].paths[document_id] = path
    monkeypatch.setattr(verbs.registry, "ADAPTERS", adapters)
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    verbs.index._close()

    def ask(**kwargs):
        answers = []
        for indexed in ("", "off"):
            monkeypatch.setenv("LEX_INDEX", indexed)
            answers.append(verbs.search(["custody"], limit=100, **kwargs))
        assert answers[0] == answers[1], kwargs  # the index and the JSON agree on every envelope
        return answers[0]

    everything = ask()["provisions"]
    assert len(everything) == 6
    for kwargs, inside in [
        ({"document": "eudoc"}, lambda h: h["document_id"] == "eudoc"),
        ({"document": ["ukdoc-a", "jmlsg-g"]}, lambda h: h["document_id"] in ("ukdoc-a", "jmlsg-g")),
        ({"jurisdiction": "uk"}, lambda h: h["jurisdiction"] == "United Kingdom"),
        ({"jurisdiction": ["EU", "United Kingdom"]}, lambda h: h["jurisdiction"] in ("European Union", "United Kingdom")),
        ({"issuer": "Eba"}, lambda h: h["document_id"] == "eba-g"),
        ({"topic": "safeguarding"}, lambda h: h["document_id"] == "eba-g" and "safeguarding" in h["tags"]["topics"]),
        ({"topic": ["fraud", "aml"], "firm_type": "bank", "instrument": "eu-psd2"}, lambda h: h["document_id"] == "eba-g"),
        ({"jurisdiction": "uk", "issuer": ["eba", "jmlsg"]}, lambda h: h["document_id"] == "jmlsg-g"),
        ({"jurisdiction": "eu", "source": "guidance"}, lambda h: h["document_id"] == "eba-g"),
    ]:
        found = ask(**kwargs)
        assert found["status"] == "ok" and found["provisions"], kwargs
        assert all(inside(h) for h in found["provisions"]), kwargs
        key = lambda h: (h["source"], h["document_id"], h["id"])  # noqa: E731
        assert {key(h) for h in found["provisions"]} == {key(h) for h in everything if inside(h)}, kwargs
        assert found["result"]["scope"]["sources"] and found["result"]["documents_indexed"] == len(
            {h["document_id"] for h in found["provisions"]}), kwargs

    # the limit applies inside the scope: the best hit overall (eudoc) is not in ukdoc-b, whose one hit still comes back
    one = verbs.search(["custody"], limit=1, document="ukdoc-b")
    assert [h["document_id"] for h in one["provisions"]] == ["ukdoc-b"]
    assert one["result"]["scope"] == {"sources": ["uk"], "jurisdictions": ["United Kingdom"], "issuers": [], "documents": ["ukdoc-b"]}

    # nothing is widened: unknown values, a document that is not there, filters that exclude each other
    assert verbs.search(["custody"], jurisdiction="narnia")["status"] == "error"
    assert "known" in verbs.search(["custody"], issuer="sec")["error"]
    assert verbs.search(["custody"], document="nosuch")["status"] == "not_found"
    assert "known" in verbs.search(["custody"], topic="nosuch")["error"]  # a tag outside the vocabulary is refused
    assert verbs.search(["custody"], topic="safeguarding", firm_type="payment-institution")["status"] == "not_found"
    assert verbs.search(["custody"], topic="fraud")["status"] == "not_found"  # the untagged jmlsg-g never matches
    listed = verbs.catalogue(topic="aml")["result"]
    assert [d["document_id"] for d in listed["documents"]] == ["eba-g"] and "safeguarding" in listed["vocabulary"]["topics"]
    assert "nosuch" in verbs.search(["custody"], document=["eudoc", "nosuch"])["error"]
    empty = verbs.search(["custody"], jurisdiction="eu", issuer="jmlsg")
    assert empty["status"] == "not_found" and "jurisdiction=['eu']" in empty["error"] and "issuer=['jmlsg']" in empty["error"]
    assert verbs.search(["custody"], document="eudoc", source="uk")["status"] == "not_found"
    pinpoint = verbs.search(["custody"], document="eudoc#Article 5")  # a provision is not a document: never widened
    assert pinpoint["status"] == "error" and "'eudoc#Article 5'" in pinpoint["error"] and "get" in pinpoint["error"]
    assert "whole document" in verbs.search(["custody"], document="eudoc, Article 5")["error"]
    # without any of the three arguments the envelope is the old one: no scope key
    assert "scope" not in ask()["result"]
    verbs.index._close()


def test_an_answer_with_an_esma_provision_carries_esma_disclaimer_once(tmp_path, monkeypatch):
    """ESMA's licence needs its disclaimer on every transformed output: get, search and validate each carry it
    once in result.warnings when an ESMA provision is returned, on the index and JSON paths alike, and never otherwise."""
    from gateway.adapters import guidance as real
    from sources.esma.documents import DISCLAIMER

    files = {"esma-g": [("1", "custody guidance"), ("2", "more custody guidance")], "esma-h": [("1", "custody again")],
             "eba-g": [("1", "custody guidance from the EBA")]}
    adapter = _scope_adapter("guidance", files, {"esma-g": "ESMA", "esma-h": "ESMA", "eba-g": "EBA"})
    adapter.CAPABILITIES = {"get", "search", "validate"}
    adapter.licence_notice = staticmethod(real.licence_notice)
    for document_id in files:
        path = tmp_path / f"{document_id}.json"
        path.write_text("{}")
        adapter.paths[document_id] = path
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"guidance": adapter})
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    verbs.index._close()
    for indexed in ("", "off"):
        monkeypatch.setenv("LEX_INDEX", indexed)
        for answer in (verbs.get("esma-g"), verbs.validate("esma-g"), verbs.search(["custody"]), verbs.search(["custody"], issuer="esma")):
            assert answer["result"]["warnings"] == [DISCLAIMER], answer
        for answer in (verbs.get("eba-g"), verbs.validate("eba-g"), verbs.search(["custody"], issuer="eba")):
            assert "warnings" not in answer["result"], answer
    verbs.index._close()


def test_search_layer_refuses_an_unknown_value_and_never_widens():
    from gateway import verbs
    bad = verbs.search(["x"], layer="binding")
    assert bad["status"] == "error" and "legislation, rules, guidance" in bad["error"]
    none = verbs.search(["x"], layer="guidance", source="uk")
    assert none["status"] == "not_found" and "layer=['guidance']" in none["error"]


def test_jurisdiction_all_inside_a_list_means_no_jurisdiction_filter():
    from gateway import verbs
    assert verbs.search(["zzzz-none"], jurisdiction=["uk", "ALL"]) == verbs.search(["zzzz-none"])


# ---------------------------------------------------------------- gateway gaps: FCA chapter as document, limit=0, act + provision in get

def test_search_document_takes_an_fca_chapter_and_limit_0_counts_without_hits(monkeypatch):
    from gateway.adapters import fca

    class Fca:  # the real chapter-versus-provision test, on made-up chapters
        NAME = "fca"
        CAPABILITIES = {"get", "search"}
        LAYERS = ("rules",)
        names_document = staticmethod(fca.names_document)
        documents = staticmethod(lambda: ["cass13"])
        provisions = staticmethod(lambda document_id: [provision("fca", "cass13", "CASS 13.1.1R", "CASS 13.1.1R", "client money")])

        @staticmethod
        def resolve(ref):
            return fca.resolve_explicit(ref)

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"fca": Fca})
    monkeypatch.setenv("LEX_INDEX", "off")
    for ref in ("cass13", "CASS 13"):
        found = verbs.search(["client money"], document=ref)
        assert found["status"] == "ok" and found["result"]["scope"]["documents"] == ["cass13"], ref
    assert verbs.search(["client money"], document="cass99")["status"] == "not_cached"
    assert verbs.search(["client money"], document="CASS 13.1.1")["status"] == "error"  # a provision stays refused

    for mode in (None, "auto"):  # limit=0: how many and where, no hits listed
        counted = verbs.search(["client money"], limit=0, mode=mode)
        assert counted["status"] == "ok" and counted["provisions"] == []
        assert counted["result"]["total"] == 1 and counted["result"]["facets"]["documents"][0]["document_id"] == "cass13"
        assert verbs.search(["nothing here"], limit=0, mode=mode)["status"] == "not_found"


def test_get_does_not_drop_the_provision_named_beside_an_act(tmp_path, monkeypatch):
    adapter = _scope_adapter("eu", {"eudoc": [("1", "one"), ("2", "two")]})
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"eu": adapter})
    monkeypatch.setenv("LEX_INDEX", "off")
    whole = [u["id"] for u in verbs.get("eudoc", limit=0)["provisions"]]
    assert whole == ["1", "2"]
    for ref in ("eudoc label 2", "label 2 eudoc"):
        assert [u["id"] for u in verbs.get(ref)["provisions"]] == ["2"], ref
    assert [u["id"] for u in verbs.get("eudoc", provision="label 2")["provisions"]] == ["2"]  # provision= wins
    missing = verbs.get("eudoc Article 9")
    assert missing["status"] == "not_found" and "Article 9" in missing["error"] and not missing["provisions"]


def test_get_does_not_split_a_whole_document_reference_with_a_year_or_number_in_it(monkeypatch):
    docs = {"uksi/2017/752": "Payment Services Regulations 2017", "2017:11": "FFFS 2017:11"}

    class Adapter:
        NAME = "uk"
        CAPABILITIES = {"get"}
        LAYERS = ("legislation",)
        documents = staticmethod(lambda: sorted(docs))
        provisions = staticmethod(lambda document_id: [provision("uk", document_id, "1", "1", "text"), provision("uk", document_id, "2", "2", "more")])

        @staticmethod
        def resolve(ref):
            return next(((d, None) for d, title in docs.items() if ref.strip() in (d, title)), None)

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"uk": Adapter})
    monkeypatch.setenv("LEX_INDEX", "off")
    for ref in ("Payment Services Regulations 2017", "FFFS 2017:11"):
        found = verbs.get(ref)
        assert found["status"] == "ok" and len(found["provisions"]) == 2, ref
    chapter = verbs.get("FFFS 2017:11 3 kap. 1 §")  # the act resolves, the tail names a provision it lacks
    assert chapter["status"] == "not_found" and "3 kap. 1 §" in chapter["error"]
    assert verbs.get("FFFS 2017:11 Chapter 3")["status"] == "not_found"


def test_a_query_of_only_common_words_is_not_run_but_a_quoted_phrase_and_a_distinctive_word_are(tmp_path, monkeypatch):
    """Issue 85: a query made only of the words in gateway/common_words.py is not run; any other word makes the phrase run
    exactly; a quoted phrase of two or more words always runs. Index and JSON paths agree on every envelope."""
    files = {"doc": [("1", "a duty of care to the client"), ("2", "the client must keep custody of the assets"),
                     ("3", "custody is held, and the firm shall not disclose it"), ("4", "nothing else here")]}
    adapter = _scope_adapter("uk", files)
    path = tmp_path / "doc.json"
    path.write_text("{}")
    adapter.paths["doc"] = path
    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"uk": adapter})
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    verbs.index._close()

    def ask(queries, **kwargs):
        answers = []
        for indexed in ("", "off"):
            monkeypatch.setenv("LEX_INDEX", indexed)
            answers.append(verbs.search(queries, limit=50, **kwargs))
        assert answers[0] == answers[1], (queries, kwargs)
        return answers[0]

    def ids(answer):
        return [hit["id"] for hit in answer["provisions"]]

    refused = ask(["the"])  # rule 1: refused, and says so
    assert refused["status"] == "not_run" and refused["provisions"] == [] and "no search ran" in refused["error"]
    assert "the" in refused["error"] and "distinctive word" in refused["hint"] and "quote" in refused["hint"]
    assert refused["result"] == {"ignored_terms": ["the"], "ignored_queries": ["the"], "reason": "only_common_words"}
    assert ask(["of the"])["status"] == "not_run" and ask(["and or"])["status"] == "not_run" and ask(['"the"'])["status"] == "not_run"
    assert ids(ask(["duty of care"])) == ["1"]  # rule 2: one unlisted word and the phrase is searched exactly, "of" included
    assert ids(ask(["care of duty"])) == []
    assert ids(ask(["not"])) == ["3"]  # a word that changes meaning is never on the list
    assert ids(ask(['"of the"'])) == ["2"]  # rule 3: a quoted phrase of two or more words is searched as written
    mixed = ask(["the", "custody"])  # rule 5
    assert ids(mixed) == ["2", "3"] and mixed["result"]["ignored_queries"] == ["the"] and mixed["result"]["ignored_terms"] == ["the"]
    auto = ask(["custody the"], mode="auto")  # rule 4: no phrase "custody the", so the words are ANDed without "the"
    assert auto["result"]["answered_by"] == "all_words" and ids(auto) == ["2", "3"]
    assert auto["result"]["ignored_terms"] == ["the"] and "ignored_queries" not in auto["result"]
    assert ask(["the"], mode="auto")["status"] == "not_run"
    assert ask(['"of the"'], mode="auto")["result"]["answered_by"] == "phrase"
    assert "ignored_terms" not in ask(["custody"])["result"]  # nothing left out: the answer is the old one
    verbs.index._close()


def test_a_bare_string_is_one_query_not_its_characters():
    # A bare "the" used to be iterated as "t", "h", "e" and searched letter by letter.
    answer = verbs.search("the", source="eu")
    assert answer["status"] == "not_run"
    assert answer["result"]["ignored_queries"] == ["the"]
