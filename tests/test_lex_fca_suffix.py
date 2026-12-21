"""Suffix lookup uses recorded Handbook citation/type metadata, without fetching text."""

import json
from pathlib import Path

import pytest

from gateway import index, registry, verbs
from gateway.adapters import fca


@pytest.fixture
def handbook(tmp_path, monkeypatch):
    data = json.loads((Path(__file__).parent / "fixtures/fca_citation_metadata.json").read_text())
    # Only names and types are recorded; no licensed provision text is needed.
    chapters = {}
    for item in data["provision"]:
        chapter, _ = fca.resolve(item["ProvisionName"])
        chapters.setdefault(chapter, {"provision": []})["provision"].append(item)
    paths = {}
    for chapter, content in chapters.items():
        paths[chapter] = tmp_path / f"{chapter}.json"
        paths[chapter].write_text(json.dumps(content))
    monkeypatch.setattr(fca, "documents", lambda: list(chapters))
    monkeypatch.setattr(fca, "cache_paths", lambda: paths)
    monkeypatch.setattr(fca, "cache_files", lambda: list(paths.values()))
    monkeypatch.setattr(fca, "cached_chapter", chapters.get)
    monkeypatch.setattr(registry, "ADAPTERS", {"fca": fca})
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    index._close()
    yield
    index._close()


def test_suffixes_resolve_and_mismatches_warn_in_each_verb(handbook, monkeypatch):
    ref = "COBS 4.12A.1"  # recorded type: Guidance
    for mode in ("off", ""):
        monkeypatch.setenv("LEX_INDEX", mode)
        for suffix in ("R", "G", "E", "D", "UK"):
            for call in (lambda r: verbs.get(r), lambda r: verbs.validate(r),
                         lambda r: verbs.search([r], mode="auto", source="fca")):
                plain, typed = call(ref), call(ref + suffix)
                assert typed["status"] == "ok"
                assert typed["provisions"] == plain["provisions"]
                assert bool(typed["result"].get("warnings")) == (suffix != "G")
                if suffix != "G":
                    assert any(f"requested type {suffix}" in w and "Guidance (G)" in w
                               for w in typed["result"]["warnings"])
                else:
                    assert typed == plain
        for name, suffix in (("COBS 4.1.1", "R"), ("CASS 7A.2.6C", "E")):
            for call in (verbs.get, verbs.validate, lambda r: verbs.search([r], mode="auto", source="fca")):
                assert call(name + suffix) == call(name)
        assert fca.resolve("SYSC 15A.2.5R") == fca.resolve("SYSC 15A.2.5")
        assert fca.resolve("COBS 4.12R") == ("cobs4", "COBS 4.12R")  # section letter preserved
        assert fca.resolve("CASS 7A.2.6CE") == ("cass7a", "CASS 7A.2.6C")
        assert verbs.get("cobs4.12a.1r")["result"]["warnings"]
        assert verbs.get(ref, provision=ref + "R")["result"]["warnings"]
        assert verbs.get(ref, provision="cobs4.12a.1r")["result"]["warnings"]
        assert verbs.get(ref, None, "provision", None, 0, ref + "R")["result"]["warnings"]
        assert "warnings" not in verbs.get(ref + "R", provision=ref)["result"]
        assert "warnings" not in verbs.validate(ref + "R", provision=ref + "G")["result"]
        assert verbs.get(ref + "Rubbish")["status"] == "not_found"
