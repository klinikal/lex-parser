"""Shared test helpers."""

from pathlib import Path

import pytest

from common.paths import OUTPUT_DIR


def require_source_document(path):
    """Skip cleanly if a source document hasn't been fetched, rather than
    failing with FileNotFoundError — see README Quick start for how to fetch one.
    """
    if not Path(path).exists():
        pytest.skip(f"{path} not fetched — see README Quick start")
    return path


def require_output_json(*slugs):
    """Skip cleanly if a regulation hasn't been converted yet (fetched AND
    run through sources.eu.export) — common.query reads output/, not
    source_documents/, so a fetched-but-unconverted regulation still needs
    this separate check.
    """
    for slug in slugs:
        if not (OUTPUT_DIR / f"{slug}.json").exists():
            pytest.skip(f"{OUTPUT_DIR / f'{slug}.json'} not found — run sources.eu.export first")


def only_adapters(monkeypatch, *names):
    """Restrict the gateway to the named adapters for one test.

    A fixture that re-points one or two adapters at a temp dir still leaves
    every other adapter reading the real output/ tree, and an unresolved
    reference then walks all of it. Use this when the test is not about the
    whole corpus."""
    from gateway import registry

    monkeypatch.setattr(registry, "ADAPTERS", {n: registry.ADAPTERS[n] for n in names})


def require_documents(adapter):
    """The adapter's cached document ids, or skip: a loop over an empty cache
    passes with zero iterations and proves nothing."""
    ids = list(adapter.documents())
    if not ids:
        pytest.skip(f"no cached {getattr(adapter, 'SOURCE', 'adapter')} documents")
    return ids
