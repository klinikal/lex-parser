"""Definition filters/canonical identities and additive search status metadata (#95)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gateway import cli, index, registry, verbs
from gateway.adapters import eu
from gateway.mcp import create_server
from gateway.schema import provision
from test_lex_mcp import _payloads


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    out = tmp_path / "eu"
    (out / "ondemand").mkdir(parents=True)
    entry = {"term": "payment account", "aliases": [], "citation_id": "004.001.point_12"}
    for name in ("psd2", "32015L2366", "02015L2366-20250117"):
        path = out / "ondemand" / f"{name}.json" if name != "psd2" else out / "psd2.json"
        path.write_text(json.dumps({"celex": "32015L2366", "articles": [], "definitions": [entry]}))
    monkeypatch.setattr(eu, "OUTPUT_DIR", out)
    monkeypatch.setattr(eu, "_ONDEMAND", out / "ondemand")
    monkeypatch.setattr(eu, "CONVERSION_INDEX_PATH", tmp_path / "absent.json")
    docs = ["ukpga/2000/8", "uksi/2017/692", "broken"]
    paths = {}
    for i, name in enumerate(docs):
        paths[name] = tmp_path / f"uk-{i}.json"
        paths[name].write_text("{}")
    units = [provision("uk", "uksi/2017/692", "1", "section 1", "trust custody",
                       status="prospective", in_force_from="2099-01-01", ceases="2100-01-01"),
             provision("uk", "uksi/2017/692", "2", "section 2", "custody"),
             provision("uk", "uksi/2017/692", "2", "section 2", "more custody", status="repealed")]

    def definitions(doc):
        if doc == "broken":
            raise OSError("unreadable glossary")
        sites = ["term-relevant-person", "term-relevant-person-regulation-43"] if doc == docs[1] else ["term-relevant-person"]
        return [{"term": "relevant person", "aliases": ["person"], "citation_id": site} for site in sites]

    adapter = SimpleNamespace(NAME="uk", CAPABILITIES={"get", "search", "define", "validate"}, LAYERS=("legislation",),
                              documents=lambda: docs, cache_paths=lambda: paths, cache_files=lambda: list(paths.values()),
                              provisions=lambda d: units if d == docs[1] else [], definitions=definitions,
                              resolve=lambda r: (r, None) if r in docs else None)
    monkeypatch.setattr(registry, "ADAPTERS", {"eu": eu, "uk": adapter})
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "lex.sqlite"))
    index._close()
    yield
    index._close()


def test_define_scope_keeps_every_site_and_canonical_eu_version(corpus, monkeypatch, capsys):
    def ask(term, **kwargs):
        answers = []
        for mode in ("off", ""):
            monkeypatch.setenv("LEX_INDEX", mode)
            answers.append(verbs.define(term, **kwargs))
        assert answers[0] == answers[1]
        return answers[0]

    broad = ask("relevant person")
    assert broad["status"] == "partial" and len(broad["result"]["definitions"]) == 3
    mlr = ask("relevant person", document="uksi/2017/692")
    assert mlr["status"] == "ok" and mlr["result"]["skipped"] == []
    assert [d["citation_id"] for d in mlr["result"]["definitions"]] == [
        "term-relevant-person", "term-relevant-person-regulation-43"]
    assert ask("person", document=["uksi/2017/692"], jurisdiction=["UK"])["result"]["definitions"] == mlr["result"]["definitions"]
    assert len(ask("relevant person", document=["uksi/2017/692", "ukpga/2000/8"])["result"]["definitions"]) == 3
    assert ask("relevant person", jurisdiction="all") == broad
    assert ask("relevant person", jurisdiction="EU")["status"] == "not_found"
    assert ask("relevant person", document="uksi/2017/692", jurisdiction="eu")["status"] == "not_found"
    assert ask("relevant person", jurisdiction="unknown")["status"] == "error"
    assert ask("relevant person", document="no-such-act")["status"] == "not_found"
    assert ask("relevant person", document="32015R9999")["status"] == "not_cached"
    assert ask("relevant person", document="Directive (EU) 2015/2366 Article 10")["status"] == "error"
    assert ask("payment account", source="uk", document="psd2")["status"] == "not_found"
    payment = ask("payment account")
    assert [d["document_id"] for d in payment["result"]["definitions"]] == ["02015L2366-20250117", "32015L2366"]
    for ref in ("psd2", "PSD2", "32015L2366", "Directive (EU) 2015/2366"):
        scoped = ask("payment account", document=ref)
        assert [d["document_id"] for d in scoped["result"]["definitions"]] == ["32015L2366"]
    assert cli.main(["define", "relevant person", "--document", "uksi/2017/692", "--jurisdiction", "uk"]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["definitions"] == mlr["result"]["definitions"]
    args = {"term": "relevant person", "document": ["uksi/2017/692"], "jurisdiction": "uk"}
    expected = verbs.define(**args)
    assert _payloads(create_server(), [("define", args, expected)])[0][1] == expected


def test_search_status_is_known_only_and_last_on_every_read_path(corpus, monkeypatch):
    old_keys = ["source", "document_id", "id", "label", "url", "text", "snippet", "heading", "within", "jurisdiction", "layer"]
    for queries, mode in ((["custody"], None), (["custody"], "auto"), (["custody trust"], "auto"),
                          (["uksi/2017/692 section 1"], "auto")):
        answers = []
        for indexed in ("off", ""):
            monkeypatch.setenv("LEX_INDEX", indexed)
            answer = verbs.search(queries, source="uk", mode=mode)
            assert answer["status"] == "ok", answer
            for hit in answer["provisions"]:
                expected = old_keys + (["match_kind"] if mode else [])
                if hit["id"] == "1":
                    expected += ["status", "in_force_from", "ceases"]
                    assert hit["status"] == "prospective" and hit["in_force_from"] == "2099-01-01"
                else:
                    # Repeated IDs read metadata from the first unit, which has no status.
                    assert "status" not in hit
                assert list(hit) == expected
            answers.append(answer)
        assert answers[0] == answers[1]
