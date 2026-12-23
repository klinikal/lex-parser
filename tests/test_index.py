"""The persistent index (gateway/index.py): it answers exactly as reading the JSON does, and stays current.

The equivalence test is the contract: a recorded set of calls (tests/gateway_calls.py) answered with
the index off and on must be identical byte for byte. It runs on made-up documents in the per-change
tier and on the real cache in the `documents` tier. The rest check what the issue asks of the file
itself: the rows follow one changed, added or removed file, a rebuild gives the same rows, a damaged
or locked index never reaches the caller, two processes can share it, and a warm call is fast.
"""

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

import gateway_calls
from common.paths import OUTPUT_DIR
from gateway import index, registry, verbs
from gateway.adapters import au, ca, eu, fca, guidance, ie, nl, se, uk
from sources.fca import crawl
from sources.nl import export

ROOT = Path(__file__).resolve().parent.parent
NL_FIXTURE = ROOT / "sources" / "nl" / "tests" / "fixtures" / "wft_slice.xml"


def _node(id, label, text, trailing=None, **kids):
    node = {"id": id, "label": label, "text": text, **kids}
    if trailing:
        node["trailing_text"] = trailing
    return node


def _uk_doc(*extra, term="the 2099 Act"):
    return {
        "document": {"source_url": "http://example.test/uksi/2099/1", "title": "The Example Regulations 2099"},
        "articles": [{"paragraphs": [
            _node("regulation-1", "regulation 1", "A client must keep client money apart.",
                  points=[_node("regulation-1-a", "regulation 1(a)", "in a separate account;"),
                          _node("regulation-1-b", "regulation 1(b)", "safeguarding it,")]),
            _node("regulation-2", "regulation 2", "Safeguarding of   custody assets."),
            _node("regulation-2", "regulation 2", "A second regulation printed with the same number."),
            *extra,
        ]}],
        "annexes": [],
        "definitions": [{"term": term, "aliases": ["the Act"], "text": "means the Example Act 2099"},
                        {"term": "client", "aliases": [], "text": "means a person"}],
    }


def _write(directory, name, data):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    """Made-up UK and Dutch documents, every other source empty, nothing of the real cache in sight."""
    for module, name, directory in ((uk, "UK_OUTPUT_DIR", "uk"), (nl, "NL_OUTPUT_DIR", "nl"), (au, "AU_OUTPUT_DIR", "au"),
                                    (ca, "CA_OUTPUT_DIR", "ca"), (ie, "IE_OUTPUT_DIR", "ie"), (se, "SE_OUTPUT_DIR", "se"),
                                    (fca, "FCA_CACHE_DIR", "fca"), (crawl, "FCA_CACHE_DIR", "fca"),
                                    (guidance, "GUIDANCE_DIR", "guidance")):
        monkeypatch.setattr(module, name, tmp_path / directory)
    monkeypatch.setattr(eu, "OUTPUT_DIR", tmp_path / "eu")
    monkeypatch.setattr(eu, "_ONDEMAND", tmp_path / "eu" / "ondemand")
    monkeypatch.setattr(eu, "CONVERSION_INDEX_PATH", tmp_path / "none.json")
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "index" / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    index._close()
    _write(tmp_path / "uk", "uksi-2099-1.json", _uk_doc())
    _write(tmp_path / "uk", "uksi-2099-2.json", _uk_doc(term="the second Act"))
    _write(tmp_path / "nl", "BWBR0020368.json", export.to_json(NL_FIXTURE))
    yield tmp_path
    index._close()


def _answers(calls, indexed):
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        return gateway_calls.run(calls)
    finally:
        os.environ.pop("LEX_INDEX", None)


def _same(calls):
    """Answer `calls` from the JSON and from the index; the two lists must be identical."""
    before, after = _answers(calls, indexed=False), _answers(calls, indexed=True)
    different = []
    for call, a, b in zip(calls, before, after):
        if call[0] == "sources":  # the one deliberate difference: `sources` also says how current the index is
            old, new = json.loads(a), json.loads(b)
            assert old["result"].pop("index") == {"enabled": False} and new["result"].pop("index")["enabled"] is True
            a, b = json.dumps(old), json.dumps(new)
        if a != b:
            different.append((call, a, b))
    assert not different, f"{len(different)} of {len(calls)} calls differ; first: {different[0][0]}\n{different[0][1][:600]}\n{different[0][2][:600]}"
    return after


def test_a_provision_differing_by_case_or_abbreviation_resolves_only_to_the_one_it_names(corpus):
    # #71 part 4: "reg 1" for "regulation 1", never another provision, and the index agrees with the JSON
    _write(corpus / "uk", "uksi-2099-3.json", _uk_doc(
        _node("section-7", "section 7", "A section."), _node("schedule-7", "Schedule 7", "A schedule."),
        _node("section-9", "section 9", "One."), _node("section-9b", "Section 9", "Printed twice, in two cases.")))

    def labels(provision, document="uksi/2099/3"):
        found = []
        for indexed in (False, True):
            os.environ["LEX_INDEX"] = "" if indexed else "off"
            try:
                answer = verbs.get(document, provision=provision)
            finally:
                os.environ.pop("LEX_INDEX", None)
            found.append((answer["status"], [p["id"] for p in answer["provisions"]]))
        assert found[0] == found[1]
        return found[0]

    assert labels("reg. 1(a)") == ("ok", ["regulation-1-a"])
    assert labels("Reg 1") == labels("regulation 1") == ("ok", ["regulation-1", "regulation-1-a", "regulation-1-b"])
    assert labels("s 7") == ("ok", ["section-7"])      # not "Schedule 7"
    assert labels("sch 7")[0] == "not_found"            # only art, s, sec and reg are abbreviations
    assert labels("s 9")[0] == "not_found"              # two spellings differ only by case: never guess
    assert labels("art 1(a)")[0] == "not_found"        # "article" is not "regulation"
    assert labels("reg1")[0] == "not_found"


def test_the_index_answers_exactly_as_the_json_does_on_made_up_documents(corpus):
    calls = gateway_calls.build_calls()
    assert len(calls) > 150
    answers = _same(calls)
    statuses = {json.loads(a)["status"] for a in answers if a.startswith("{")}
    assert {"ok", "not_found", "not_cached"} <= statuses
    assert not [a for a in answers if a.startswith("RAISED")]
    # ...and the answers really came from the index, not from a quiet fallback to the JSON
    assert not [a for a in answers if '"index": "not used' in a]


def test_a_repeated_label_a_dated_version_and_too_large_are_answered_alike(corpus):
    many = [_node(f"regulation-{n}", f"regulation {n}", f"Provision {n} on safeguarding.") for n in range(3, 260)]
    _write(corpus / "uk", "uksi-2099-3.json", _uk_doc(*many))
    _write(corpus / "uk", "uksi-2099-3@2025-01-01.json", _uk_doc())  # a dated file is no document of its own
    calls = [("get", {"ref": "uksi/2099/3"}), ("get", {"ref": "uksi/2099/3", "limit": 0}),
             ("get", {"ref": "uksi/2099/3", "limit": 5, "offset": -3}),
             ("get", {"ref": "uksi/2099/1", "provision": "regulation 2"}),
             ("get", {"ref": "uksi/2099/1", "provision": "regulation-1-a"}),
             ("get", {"ref": "uksi/2099/1", "provision": "regulation 1", "granularity": "document"}),
             ("validate", {"citation": "uksi/2099/1", "quote": "client   money apart"}),
             ("validate", {"citation": "uksi/2099/1", "provision": "regulation 2", "quote": "client money"}),
             ("search", {"queries": ["safeguarding"], "limit": 4}), ("search", {"queries": ["safeguarding"], "source": ["uk", "nl"]}),
             ("define", {"term": "THE ACT"})]
    answers = _same(calls)
    assert json.loads(answers[0])["status"] == "too_large"
    assert json.loads(answers[3])["result"]["returned"] == 2  # the number printed twice returns both


def test_a_search_over_several_sources_covers_each_of_them(corpus):
    both = verbs.search(["bank", "safeguarding"], source=["uk", "nl"], limit=50)
    assert {hit["source"] for hit in both["provisions"]} == {"uk", "nl"}
    assert both["source"] == ["uk", "nl"]
    assert {hit["source"] for hit in verbs.search(["safeguarding"], source="uk")["provisions"]} == {"uk"}
    assert verbs.search(["safeguarding"], source=["uk", "nowhere"])["status"] == "error"


def _real_cache_calls(tmp_path, monkeypatch):
    if len(verbs.registry.ADAPTERS["uk"].documents()) < 3:
        pytest.skip("the real cache is not populated")
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    index._close()
    calls = gateway_calls.build_calls()
    assert len(calls) > 1000
    return calls


@pytest.mark.documents
def test_the_index_answers_exactly_as_the_json_does_on_the_real_cache(tmp_path, monkeypatch):
    """A spread of the recorded calls: every search, and about 300 of the rest taken evenly across
    every source and document. The JSON path re-reads a whole document per call, so replaying all
    of them takes minutes; that is the `slow` test below, for a change to the index itself.
    What is left is mostly fixed cost: one full index build and one full read of the JSON."""
    calls = _real_cache_calls(tmp_path, monkeypatch)
    # Grouped by source: the JSON path keeps its in-memory index for two source filters only, so
    # searches that alternate between filters rebuild it (seconds each time) for no extra proof.
    searches = sorted((call for call in calls if call[0] in ("search", "sources")), key=lambda call: str(call[1].get("source")))
    others = [call for call in calls if call[0] not in ("search", "sources")]
    sample = others[:: max(1, len(others) // 300)]
    # an unscoped define reads every glossary on the JSON path: three of them prove what nine would
    unscoped = [call for call in sample if call[0] == "define" and call[1].get("source") is None]
    sample = [call for call in sample if call not in unscoped[3:]]
    _same(searches + sample)


@pytest.mark.slow
def test_every_recorded_call_is_answered_alike_on_the_real_cache(tmp_path, monkeypatch):
    _same(_real_cache_calls(tmp_path, monkeypatch))


# ---------------------------------------------------------------- what is in the file

def _rows(connection):
    """Everything the index holds about documents and units, without the clock."""
    documents = connection.execute(
        "SELECT source, document_id, seq, path, size, mtime_ns, stamp, units, warnings, facts, error FROM documents ORDER BY id").fetchall()
    units = connection.execute(
        "SELECT d.source, d.document_id, u.pos, u.unit_id, u.label, u.url, u.text, u.data FROM units u "
        "JOIN documents d ON d.id = u.doc ORDER BY u.id").fetchall()
    return documents, units


def _connection():
    with index.LOCK:
        return index.connect()


def test_building_the_index_twice_from_the_same_output_gives_the_same_rows(corpus):
    index.reindex(full=True)
    first = _rows(_connection())
    assert first[1], "nothing was indexed"
    index.reindex(full=True)
    assert _rows(_connection()) == first


def test_a_changed_an_added_and_a_removed_file_each_update_exactly_the_affected_rows(corpus):
    index.reindex()
    connection = _connection()
    ids = lambda: dict(connection.execute("SELECT document_id, id FROM documents WHERE source='uk'"))  # noqa: E731
    units_of = lambda doc: connection.execute(  # noqa: E731
        "SELECT u.id, u.text FROM units u JOIN documents d ON d.id = u.doc WHERE d.document_id=? ORDER BY u.pos", (doc,)).fetchall()
    before = {doc: units_of(doc) for doc in ("uksi/2099/1", "uksi/2099/2")}
    nl_before = connection.execute("SELECT count(*) FROM units u JOIN documents d ON d.id=u.doc WHERE d.source='nl'").fetchone()

    changed = _uk_doc()
    changed["articles"][0]["paragraphs"][1]["text"] = "Rewritten words about escrow."
    _write(corpus / "uk", "uksi-2099-2.json", changed)
    assert index.refresh().changed == 1
    assert units_of("uksi/2099/1") == before["uksi/2099/1"], "an untouched document was re-read"
    assert [text for _id, text in units_of("uksi/2099/2")][3] == "Rewritten words about escrow."
    assert verbs.search(["escrow"])["provisions"][0]["document_id"] == "uksi/2099/2"
    assert verbs.search(["custody"], source="uk")["provisions"][0]["document_id"] == "uksi/2099/1", "the old text is still indexed"

    _write(corpus / "uk", "uksi-2099-4.json", _uk_doc())
    assert index.refresh().changed == 1
    assert sorted(ids()) == ["uksi/2099/1", "uksi/2099/2", "uksi/2099/4"]

    (corpus / "uk" / "uksi-2099-1.json").unlink()
    assert index.refresh().changed == 1
    assert sorted(ids()) == ["uksi/2099/2", "uksi/2099/4"]
    assert units_of("uksi/2099/1") == []
    assert verbs.get("uksi/2099/1", source="uk")["status"] == "not_cached"
    assert connection.execute("SELECT count(*) FROM units u JOIN documents d ON d.id=u.doc WHERE d.source='nl'").fetchone() == nl_before
    assert connection.execute("SELECT count(*) FROM refs WHERE doc NOT IN (SELECT id FROM documents)").fetchone() == (0,)
    assert index.refresh().changed == 0, "a second sweep found work where there was none"


def test_a_source_that_cannot_be_listed_or_read_is_reported_as_skipped_not_hidden(corpus, monkeypatch):
    (corpus / "uk" / "uksi-2099-2.json").write_text("{not json", encoding="utf-8")
    result = verbs.search(["safeguarding"])
    assert result["status"] == "partial"
    assert [s["document_id"] for s in result["result"]["skipped"]] == ["uksi/2099/2"]
    assert verbs.get("uksi/2099/2", source="uk")["status"] == "error"
    _write(corpus / "uk", "uksi-2099-2.json", _uk_doc())  # repaired: read again at the next sweep
    assert verbs.search(["safeguarding"])["status"] == "ok"


def test_every_indexed_adapter_names_the_file_of_each_document_it_lists():
    for name, adapter in registry.ADAPTERS.items():
        assert index.indexed(adapter), f"{name} has no cache_paths(): its reads would never use the index"
        paths = adapter.cache_paths()
        assert set(paths) == set(adapter.documents()), name


# ---------------------------------------------------------------- when the index cannot be used

def test_a_damaged_index_is_rebuilt_and_the_call_still_answers(corpus):
    verbs.search(["safeguarding"])
    index._close()
    target = index.path()
    target.write_bytes(b"this is not a database" * 500)
    result = verbs.get("uksi/2099/1", source="uk", provision="regulation 1")
    assert result["status"] == "ok" and result["result"]["returned"] == 3  # the regulation and its two points
    assert verbs.search(["safeguarding"])["status"] == "ok"
    assert sqlite3.connect(str(target)).execute("SELECT count(*) FROM documents").fetchone()[0] == 3


def test_an_index_of_an_older_layout_is_rebuilt(corpus):
    verbs.search(["safeguarding"])
    index._close()
    with sqlite3.connect(str(index.path())) as old:
        old.execute("UPDATE meta SET value='1' WHERE key='schema'")
    assert verbs.search(["safeguarding"], jurisdiction="uk")["status"] == "ok"
    assert sqlite3.connect(str(index.path())).execute("SELECT value FROM meta WHERE key='schema'").fetchone() == (str(index.SCHEMA),)


def test_a_missing_index_is_built_again_and_an_unwritable_place_reads_the_json(corpus, monkeypatch):
    verbs.search(["safeguarding"])
    index._close()
    index.path().unlink()
    assert verbs.search(["safeguarding"])["status"] == "ok" and index.path().exists()
    blocked = corpus / "file"
    blocked.write_text("in the way")
    monkeypatch.setenv("LEX_INDEX_PATH", str(blocked / "lex.sqlite"))  # a folder cannot be made inside a file
    index._close()
    result = verbs.get("uksi/2099/1", source="uk", provision="regulation 1")
    assert result["status"] == "ok" and result["result"]["index"].startswith("not used: ")
    assert verbs.search(["safeguarding"])["status"] == "ok"
    assert verbs.define("client")["status"] == "ok"


def test_an_index_locked_by_another_writer_falls_back_to_the_json_and_says_so(corpus, monkeypatch):
    verbs.search(["safeguarding"])
    monkeypatch.setattr(index, "BUSY_SECONDS", 0.05)
    index._close()
    holder = sqlite3.connect(str(index.path()), isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        changed = _uk_doc()
        changed["articles"][0]["paragraphs"][0]["text"] = "Word about escrow."
        _write(corpus / "uk", "uksi-2099-1.json", changed)  # work for the index to do, which it cannot write
        result = verbs.get("uksi/2099/1", source="uk", provision="regulation 1")
        assert result["status"] == "ok"
        assert result["provisions"][0]["text"] == "Word about escrow."
        assert "locked" in result["result"]["index"]
        assert verbs.search(["escrow"])["provisions"][0]["document_id"] == "uksi/2099/1"
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    index._close()
    assert "index" not in verbs.get("uksi/2099/1", source="uk", provision="regulation 1")["result"]


def test_the_index_can_be_switched_off(corpus, monkeypatch):
    monkeypatch.setenv("LEX_INDEX", "off")
    assert verbs.search(["safeguarding"])["status"] == "ok"
    assert not index.path().exists()


def test_the_check_runs_at_start_up_only_unless_asked_to_run_always(corpus, monkeypatch):
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    index._close()
    assert verbs.search(["escrow"])["status"] == "not_found"
    changed = _uk_doc()
    changed["articles"][0]["paragraphs"][0]["text"] = "Word about escrow."
    _write(corpus / "uk", "uksi-2099-1.json", changed)
    assert verbs.search(["escrow"])["status"] == "not_found", "the index was re-checked without being asked"
    assert index.refresh().changed == 1  # what an ingest or a regen script does
    assert verbs.search(["escrow"])["status"] == "ok"
    changed["articles"][0]["paragraphs"][0]["text"] = "Word about trust."
    _write(corpus / "uk", "uksi-2099-1.json", changed)
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    assert verbs.search(["trust"])["status"] == "ok"
    monkeypatch.setenv("LEX_INDEX_CHECK", "never")
    _write(corpus / "uk", "uksi-2099-5.json", _uk_doc())
    assert verbs.get("uksi/2099/5", source="uk", limit=1)["status"] == "ok"  # read from the JSON: the index does not have it
    assert verbs.search(["escrow"])["status"] == "not_found"


def test_ingest_brings_the_index_up_to_date(corpus, monkeypatch):
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    index._close()
    assert verbs.search(["escrow"])["status"] == "not_found"

    def fake_ingest(ref, force=False):
        changed = _uk_doc()
        changed["articles"][0]["paragraphs"][0]["text"] = "Word about escrow."
        _write(corpus / "uk", "uksi-2099-1.json", changed)
        return {"status": "ok"}

    monkeypatch.setattr(uk, "ingest", fake_ingest)
    assert verbs.ingest("uksi/2099/1", source="uk")["status"] == "ok"
    assert verbs.search(["escrow"])["status"] == "ok"


def test_a_refresh_that_loses_the_write_lock_says_so_and_the_next_read_sweeps_again(corpus, monkeypatch):
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    index._close()
    assert verbs.search(["escrow"])["status"] == "not_found"  # first sweep done: this process will not look again by itself
    monkeypatch.setattr(index, "BUSY_SECONDS", 0.05)
    index._close()
    verbs.search(["escrow"])
    holder = sqlite3.connect(str(index.path()), isolation_level=None)  # a second, real connection holding the write lock
    holder.execute("BEGIN IMMEDIATE")

    def fake_ingest(ref, force=False):
        changed = _uk_doc()
        changed["articles"][0]["paragraphs"][0]["text"] = "Word about escrow."
        _write(corpus / "uk", "uksi-2099-1.json", changed)
        return {"status": "ok"}

    monkeypatch.setattr(uk, "ingest", fake_ingest)
    try:
        result = verbs.ingest("uksi/2099/1", source="uk")
        assert result["status"] == "ok"
        assert "locked" in result["result"]["index"]
        assert any("index was not updated" in w for w in result["result"]["warnings"])
        refreshed = index.refresh({"uk"})
        assert not refreshed and "uk" in refreshed.failed
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    assert verbs.search(["escrow"])["provisions"][0]["document_id"] == "uksi/2099/1", "the process never swept again"


def test_a_busy_writer_costs_one_wait_not_one_per_read(corpus, monkeypatch):
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    verbs.search(["safeguarding"])
    monkeypatch.setattr(index, "BUSY_SECONDS", 0.3)
    index._close()
    holder = sqlite3.connect(str(index.path()), isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    changed = _uk_doc()
    changed["articles"][0]["paragraphs"][0]["text"] = "Word about escrow."
    _write(corpus / "uk", "uksi-2099-1.json", changed)
    try:
        verbs.search(["escrow"])
        started = time.perf_counter()
        assert verbs.search(["escrow"])["provisions"][0]["document_id"] == "uksi/2099/1"  # from the JSON
        assert time.perf_counter() - started < 0.25, "the second read waited for the lock again"
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def test_a_parser_or_adapter_code_change_re_indexes_its_source_only(corpus, monkeypatch):
    index.reindex()
    connection = _connection()
    stamps = lambda source: connection.execute("SELECT stamp FROM documents WHERE source=?", (source,)).fetchall()  # noqa: E731
    uk_before, nl_before = stamps("uk"), stamps("nl")
    monkeypatch.setitem(index._code_prints, uk.__file__, "another build of the uk adapter")
    assert index.refresh().changed == 2 and not index.refresh().failed
    assert stamps("uk") != uk_before and stamps("nl") == nl_before


def test_the_code_fingerprint_follows_the_adapter_and_what_it_imports():
    names = {file.name for file in index._code_files(uk)}
    assert {"uk.py", "schema.py", "resolve.py"} <= names
    assert "test_index.py" not in names
    assert index._code_print(uk) != index._code_print(nl)


def test_an_adapter_outside_the_repo_still_gets_a_fingerprint(tmp_path):
    outside = tmp_path / "adapter.py"
    outside.write_text("NAME = 'x'\n", encoding="utf-8")
    fake = type(sys)("fake_adapter")
    fake.__file__, fake.NAME = str(outside), "x"
    assert index._code_print(fake)


def test_a_same_size_rewrite_with_the_old_mtime_is_re_read(corpus):
    index.reindex()
    file = corpus / "uk" / "uksi-2099-1.json"
    old = os.stat(file)
    text = file.read_text(encoding="utf-8").replace("client money", "client monie")  # same size
    file.write_text(text, encoding="utf-8")
    os.utime(file, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert os.stat(file).st_size == old.st_size and os.stat(file).st_mtime_ns == old.st_mtime_ns
    assert index.refresh().changed == 1


def test_a_document_that_failed_to_index_is_not_parsed_again_until_it_changes(corpus, monkeypatch):
    (corpus / "uk" / "uksi-2099-2.json").write_text("{not json", encoding="utf-8")
    index.reindex()
    row = _connection().execute("SELECT stamp, error FROM documents WHERE document_id='uksi/2099/2'").fetchone()
    assert row[0] is not None and row[1]
    index._code_prints.clear()  # a new process
    work = index._plan(_connection(), list(registry.ADAPTERS).index("uk"), "uk", uk)
    assert work["index"] == [] and not work["changed"], "a failed document would be parsed again with nothing changed"
    _write(corpus / "uk", "uksi-2099-2.json", _uk_doc())
    assert index.refresh().changed == 1
    assert _connection().execute("SELECT error FROM documents WHERE document_id='uksi/2099/2'").fetchone() == (None,)


def test_a_unit_without_an_id_fails_its_document_not_the_sweep(corpus, monkeypatch):
    real = uk.provisions
    monkeypatch.setattr(uk, "provisions", lambda document_id: [{"label": "x", "url": "u"}] if document_id == "uksi/2099/2" else real(document_id))
    assert index.refresh().ok
    errors = dict(_connection().execute("SELECT document_id, index_error FROM documents WHERE source='uk'"))
    assert errors["uksi/2099/2"] and errors["uksi/2099/1"] is None
    assert verbs.get("uksi/2099/1", source="uk")["status"] == "ok"


def test_a_facts_or_issuer_reader_that_raises_is_recorded_not_swallowed(corpus, monkeypatch):
    def broken(document_id):
        raise ValueError("no facts")

    monkeypatch.setattr(uk, "facts", broken, raising=False)
    monkeypatch.setattr(uk, "issuer_of", broken, raising=False)
    index.refresh({"uk"})
    rows = _connection().execute("SELECT index_error, units FROM documents WHERE source='uk'").fetchall()
    assert rows and all(error and "no facts" in error and units == 0 for error, units in rows)


def test_definition_and_extras_lookups_use_an_index_not_a_scan(corpus):
    index.reindex()
    connection = _connection()
    plan = " ".join(row[-1] for row in connection.execute(
        "EXPLAIN QUERY PLAN SELECT d.source, d.document_id, f.data FROM definition_keys k JOIN definitions f ON f.doc = k.doc AND f.pos = k.pos "
        "JOIN documents d ON d.id = k.doc WHERE k.key = ? GROUP BY k.doc, k.pos", ("client",)))
    assert "SCAN f" not in plan and "definitions_doc_pos" in plan, plan
    plan = " ".join(row[-1] for row in connection.execute(
        "EXPLAIN QUERY PLAN SELECT u.data FROM units u JOIN documents d ON d.id = u.doc "
        "WHERE d.source=? AND d.document_id=? AND u.unit_id=? ORDER BY u.id LIMIT 1", ("uk", "uksi/2099/1", "regulation-1")))
    assert "units_doc_unit" in plan, plan


def test_sources_reports_when_the_index_was_last_brought_up_to_date(corpus):
    assert verbs.list_sources()["result"]["index"] == {"enabled": True, "built": False}
    verbs.search(["safeguarding"])
    report = verbs.list_sources()["result"]["index"]
    assert report["built"] and report["documents"] == 3 and report["updated"]


def test_the_reindex_command_reports_what_it_did(corpus, capsys):
    from gateway import cli

    assert cli.main(["reindex"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["indexed"] and first["documents_changed"] == 3
    assert cli.main(["reindex"]) == 0 and json.loads(capsys.readouterr().out)["documents_changed"] == 0
    assert cli.main(["reindex", "--full"]) == 0 and json.loads(capsys.readouterr().out)["documents_changed"] == 3


def test_an_adapter_without_index_hooks_is_read_from_its_json(monkeypatch):
    """A source that does not say which file each document is (a test double, a new source) keeps working."""
    from gateway.schema import provision

    class Plain:
        NAME, CAPABILITIES = "plain", {"get", "search", "define", "validate"}
        LAYERS = ("legislation",)
        documents = staticmethod(lambda: ["d"])
        resolve = staticmethod(lambda ref: ("d", None))
        provisions = staticmethod(lambda document_id: [provision("plain", "d", "1", "Article 1", "plain words")])
        definitions = staticmethod(lambda document_id: [{"term": "plain", "aliases": []}])

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"plain": Plain})
    assert verbs.search(["plain"])["provisions"][0]["snippet"] == "**plain** words"
    assert verbs.get("d", source="plain")["provisions"][0]["id"] == "1"
    assert verbs.define("plain")["result"]["definitions"][0]["document_id"] == "d"
    assert verbs.validate("d", source="plain", quote="plain words")["result"]["quote_found"] is True


# ---------------------------------------------------------------- two processes

_WRITER = """
import json, os, sys
from pathlib import Path
from gateway import index
target = Path(sys.argv[1])
for n in range(25):
    doc = json.loads(target.read_text())
    doc["articles"][0]["paragraphs"][0]["text"] = f"A client must keep money apart, edition {n}."
    # whole or not at all: this test is about two processes sharing the index, and a reader that
    # met a half-written file would report that document unreadable, as it always has
    part = target.with_suffix(".part")
    part.write_text(json.dumps(doc))
    os.replace(part, target)
    assert index.refresh() is not None
print("writer done")
"""
_READER = """
from gateway import verbs
for n in range(60):
    for result in (verbs.search(["client"]), verbs.get("uksi/2099/1", limit=3), verbs.define("client"), verbs.validate("uksi/2099/1")):
        assert result["status"] in ("ok", "not_found"), result
        assert not (result["result"] or {}).get("index"), result  # never had to fall back
print("reader done")
"""


def test_one_process_ingesting_and_one_searching_neither_errors(tmp_path):
    output = tmp_path / "output"
    path = _write(output / "uk", "uksi-2099-1.json", _uk_doc())
    env = {**os.environ, "LEXPARSER_OUTPUT_DIR": str(output), "LEX_INDEX_PATH": str(tmp_path / "lex.sqlite"),
           "LEX_INDEX_CHECK": "always", "PYTHONPATH": str(ROOT)}
    env.pop("LEX_INDEX", None)
    subprocess.run([sys.executable, "-m", "gateway.cli", "reindex"], env=env, cwd=ROOT, check=True, capture_output=True)
    writer = subprocess.Popen([sys.executable, "-c", _WRITER, str(path)], env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    reader = subprocess.Popen([sys.executable, "-c", _READER], env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out = [(p, *p.communicate(timeout=240)) for p in (writer, reader)]
    for process, stdout, stderr in out:
        assert process.returncode == 0, stderr[-2000:]
    assert "writer done" in out[0][1] and "reader done" in out[1][1]


# ---------------------------------------------------------------- how fast (the `slow` tier)

@pytest.mark.slow
def test_a_warm_call_is_fast_whatever_the_size_of_the_cache(tmp_path, monkeypatch):
    """Generous multiples of the targets in the issue (search 30 ms, get/validate/define 20 ms, start-up sweep
    100 ms): this fails if a call goes back to reading documents, not if the machine is a little slow."""
    if sum(len(a.documents()) for a in registry.ADAPTERS.values()) < 100:
        pytest.skip("needs the full cache in output/")
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "start")
    index._close()
    index.reindex(full=True)
    index._close()

    def best(call, repeat=5):
        times = []
        for _ in range(repeat):
            started = time.perf_counter()
            result = call()
            times.append(time.perf_counter() - started)
        return min(times), result

    started = time.perf_counter()
    verbs.get("uksi/2017/752", provision="regulation 1", limit=1)
    assert time.perf_counter() - started < 1.5, "start-up sweep of an unchanged cache"
    searches = [(["safeguarding"], {}), (["safeguarding", "custody"], {}), (["bank"], {"source": "nl"}), (["client"], {"source": "uk"})]
    for queries, kwargs in searches:
        seconds, result = best(lambda: verbs.search(queries, **kwargs))
        assert result["status"] in ("ok", "partial") and seconds < 0.15, (queries, seconds)
    for ref, kwargs in (("C2004A00818", {"source": "au"}), ("ukpga/2000/8", {}), ("Wft 3:17", {}), ("mica", {})):
        seconds, result = best(lambda: verbs.get(ref, limit=1, **kwargs))
        assert result["status"] == "ok" and seconds < 0.1, (ref, seconds)
    seconds, _ = best(lambda: verbs.validate("ukpga/2000/8", provision="section 1A"))
    assert seconds < 0.1
    seconds, result = best(lambda: verbs.define("crypto-asset"))
    assert result["status"] == "ok" and seconds < 0.1


def test_changing_a_layer_mapping_re_indexes_the_document(corpus, monkeypatch):
    """The layer is part of what decides re-indexing, so editing an adapter's mapping never leaves a stale column (#78)."""
    def stored():
        connection = index.ready(None)
        return connection.execute("SELECT layer FROM documents WHERE source='uk' AND document_id='uksi/2099/1'").fetchone()[0]

    assert stored() == "legislation"
    monkeypatch.setattr(uk, "LAYERS", ("rules",))
    assert stored() == "rules"
    assert verbs.search(["safeguarding"], layer="rules", source="uk")["provisions"]
    assert not verbs.search(["safeguarding"], layer="legislation", source="uk")["provisions"]


def test_an_unclassified_document_is_still_listed_as_skipped_under_a_layer_filter(corpus):
    """An S.I. nobody declared has no layer; a layer-filtered search must still say it could not read it (#78)."""
    _write(corpus / "ie", "si-2099-1.json", {"not": "an instrument"})
    for indexed in (True, False):
        answer = json.loads(_answers([("search", {"queries": ["x"], "source": "ie", "layer": "rules"})], indexed)[0])
        assert [s["document_id"] for s in answer["result"]["skipped"]] == ["si/2099/1"], indexed


# ---------------------------------------------------------------- facets

FACET_SEARCHES = [
    (["safeguarding", "custody"], {}),
    (["client"], {"source": "uk"}),
    (["bank", "wft"], {}),
    (["bank"], {"source": "nl"}),
    (['"of the"'], {"layer": "legislation"}),  # quoted: a query of common words alone is not run
    (["client"], {"jurisdiction": "uk", "document": "uksi/2099/1"}),
    (["zzzzqqqq"], {}),
]


def _counted_independently(call):
    """What facets should say, from an unlimited search of the same call: its hits, grouped by the documents' own stamps."""
    hits = verbs.search(**call[1], limit=10**6)["provisions"]
    per_document = {}
    for hit in hits:
        key = (hit["source"], hit["document_id"])
        per_document[key] = per_document.get(key, 0) + 1
    out = {"layer": {}, "jurisdiction": {}, "issuer": {}}
    for (source, document_id), count in per_document.items():
        issuer = index.document_issuer(registry.ADAPTERS[source], document_id) if source == "guidance" else None
        for name, value in (("layer", index._layer(source, document_id)),
                            ("jurisdiction", verbs.schema.jurisdiction_for({"source": source, "issuer": issuer})),
                            ("issuer", issuer and issuer.casefold())):
            if value is not None:
                out[name][value] = out[name].get(value, 0) + count
    return len(hits), out, per_document


@pytest.mark.parametrize("indexed", [True, False])
def test_facets_equal_counts_from_an_unlimited_search_whatever_the_limit(corpus, indexed):
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        for queries, kwargs in FACET_SEARCHES:
            total, expected, per_document = _counted_independently(("search", {"queries": queries, **kwargs}))
            for limit in (1, 20, 10**6):
                result = verbs.search(queries, limit=limit, **kwargs)["result"]
                assert (result["total"], result["capped"]) == (total, False), (queries, kwargs, limit)
                facets = result["facets"]
                assert {k: facets[k] for k in expected} == expected, (queries, kwargs, limit)
                top = sorted(per_document.items(), key=lambda item: (-item[1], item[0]))[:10]
                assert [(d["source"], d["document_id"], d["count"]) for d in facets["documents"]] == [(*k, n) for k, n in top]
            assert total or expected == {"layer": {}, "jurisdiction": {}, "issuer": {}}
        assert verbs.search(["client"])["result"]["total"] > 0  # the check above is not vacuous
    finally:
        os.environ.pop("LEX_INDEX", None)


@pytest.mark.parametrize("indexed", [True, False])
def test_a_search_matching_more_than_the_cap_says_so_and_gives_no_partial_facets(corpus, monkeypatch, indexed):
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        monkeypatch.setattr(index, "MATCH_CAP", 2)
        result = verbs.search(["client"], limit=1)["result"]
        assert (result["total"], result["capped"], result["facets"]) == (2, True, None)
    finally:
        os.environ.pop("LEX_INDEX", None)


@pytest.mark.parametrize("indexed", [True, False])
def test_a_repeated_id_matching_only_in_its_second_row_counts_once(corpus, indexed):
    """uksi/2099/1 repeats regulation-2; only the second row holds "second regulation". Search lists it once, so total is 1 per document."""
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        answer = verbs.search(["second regulation"], document="uksi/2099/1")
        assert len(answer["provisions"]) == 1 and answer["result"]["total"] == 1
    finally:
        os.environ.pop("LEX_INDEX", None)


# ---------------------------------------------------------------- heading, within, not_searched

def _placed_corpus(corpus):
    """A UK section with a heading, a Canadian one under two headings, an FCA chapter: each source's own divisions."""
    uk_doc = _uk_doc()
    uk_doc["articles"][0]["title"] = "Keeping client money"
    _write(corpus / "uk", "uksi-2099-1.json", uk_doc)
    section = lambda id, title, text: {"id": id, "label": id.replace("-", " "), "title": title, "paragraphs": [_node(id, id.replace("-", " "), text)]}
    _write(corpus / "ca", "B-1.01.json", {
        "document": {"source_url": "http://example.test/ca"}, "articles": [section("section-1", "Short title", "Placed alpha."),
                                                                          section("section-2", "Meaning", "Placed beta.")],
        "headings": [{"id": "heading-1", "level": 1, "label": "PART I", "title": "Interpretation", "before": "section-1"},
                     {"id": "heading-2", "level": 2, "label": "", "title": "Definitions", "before": "section-2"}],
        "annexes": [], "definitions": []})
    _write(corpus / "fca" / "cobs", "cobs4.json", {"chapter_id": "cobs4", "provision": [
        {"ProvisionName": "COBS 4.1.1", "ProvisionType": "Rules", "Content": "<p>Placed gamma.</p>", "ChapterName": "COBS 4 Communicating",
         "SectionName": "COBS 4.1 Application", "SubSectionName": "Who?"}]})


@pytest.mark.parametrize("indexed", [True, False])
def test_a_hit_says_which_heading_and_divisions_it_stands_in(corpus, indexed):
    """heading: the title of the provision (None where the source gives none); within: the divisions, outermost first."""
    _placed_corpus(corpus)
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        def hit(query, **where):
            (found,) = verbs.search([query], **where)["provisions"]
            return found["heading"], found["within"]

        assert hit("A client must keep", document="uksi/2099/1") == ("Keeping client money", [])  # a UK section: no divisions held
        assert hit("Placed alpha") == ("Short title", ["PART I"])
        assert hit("Placed beta") == ("Meaning", ["PART I", "Definitions"])  # a heading with no label is named by its title
        assert hit("Placed gamma") == (None, ["COBS 4 Communicating", "COBS 4.1 Application", "Who?"])
        assert hit("Safeguarding of custody", document="uksi/2099/2") == (None, [])  # no title, no division: null and []
        # the private key never reaches another verb's answer
        assert all("_place" not in unit for unit in verbs.get("uksi/2099/1", limit=0)["provisions"])
    finally:
        os.environ.pop("LEX_INDEX", None)


@pytest.mark.parametrize("indexed", [True, False])
def test_not_searched_names_the_uncached_fca_chapters_unless_the_source_is_out_of_scope(corpus, indexed):
    """A search reaching the FCA Handbook says only some chapters are cached; one that leaves the Handbook out does not."""
    _placed_corpus(corpus)
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        gap = verbs.search(["gamma"], source="fca")["result"]["not_searched"]
        assert [(e["source"], e["document_id"], e["reason"]) for e in gap] == [("fca", None, "not_cached")]
        assert "only 1 chapter(s) are cached, of COBS" in gap[0]["detail"]
        assert verbs.search(["gamma"])["result"]["not_searched"] == gap  # unscoped: the Handbook is inside
        assert verbs.search(["gamma"], jurisdiction="uk")["result"]["not_searched"] == gap
        for narrowed in ({"source": "uk"}, {"layer": "legislation"}, {"jurisdiction": "eu"}):
            r = verbs.search(["gamma"], **narrowed)
            assert (r["result"] or {}).get("not_searched", []) == [], (narrowed, r["status"], r["error"])
        assert verbs.search(["gamma"], source="fca")["result"]["skipped"] == []  # not_searched is not skipped
    finally:
        os.environ.pop("LEX_INDEX", None)


@pytest.mark.parametrize("indexed", [True, False])
def test_a_repeated_id_is_placed_by_its_first_unit_even_when_only_a_later_one_has_a_title(corpus, indexed):
    """Both paths answer a repeated id from its first unit: here unplaced, so heading None, though the second sits under a title."""
    doc = _uk_doc()
    first = {"paragraphs": [_node("regulation-9", "regulation 9", "Dup first.")]}
    second = {"title": "Late title", "paragraphs": [_node("regulation-9", "regulation 9", "Dup second.")]}
    doc["articles"] = [first, second]
    _write(corpus / "uk", "uksi-2099-1.json", doc)
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        found = {h["text"]: (h["heading"], h["within"]) for h in verbs.search(["Dup"], document="uksi/2099/1")["provisions"]}
        assert found == {"Dup first.": (None, [])}
    finally:
        os.environ.pop("LEX_INDEX", None)


def _ie_section(divisions):
    from gateway.adapters import ie as ie_adapter
    return ie_adapter._divisions({"structure": divisions})


def test_ie_divisions_end_on_a_parent_loop_and_survive_a_malformed_node():
    part = {"type": "part", "id": "PART4", "number": "4", "parent": "", "sections": ["S1"]}
    assert _ie_section([{**part, "parent": "PART4"}]) == {"S1": ["Part 4"]}  # its own parent
    loop = [{**part, "parent": "C"}, {"type": "chapter", "id": "C", "number": "1", "parent": "PART4", "sections": ["S2"]}]
    assert _ie_section(loop) == {"S1": ["Chapter 1", "Part 4"], "S2": ["Part 4", "Chapter 1"]}  # a two-node cycle: each once
    assert _ie_section([{"id": "X", "sections": ["S3"]}, {"parent": "X", "sections": ["S4"]}]) == {"S3": [""], "S4": ["", ""]}


# ---------------------------------------------------------------- mode "auto" (#78 part 4)

def _auto(indexed, queries, **where):
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        return verbs.search(queries, mode="auto", **where)
    finally:
        os.environ.pop("LEX_INDEX", None)


def _legs(answer):
    """The first four legs (the exact ones); `test_auto_forgives_*` reads the looser ones."""
    return [(leg["name"], leg["ran"], leg["matched"]) for leg in answer["result"]["legs"]][:4]


@pytest.mark.parametrize("indexed", [True, False])
def test_auto_is_answered_by_the_first_leg_that_holds_something(corpus, indexed):
    """citation, else phrase, else every word, else prefix: each answers alone, and says so (facets are the leg's own)."""
    _placed_corpus(corpus)
    # a citation: the article and what sits beneath it, in document order, whatever else the words would match
    cited = _auto(indexed, ["Wft artikel 1:21"], limit=100)
    assert cited["result"]["answered_by"] == "citation"
    assert [h["id"] for h in cited["provisions"]] == [
        "artikel-1:21/p1", "artikel-1:21/p1/a", "artikel-1:21/p1/a/1°", "artikel-1:21/p1/a/2°", "artikel-1:21/p1/a/3°", "artikel-1:21/p1/b"]
    assert {h["match_kind"] for h in cited["provisions"]} == {"citation"}
    assert _legs(cited) == [("citation", True, 6), ("phrase", False, 0), ("all_words", False, 0), ("prefix", False, 0)]
    assert cited["result"]["total"] == 6 and cited["result"]["facets"]["documents"] == [
        {"source": "nl", "document_id": "BWBR0020368", "count": 6}]
    assert cited["result"]["facets"]["layer"] == {"legislation": 6}
    assert all("heading" in h and "within" in h and h["layer"] == "legislation" for h in cited["provisions"])
    assert _auto(indexed, ["Wft artikel 1:21"], limit=2)["result"]["total"] == 6  # the limit cuts the page, never the count
    # a Handbook citation carries its type, as a search hit does
    assert _auto(indexed, ["COBS 4.1.1"])["provisions"][0]["provision_type"] == "Rules"
    # outside the filters it is not a citation: the leg matches nothing and the words are searched instead
    for outside in ({"layer": "rules"}, {"jurisdiction": "uk"}, {"source": "uk"}, {"document": "uksi/2099/1"}):
        r = _auto(indexed, ["Wft artikel 1:21"], **outside)
        assert r["result"]["answered_by"] is None and _legs(r)[0] == ("citation", True, 0), outside
    assert _auto(indexed, ["Wft artikel 1:21"], jurisdiction="nl", layer="legislation")["result"]["answered_by"] == "citation"
    # a phrase that is present
    phrase = _auto(indexed, ["client money"], document="uksi/2099/1")
    assert phrase["result"]["answered_by"] == "phrase" and phrase["result"]["total"] == 1
    assert _legs(phrase) == [("citation", True, 0), ("phrase", True, 1), ("all_words", False, 0), ("prefix", False, 0)]
    assert phrase["provisions"][0]["match_kind"] == "phrase"
    # a phrase absent, its words all present in one provision, in another order
    words = _auto(indexed, ["money client"], limit=100)
    expected = {(u["document_id"], u["id"]) for d in ("uksi-2099-1", "uksi-2099-2") for u in uk.provisions(d.replace("uksi-2099-", "uksi/2099/"))
                if {"money", "client"} <= set(u["text"].lower().replace(".", "").split())}
    assert words["result"]["answered_by"] == "all_words" and expected
    assert {(h["document_id"], h["id"]) for h in words["provisions"]} == expected
    assert words["result"]["total"] == len(expected) and {h["match_kind"] for h in words["provisions"]} == {"all_words"}
    assert _legs(words)[:3] == [("citation", True, 0), ("phrase", True, 0), ("all_words", True, len(expected))]
    # nothing anywhere: every leg that can run has, and none answered
    nothing = _auto(indexed, ["zzzz qqqq"])
    assert nothing["status"] == "not_found" and nothing["provisions"] == [] and nothing["result"]["answered_by"] is None
    assert _legs(nothing) == [("citation", True, 0), ("phrase", True, 0), ("all_words", True, 0), ("prefix", True, 0)]
    # a prefix of a Dutch word: only after the phrase and the words found nothing, and only where a source has it
    prefix = _auto(indexed, ["aanbie"])
    assert prefix["result"]["answered_by"] == "prefix" and {h["match_kind"] for h in prefix["provisions"]} == {"prefix"}
    assert _legs(prefix) == [("citation", True, 0), ("phrase", True, 0), ("all_words", False, 0), ("prefix", True, prefix["result"]["total"])]
    assert _auto(indexed, ["aanbie"], source="uk")["result"]["answered_by"] is None  # a source without prefix search: no leg 4
    assert _legs(_auto(indexed, ["aanbie"], source="uk"))[3] == ("prefix", False, 0)


@pytest.mark.parametrize("indexed", [True, False])
def test_auto_forgives_a_misspelling_and_a_question_and_says_why_when_it_finds_nothing(corpus, indexed):
    """A typo is read as the held word, a question with no all-words match is ranked on its rarer words, and a search
    that finds nothing carries a reason code and a hint: the same on the index and on the JSON path (#93)."""
    _placed_corpus(corpus)
    typo = _auto(indexed, ["cliant money"], document="uksi/2099/1")  # 'cliant' is held nowhere
    assert typo["result"]["answered_by"] == "corrected" and typo["result"]["corrections"] == [{"from": "cliant", "to": "client"}]
    assert typo["provisions"] and {h["match_kind"] for h in typo["provisions"]} == {"corrected"} and "read" in typo["hint"]
    swapped = _auto(indexed, ["clinet money"], document="uksi/2099/1")  # two neighbouring letters swapped is one edit
    assert swapped["result"]["corrections"] == [{"from": "clinet", "to": "client"}]
    # no provision holds all of these words, two of the rarer ones are in one: ranked, labelled looser
    loose = _auto(indexed, ["what must a client keep about gamma beta"], limit=100)
    assert loose["result"]["answered_by"] == "any_words" and loose["result"]["matched_on"]
    assert {h["match_kind"] for h in loose["provisions"]} == {"any_words"} and "ranked" in loose["hint"]
    # a citation inside a question is read as the citation
    embedded = _auto(indexed, ["is Wft artikel 1:21 in force and what does it say"])
    assert embedded["result"]["answered_by"] == "embedded" and embedded["result"]["cited_within"][0]["read_as"] == "Wft artikel 1:21"
    # nothing: a code to count and a hint to act on
    nothing = _auto(indexed, ["zzzzqqqq"])
    assert (nothing["status"], nothing["result"]["reason"]) == ("not_found", "no_token_match")
    assert nothing["result"]["unmatched_terms"] == ["zzzzqqqq"] and "zzzzqqqq" in nothing["hint"]
    # a filter that excluded matches that exist
    excluded = _auto(indexed, ["gamma"], jurisdiction="nl")
    assert excluded["result"]["reason"] == "filtered_out" and excluded["result"]["unfiltered"]["total"] and "jurisdiction" in excluded["hint"]
    # a provision of an act that is not named
    unnamed = _auto(indexed, ["Article 5"])
    assert unnamed["result"]["reason"] == "no_act_named" and "MiCA" in unnamed["hint"]
    assert _auto(indexed, ["the"])["result"]["reason"] == "only_common_words"
    assert [leg["name"] for leg in nothing["result"]["legs"]] == [
        "citation", "phrase", "all_words", "prefix", "embedded", "corrected", "any_words"]


@pytest.mark.parametrize("indexed", [True, False])
def test_the_default_mode_is_untouched_by_auto(corpus, indexed):
    _placed_corpus(corpus)
    os.environ["LEX_INDEX"] = "" if indexed else "off"
    try:
        plain = verbs.search(["client money"])
        assert verbs.search(["client money"], mode="default") == plain == verbs.search(["client money"], mode="plain")
        assert "answered_by" not in plain["result"] and "legs" not in plain["result"]
        assert all("match_kind" not in h for h in plain["provisions"])
        bad = verbs.search(["client money"], mode="fuzzy")
        assert bad["status"] == "error" and "known: default, plain, auto" in bad["error"]
    finally:
        os.environ.pop("LEX_INDEX", None)


@pytest.mark.parametrize("indexed", [True, False])
def test_auto_reads_an_act_and_a_provision_named_side_by_side_as_a_citation(corpus, indexed):
    """"uksi/2099/1 reg 1" and "reg 1 uksi/2099/1": the act resolves, the provision is spelled as get spells it (#71)."""
    ids = lambda r: [h["id"] for h in r["provisions"]]
    for query in ("uksi/2099/1 reg 1", "reg 1 uksi/2099/1", "uksi/2099/1, regulation 1", "uksi/2099/1 regulation-1-a"):
        r = _auto(indexed, [query], limit=10)
        assert r["result"]["answered_by"] == "citation", query
        assert ids(r)[0].startswith("regulation-1") and {h["document_id"] for h in r["provisions"]} == {"uksi/2099/1"}
    assert ids(_auto(indexed, ["uksi/2099/1 reg 1"], limit=10)) == ["regulation-1", "regulation-1-a", "regulation-1-b"]
    # never a different act, a provision the act lacks, a document alone, a provision alone, or outside the filters
    for query in ("uksi/2099/9 reg 1", "uksi/2099/1 reg 77", "uksi/2099/1", "reg 1", "uksi/2099/1 client 1 money apart"):
        assert _auto(indexed, [query])["result"]["answered_by"] != "citation", query
    assert _auto(indexed, ["uksi/2099/1 reg 1"], jurisdiction="nl")["result"]["answered_by"] is None
    # a list mixing a citation with words is not answered as citations
    assert _auto(indexed, ["uksi/2099/1 reg 1", "client money"])["result"]["answered_by"] != "citation"
    # limit=0: an empty page, and still the leg that matched and its count
    empty = _auto(indexed, ["uksi/2099/1 reg 1"], limit=0)
    assert empty["provisions"] == [] and empty["result"]["answered_by"] == "citation" and empty["result"]["total"] == 3
