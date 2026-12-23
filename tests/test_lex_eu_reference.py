"""Official EU references and stale on-demand cache regeneration (#91)."""

import json
from pathlib import Path

import pytest

from gateway import index, registry, verbs
from gateway.adapters import eu
from scripts import regen_eu_outputs as regen


@pytest.fixture
def cached_act(tmp_path, monkeypatch):
    # Reuse real, committed article text; this test exercises reference routing,
    # not the substance of PSD2. Give the fixture the issue's document identity.
    fixture = Path(__file__).parents[1] / "sources/eu/tests/fixtures/trailing_text.expected.json"
    data = json.loads(fixture.read_text())
    data["celex"] = "32015L2366"
    # Remap fixture labels to the issue's pinpoint; text and tree stay intact.
    def label_as_ten(node):
        if isinstance(node, dict):
            if node.get("label"):
                node["label"] = node["label"].replace("Article 32", "Article 10")
            for value in node.values():
                label_as_ten(value)
        elif isinstance(node, list):
            for value in node:
                label_as_ten(value)
    label_as_ten(data)
    out = tmp_path / "output"
    (out / "ondemand").mkdir(parents=True)
    (out / "ondemand/32015L2366.json").write_text(json.dumps(data))
    monkeypatch.setattr(eu, "OUTPUT_DIR", out)
    monkeypatch.setattr(eu, "_ONDEMAND", out / "ondemand")
    monkeypatch.setattr(eu, "CONVERSION_INDEX_PATH", tmp_path / "no-index.json")
    monkeypatch.setattr(registry, "ADAPTERS", {"eu": eu})
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    index._close()
    yield out, data
    index._close()


@pytest.mark.parametrize("ref", ["32015L2366 Article 10", "Directive (EU) 2015/2366 Article 10"])
def test_official_act_plus_article_matches_explicit_provision(cached_act, monkeypatch, ref):
    for mode in ("off", ""):
        monkeypatch.setenv("LEX_INDEX", mode)
        answer = verbs.get(ref)
        assert answer["status"] == "ok", answer
        assert answer == verbs.get("32015L2366", provision="Article 10")
        assert all("Article 10" in u.get("ancestor_refs", []) or u["label"] == "Article 10"
                   for u in answer["provisions"])


def test_wrong_instrument_type_suggests_cached_directive(cached_act):
    answer = verbs.get("Regulation (EU) 2015/2366 Article 10")
    assert answer["status"] == "not_cached" and answer["provisions"] == []
    assert "Directive 2015/2366 (32015L2366)" in answer["hint"]
    assert "call ingest" in answer["hint"]
    assert "different instrument type" in answer["hint"]
    # No suggestion for an unrelated number or an explicitly consolidated text.
    assert eu.uncached_hint("32015R9999") is None
    assert eu.uncached_hint("02015R2366-20240709") is None
    # A friendly file name recording the CELEX must be recognised too.
    out, _ = cached_act
    (out / "ondemand/32015L2366.json").rename(out / "psd2.json")
    assert "32015L2366" in eu.uncached_hint("32015R2366")


def test_regen_refreshes_ondemand_from_base_capture_and_refuses_missing_source(cached_act, tmp_path, monkeypatch, capsys):
    out, data = cached_act
    src = tmp_path / "sources"
    src.mkdir()
    (src / "psd2.html").write_text("cached capture")
    monkeypatch.setattr(regen, "SOURCE_DIR", src)
    monkeypatch.setattr(regen, "OUTPUT_DIR", out)
    monkeypatch.setattr(regen, "BASE", ["psd2"])
    monkeypatch.setattr("sources.eu.ingest.to_json", lambda _: data)
    monkeypatch.setattr("sources.eu.ingest.eu_source_check", lambda text, parsed: ([], {}))
    monkeypatch.setattr(regen, "load", lambda path: path)
    monkeypatch.setattr(regen, "act_celex", lambda path: "32015L2366")  # the capture's own CELEX, read up front
    # The old schema lacked the labels needed to select an article.
    (out / "ondemand/32015L2366.json").write_text('{"articles": []}')
    assert verbs.get("32015L2366 Article 10")["status"] == "not_found"
    assert regen.main([]) == 0
    assert json.loads((out / "ondemand/32015L2366.json").read_text()) == data
    assert verbs.get("32015L2366 Article 10")["status"] == "ok"
    (out / "ondemand/32015R9999.json").write_text("{}")
    # a document with no cached source fails that document, not the whole run, and is reported
    assert regen.main([]) == 1
    assert "32015R9999" in capsys.readouterr().err
