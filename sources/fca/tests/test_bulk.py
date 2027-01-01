"""Bulk loader on a four-provision, seven-term snapshot built from real Handbook text."""

import json
import shutil
from pathlib import Path

import pytest

from sources.fca import bulk, glossary
from sources.fca.units import structure

SNAPSHOT = Path(__file__).parent / "fixtures" / "snapshot"


@pytest.fixture
def snap(tmp_path):
    """A writable copy of the fixture snapshot, outside the repo (a snapshot may not live in it)."""
    target = tmp_path / "snapshot"
    shutil.copytree(SNAPSHOT, target)
    return target


def _chapter(out, chapter_id):
    return json.loads(next(out.glob(f"*/{chapter_id}.json")).read_text(encoding="utf-8"))


def _provision(doc, name):
    return next(p for p in doc["provision"] if p["ProvisionName"] == name)


def test_sub_paragraphs_have_stable_ids_and_keep_citations(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    provision = _provision(_chapter(out, "cobs4"), "COBS 4.5.2")
    ids = [u["id"] for u in provision["units"]]
    assert ids[:3] == ["COBS 4.5.2(1)", "COBS 4.5.2(1A)", "COBS 4.5.2(2)"]
    assert len(set(ids)) == len(ids)
    assert provision["type_code"] == "R"
    assert "G430" in provision["glossary_term_ids"]  # "firm"
    xref = next(link for link in provision["links"] if link["kind"] == "handbook")
    assert (xref["text"], xref["target"]) == ("COBS 4.10.9AR(3)(a)", "COBS 4.10.9A")


def test_existing_cache_format_is_kept_and_untyped_provisions_are_loaded(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    doc = _chapter(out, "cobs22")
    provision = _provision(doc, "COBS 22.1")
    assert provision["ProvisionType"] == "" and provision["type_code"] is None
    raw = json.loads((snap / "chapters" / "cobs22.json").read_text())["provision"][0]
    assert all(provision[key] == value for key, value in raw.items())  # the API's record, unchanged
    assert doc["_meta"]["provision_count"] == 1


def test_count_report_explains_every_difference(snap, tmp_path):
    counts = bulk.load(snap, tmp_path / "out")["counts"]
    cobs = counts["sourcebooks"]["COBS"]
    assert (cobs["snapshot_provisions"], cobs["loaded_provisions"]) == (4, 4)
    assert cobs["untyped"] == 1
    assert cobs["chapters_without_provisions"] == ["cobssch4"]
    assert not any("UNEXPLAINED" in d for d in cobs["differences"])
    assert counts["glossary"]["snapshot_terms"] == counts["glossary"]["loaded_terms"] == 7


def test_glossary_terms_link_to_the_terms_they_use():
    raw = json.loads((SNAPSHOT / "glossary.json").read_text())["glossary"]
    entries = {e["term"]: e for e in glossary.definitions(raw)}
    uses = {u["term"] for u in entries["chief executive"]["uses"]}
    assert {"United Kingdom", "person"} <= uses
    assert entries["firm"]["term_id"] == "G430" and entries["firm"]["text"]
    unresolved = glossary.unresolved_links(list(entries.values()))
    assert all(u["term"] is None for e in entries.values() for u in e["uses"] if (e["term_id"], u["term_id"]) in unresolved)


def test_refresh_reports_a_delta_and_rewrites_only_what_changed(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    again = bulk.load(snap, out, dry_run=True)
    assert again["would_write"] == []

    path = snap / "chapters" / "cobs4.json"
    data = json.loads(path.read_text())
    changed = next(p for p in data["provision"] if p["ProvisionName"] == "COBS 4.12A.1")
    changed["Content"] = changed["Content"].replace("rules", "RULES", 1)
    removed = data["provision"].pop(0)
    added = {**data["provision"][0], "ProvisionName": "COBS 4.99.1", "ProvisionId": "p1"}
    data["provision"].append(added)
    path.write_text(json.dumps(data))
    glossary_path = snap / "glossary.json"
    terms = json.loads(glossary_path.read_text())
    terms["glossary"].pop()
    glossary_path.write_text(json.dumps(terms))

    untouched = next(out.glob("*/cobs22.json"))
    stamp = untouched.stat().st_mtime_ns
    before = {p: p.read_bytes() for p in out.glob("*/*.json")}
    dry = bulk.load(snap, out, dry_run=True)
    assert {p: p.read_bytes() for p in out.glob("*/*.json")} == before  # --dry-run writes nothing
    row = dry["delta"]["COBS"]
    assert (row["added"], row["removed"], row["changed"]) == (["COBS 4.99.1"], [removed["ProvisionName"]], ["COBS 4.12A.1"])
    assert len(dry["glossary_delta"]["removed"]) == 1

    real = bulk.load(snap, out)
    assert sorted(Path(p).name for p in real["written"]) == ["cobs4.json", "glossary.json"]
    assert untouched.stat().st_mtime_ns == stamp


def test_a_snapshot_inside_the_repo_is_refused():
    with pytest.raises(bulk.SnapshotInsideRepo):
        bulk.check_snapshot_location(Path(__file__).parent)


def test_define_answers_with_the_fca_definition(snap, tmp_path, monkeypatch):
    import gateway.adapters.fca as adapter
    import sources.fca.crawl as crawl
    from gateway import verbs

    out = tmp_path / "out"
    bulk.load(snap, out)
    for module in (adapter, crawl):
        monkeypatch.setattr(module, "FCA_CACHE_DIR", out)
    monkeypatch.setenv("LEX_INDEX", "off")
    result = verbs.define("Chief Executive", source="fca")
    assert result["status"] == "ok"
    entry = result["result"]["definitions"][0]
    assert (entry["source"], entry["document_id"], entry["term_id"]) == ("fca", "glossary", "G146")
    units = adapter.provisions("glossary")
    assert len(units) == 7 and len({u["label"] for u in units}) == 7


def test_structure_flags_deleted_and_unlabelled_items():
    html = ('<ol><li class="subpara1 deleted">(1) gone</li><li class="subpara1">no label</li>'
            '<li class="subpara1">(2) <ol><li class="subpara2">(a) deep</li></ol></li></ol>')
    units = structure({"ProvisionName": "X 1.1.1", "Content": html})["units"]
    assert [u["id"] for u in units] == ["X 1.1.1(1)", "X 1.1.1[2]", "X 1.1.1(2)", "X 1.1.1(2)(a)"]
    assert units[0]["deleted"] is True


def _fake_api(monkeypatch, behaviour):
    """Replace the HTTP client: `behaviour(chapter_id)` returns provisions or raises."""
    from sources.fca import fetch

    def post_json(path, body, retries=3):
        if path == "/get_latest_handbook_provisions":
            return {"provision": behaviour(body["chapter_id"])}
        raise AssertionError(path)  # tree and glossary are in the snapshot already

    monkeypatch.setattr(fetch, "post_json", post_json)
    monkeypatch.setattr("time.sleep", lambda s: None)


def test_pull_records_a_chapter_that_errors_and_carries_on(snap, monkeypatch):
    from sources.fca.fetch import FcaTransientError

    (snap / "progress.json").write_text(json.dumps({"done": {}, "failed": {}}))
    for stale in (snap / "chapters").glob("*.json"):
        stale.unlink()

    def behaviour(chapter_id):
        if chapter_id == "cobs4":
            raise FcaTransientError("stalled")
        return []

    _fake_api(monkeypatch, behaviour)
    result = bulk.pull(snap, ["cobs4", "cobs22"], pace=0, log=lambda *_: None)
    progress = json.loads((snap / "progress.json").read_text())
    assert list(result["errors"]) == ["cobs4"] and "cobs4" not in progress["done"]
    assert "cobs22" in progress["done"]  # the run went on past the failure
    assert "cobs4" in progress["errors"]  # and is retried next time without --retry-failed
    behaviour_ok = lambda chapter_id: []  # noqa: E731
    _fake_api(monkeypatch, behaviour_ok)
    assert bulk.pull(snap, ["cobs4", "cobs22"], pace=0, log=lambda *_: None)["errors"] == {}
    assert "cobs4" in json.loads((snap / "progress.json").read_text())["done"]


def test_bulk_script_exits_non_zero_when_a_chapter_errored(snap, monkeypatch, capsys):
    from sources.fca.scripts import bulk as script

    monkeypatch.setattr(bulk, "pull", lambda *a, **k: {"fetched": 0, "done": 1, "failed": 0, "errors": {"cobs4": "x"}, "tree": 2})
    assert script.main(["pull", "--snapshot", str(snap)]) == 1
    assert "cobs4" in capsys.readouterr().err


def test_prune_keeps_a_chapter_the_tree_lists_but_the_snapshot_lacks(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    cached = next(out.glob("*/cobs22.json"))
    # cobs22 is listed in the tree, but this snapshot has no provisions for it (a 400/404 or an error)
    (snap / "chapters" / "cobs22.json").unlink()
    progress = json.loads((snap / "progress.json").read_text())
    progress["done"].pop("cobs22")
    progress["failed"]["cobs22"] = "No provisions available"
    (snap / "progress.json").write_text(json.dumps(progress))
    result = bulk.load(snap, out, prune=True)
    assert cached.exists() and result["kept_unconfirmed"] == ["cobs22"] and result["pruned"] == []


def test_prune_removes_a_chapter_the_tree_no_longer_lists(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    cached = next(out.glob("*/cobs22.json"))
    tree = json.loads((snap / "tree.json").read_text())
    for block in bulk._walk(tree["tree"]):
        block["parts"] = [n for n in block.get("parts") or [] if n.get("entityId") != "cobs22"]
    (snap / "tree.json").write_text(json.dumps(tree))
    (snap / "chapters" / "cobs22.json").unlink()
    result = bulk.load(snap, out, prune=True)
    assert not cached.exists() and result["pruned"] == ["cobs22"]


def test_an_unchanged_chapter_is_rewritten_when_a_link_target_it_holds_changes(snap, tmp_path):
    out = tmp_path / "out"
    bulk.load(snap, out)
    path = next(out.glob("*/cobs22.json"))
    doc = json.loads(path.read_text())
    doc["provision"][0]["links"] = [{**link, "target": "STALE 1.1.1"} for link in doc["provision"][0]["links"]] or [
        {"kind": "handbook", "provision_id": "x", "target": "STALE 1.1.1"}]
    path.write_text(json.dumps(doc))
    again = bulk.load(snap, out, dry_run=True)
    assert str(path) in again["would_write"]


def test_pull_stops_after_consecutive_failures_and_resumes_with_the_rest(snap, monkeypatch):
    from sources.fca.fetch import FcaTransientError

    (snap / "progress.json").write_text(json.dumps({"done": {}, "failed": {}}))
    tree = json.loads((snap / "tree.json").read_text())
    ids = list(bulk.tree_chapters(tree))
    attempts = []

    def down(chapter_id):
        attempts.append(chapter_id)
        raise FcaTransientError("api down")

    _fake_api(monkeypatch, down)
    result = bulk.pull(snap, pace=0, max_consecutive_errors=1, log=lambda *_: None)
    assert result["aborted"] and len(attempts) == 1  # the breaker tripped, the API was not hammered
    assert result["not_attempted"] == ids[1:] and list(result["errors"]) == ids[:1]
    _fake_api(monkeypatch, lambda chapter_id: [])
    again = bulk.pull(snap, pace=0, max_consecutive_errors=1, log=lambda *_: None)
    assert not again["aborted"] and again["errors"] == {}  # the next run picks up where it stopped


def test_a_resumed_pull_dates_each_chapter_by_its_own_fetch_day(snap, monkeypatch, tmp_path):
    """A pull finished days after the tree was taken must not stamp every chapter with the tree's day:
    the stamp is what a reader sees as "held as of" (issue 193)."""
    import time as time_module

    (snap / "progress.json").write_text(json.dumps({"done": {}, "failed": {}}))
    for stale in (snap / "chapters").glob("*.json"):
        stale.unlink()
    tree = json.loads((snap / "tree.json").read_text())
    tree["generated_at"] = "2020-01-01"  # the tree was taken long before this run
    (snap / "tree.json").write_text(json.dumps(tree))
    _fake_api(monkeypatch, lambda chapter_id: [{"ProvisionName": "COBS 4.1.1", "ProvisionId": "p1", "Content": "<p>x</p>",
                                                "ProvisionType": "Rules", "SourcebookName": "COBS", "SectionName": "S"}])
    monkeypatch.setattr(bulk.time, "strftime", lambda fmt: "2026-12-31")
    bulk.pull(snap, ["cobs4"], pace=0, log=lambda *_: None)
    out = tmp_path / "out"
    bulk.load(snap, out)
    meta = _chapter(out, "cobs4")["_meta"]
    assert meta["fetched_at"] == "2026-12-31" and meta["timeline_date"] == "2020-01-01"
    # the same text fetched on a later day is a rewrite: the held date moves although no provision changed
    raw = json.loads((snap / "chapters" / "cobs4.json").read_text())
    raw["fetched_on"] = "2027-01-05"
    (snap / "chapters" / "cobs4.json").write_text(json.dumps(raw))
    assert bulk.load(snap, out, dry_run=True)["would_write"]


def _repeat_first(snap, **changes):
    """Add an older copy of cobs4's first provision ahead of it; `changes` alter that copy."""
    path = snap / "chapters" / "cobs4.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    current = data["provision"][0]
    data["provision"].insert(0, {**current, "ProvisionDate": "2001-01-01", "Content": "<p>superseded</p>", **changes})
    path.write_text(json.dumps(data), encoding="utf-8")
    return current


@pytest.mark.parametrize("older_first", [True, False])
def test_the_later_of_two_versions_is_loaded_and_the_other_is_reported(snap, tmp_path, older_first):
    # an old wording held as current law would be quoted as the rule, whichever order the API sends them in
    current = _repeat_first(snap)
    if not older_first:
        path = snap / "chapters" / "cobs4.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["provision"].reverse()
        path.write_text(json.dumps(data), encoding="utf-8")
    result = bulk.load(snap, tmp_path / "out")
    doc = _chapter(tmp_path / "out", "cobs4")
    name = current["ProvisionName"]
    assert [p["Content"] for p in doc["provision"] if p["ProvisionName"] == name] == [current["Content"]]
    expected = {"name": name, "kept": current["ProvisionDate"], "dropped": ["2001-01-01"]}
    assert doc["_meta"]["superseded_versions"] == [expected]
    differences = result["counts"]["sourcebooks"]["COBS"]["differences"]
    assert any(name in d and "2001-01-01" in d for d in differences)
    assert not any("UNEXPLAINED" in d for d in differences)


@pytest.mark.parametrize("changes", [
    {"ProvisionId": "another"},      # two different provisions under one name
    {"ProvisionDate": None},         # no date to choose by
    {"ProvisionDate": "9999-01-01"},  # a version not yet in force
])
def test_any_other_repeated_name_stops_the_load(snap, tmp_path, changes):
    _repeat_first(snap, **changes)
    with pytest.raises(ValueError, match="repeats within the chapter"):
        bulk.load(snap, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_two_copies_with_the_same_date_stop_the_load(snap, tmp_path):
    current = json.loads((snap / "chapters" / "cobs4.json").read_text(encoding="utf-8"))["provision"][0]
    _repeat_first(snap, ProvisionDate=current["ProvisionDate"])
    with pytest.raises(ValueError, match="repeats within the chapter"):
        bulk.load(snap, tmp_path / "out")
