"""Tests for the configured FCA Handbook mirror sync driver."""

import pytest

import sources.fca.scripts.sync as sync_module
import sources.fca.crawl as crawl_module
from sources.fca.fetch import FcaAuthError
from sources.fca.scope import SCOPE


def test_default_scope_is_cobs_4_plus_all_of_cass():
    assert SCOPE == (("COBS", ("4",)), ("CASS", "all"))
    assert sync_module.expand_scope(SCOPE[:1]) == [("cobs4", "COBS 4")]


def test_dry_run_never_reads_cache_or_fetches(monkeypatch):
    def network_fetch(*args, **kwargs):
        raise AssertionError("dry-run must not make a network call")

    monkeypatch.setattr(crawl_module, "post_json", network_fetch)
    monkeypatch.setattr(sync_module, "cached_chapter", network_fetch)

    assert sync_module.sync(scope=SCOPE[:1], dry_run=True) == [
        {"status": "dry-run", "chapter_id": "cobs4", "label": "COBS 4"}
    ]


def test_all_expands_against_a_mocked_sourcebook_tree():
    tree = {
        "tree": [
            {
                "type": "sourcebook",
                "contains": "PRIN",
                "parts": [
                    {"type": "chapter", "entityId": "prin1"},
                    {"type": "chapter", "entityId": "prin2a"},
                ],
            }
        ]
    }

    assert sync_module.expand_scope((("PRIN", "all"),), tree=tree) == [
        ("prin1", "prin1"),
        ("prin2a", "prin2a"),
    ]


def test_sync_reports_cached_fetched_and_failed_chapters(monkeypatch):
    scope = (("COBS", ("4", "5", "6")),)
    monkeypatch.setattr(
        sync_module,
        "cached_chapter",
        lambda chapter_id: {"provision": []} if chapter_id == "cobs4" else None,
    )

    def fake_crawl(chapter_id):
        if chapter_id == "cobs6":
            raise FcaAuthError("token unavailable")
        return {"provision": []}

    monkeypatch.setattr(sync_module, "crawl_chapter", fake_crawl)

    assert sync_module.sync(scope) == [
        {"status": "cached", "chapter_id": "cobs4", "label": "COBS 4"},
        {"status": "fetched", "chapter_id": "cobs5", "label": "COBS 5"},
        {
            "status": "failed",
            "chapter_id": "cobs6",
            "label": "COBS 6",
            "error": "token unavailable",
        },
    ]


def test_main_prints_only_the_default_dry_run_scope(capsys, monkeypatch):
    monkeypatch.setattr(sync_module, "SCOPE", SCOPE[:1])  # CASS "all" would hit the network
    assert sync_module.main(["--dry-run"]) == 0
    assert capsys.readouterr().out == "dry-run: COBS 4 (cobs4)\n"


def test_all_expanding_to_zero_chapters_is_a_configuration_failure():
    """An "all" entry that discovers nothing must not look like success.
    Exiting 0 here would report "mirror up to date" while mirroring none of
    the sourcebook the operator actually asked for."""
    with pytest.raises(sync_module.EmptyScopeExpansion) as caught:
        sync_module.expand_scope(scope=(("NOSUCH", "all"),), tree={"children": []})
    assert "NOSUCH" in str(caught.value)


def test_dry_run_with_an_all_entry_discovers_but_fetches_no_chapter(monkeypatch):
    """Discovery is one read-only tree request and is the only way to list
    what "all" means; fetching a chapter is the thing dry-run must not do."""
    def chapter_fetch(*args, **kwargs):
        raise AssertionError("dry-run must not fetch a chapter")

    monkeypatch.setattr(crawl_module, "post_json", chapter_fetch)
    monkeypatch.setattr(sync_module, "cached_chapter", chapter_fetch)
    monkeypatch.setattr(sync_module, "crawl_chapter", chapter_fetch)
    monkeypatch.setattr(sync_module, "chapter_ids_for_sourcebook", lambda *a, **k: ["prin1", "prin2a"])

    assert sync_module.sync((("PRIN", "all"),), dry_run=True) == [
        {"status": "dry-run", "chapter_id": "prin1", "label": "prin1"},
        {"status": "dry-run", "chapter_id": "prin2a", "label": "prin2a"},
    ]


def test_an_empty_chapter_tuple_is_a_configuration_failure():
    """("COBS", ()) — a config typo — used to expand to zero chapters and
    exit 0, the exact "up to date while nothing happened" outcome
    EmptyScopeExpansion exists to refuse for the "all" case."""
    with pytest.raises(sync_module.EmptyScopeExpansion) as caught:
        sync_module.expand_scope(scope=(("COBS", ()),))
    assert "COBS" in str(caught.value)


def test_cli_reports_an_unparsable_chapter_as_a_configuration_error(monkeypatch, capsys):
    monkeypatch.setattr(sync_module, "SCOPE", (("COBS", ("not a chapter",)),))
    assert sync_module.main(["--dry-run"]) == 2
    assert "configuration error" in capsys.readouterr().err


def test_cli_exits_non_zero_when_an_all_entry_expands_to_nothing(monkeypatch, capsys):
    monkeypatch.setattr(sync_module, "SCOPE", (("NOSUCH", "all"),))
    monkeypatch.setattr(
        sync_module, "chapter_ids_for_sourcebook", lambda *a, **k: []
    )
    assert sync_module.main(["--dry-run"]) == 2
    assert "configuration error" in capsys.readouterr().err
