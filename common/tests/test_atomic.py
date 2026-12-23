import json
import os

import pytest

from common import atomic


def test_writes_text_bytes_and_json_leaving_no_temp(tmp_path):
    atomic.write_text_atomic(tmp_path / "sub" / "a.txt", "é")
    atomic.write_bytes_atomic(tmp_path / "b.bin", b"\x00\x01")
    atomic.write_json_atomic(tmp_path / "c.json", {"k": "é"})
    assert (tmp_path / "sub" / "a.txt").read_text(encoding="utf-8") == "é"
    assert (tmp_path / "b.bin").read_bytes() == b"\x00\x01"
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8")) == {"k": "é"}
    assert "é" in (tmp_path / "c.json").read_text(encoding="utf-8")  # ensure_ascii off
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == ["b.bin", "c.json"]


def test_json_trailing_newline_option(tmp_path):
    atomic.write_json_atomic(tmp_path / "x.json", {"a": 1}, trailing_newline=True)
    assert (tmp_path / "x.json").read_text().endswith("}\n")


def test_failure_keeps_old_file_and_removes_temp(tmp_path, monkeypatch):
    target = tmp_path / "doc.json"
    target.write_text("good")

    def boom(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic.write_text_atomic(target, "new")
    assert target.read_text() == "good"
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_unserialisable_json_never_touches_target(tmp_path):
    target = tmp_path / "doc.json"
    target.write_text("good")
    with pytest.raises(TypeError):
        atomic.write_json_atomic(target, {"bad": object()})
    assert target.read_text() == "good"
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_gated_pass_serves_and_clears_stale_failure(tmp_path):
    atomic.write_gated_json(tmp_path, "d", {"v": 1}, ["bad"])
    assert (tmp_path / "_failed" / "d.json").exists() and not (tmp_path / "d.json").exists()
    path = atomic.write_gated_json(tmp_path, "d", {"v": 2}, [])
    assert path == tmp_path / "d.json" and json.loads(path.read_text()) == {"v": 2}
    assert not (tmp_path / "_failed" / "d.json").exists()


def test_gated_failure_leaves_served_file_untouched(tmp_path):
    atomic.write_gated_json(tmp_path, "d", {"v": "good"}, [])
    path = atomic.write_gated_json(tmp_path, "d", {"v": "bad"}, ["problem"])
    assert path == tmp_path / "_failed" / "d.json"
    assert json.loads((tmp_path / "d.json").read_text()) == {"v": "good"}
    assert sorted(p.name for p in tmp_path.glob("*.json")) == ["d.json"]  # what a gateway glob sees


def test_kept_existing_and_failed_note(tmp_path):
    assert atomic.kept_existing(tmp_path, "d") == {"kept_existing": False}
    assert atomic.failed_parse_note(tmp_path / "d.json") is None
    atomic.write_gated_json(tmp_path, "d", {}, [])
    atomic.write_gated_json(tmp_path, "e", {}, ["bad"])
    assert atomic.kept_existing(tmp_path, "d")["kept_existing"] is True
    assert "failed the gate" in atomic.failed_parse_note(tmp_path / "e.json")
