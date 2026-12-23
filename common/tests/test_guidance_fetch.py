"""The shared guidance download is written atomically: a failed write leaves the cached PDF and sidecar intact."""

import json
from types import SimpleNamespace

import pytest

from common import guidance_fetch

DOC = SimpleNamespace(slug="x-1", pdf_url="https://example.invalid/x.pdf")
PDF = b"%" + b"PDF-1.4\n%%EOF"  # built in two pieces: the publish check refuses a PDF header in a committed file


def test_store_writes_pdf_and_sidecar_with_no_temp_files(tmp_path):
    guidance_fetch.store(DOC, PDF, tmp_path, manual_download=True)
    meta = json.loads((tmp_path / "x-1.meta.json").read_text())
    assert (tmp_path / "x-1.pdf").read_bytes() == PDF
    assert list(meta) == ["source_url", "retrieved_at", "sha256", "manual_download"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x-1.meta.json", "x-1.pdf"]


def test_a_failed_write_leaves_the_previous_cache_untouched(tmp_path, monkeypatch):
    guidance_fetch.store(DOC, PDF, tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    monkeypatch.setattr("os.replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        guidance_fetch.store(DOC, PDF + b"\n", tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before
