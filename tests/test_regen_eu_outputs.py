"""regen_eu_outputs --only ondemand/<celex>: the celex-to-source map must not depend on earlier documents in the run."""

import json

from scripts import regen_eu_outputs as regen
from sources.eu import export


def test_ondemand_only_finds_its_source_without_regenerating_others(tmp_path, monkeypatch):
    src_dir, out_dir = tmp_path / "src", tmp_path / "out"
    (src_dir / "secondary").mkdir(parents=True)
    (out_dir / "ondemand").mkdir(parents=True)
    (src_dir / "psd2.html").write_text("<x/>")
    (out_dir / "ondemand" / "32015L2366.json").write_text("{}")
    monkeypatch.setattr(regen, "SOURCE_DIR", src_dir)
    monkeypatch.setattr(regen, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(regen, "load", lambda path: path)
    monkeypatch.setattr(regen, "act_celex", lambda path: "32015L2366" if path.stem == "psd2" else None)
    monkeypatch.setattr("sources.eu.ingest.to_json", lambda path: {"from": path.name})
    monkeypatch.setattr("sources.eu.ingest.eu_source_check", lambda text, data: ([], {}))
    monkeypatch.setattr("scripts._runner.refresh_index", lambda: (True, "ok"))
    assert regen.main(["--only", "ondemand/32015L2366"]) == 0
    assert json.loads((out_dir / "ondemand" / "32015L2366.json").read_text()) == {"from": "psd2.html", "source_check": {}}
