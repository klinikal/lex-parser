"""Each guidance publisher's registry is auto-discovered from its `documents/` package.

Pinned: the registry holds exactly the non-underscore modules (so a document cannot be
registered by hand-editing a shared line, nor silently dropped), a new module is picked up
with no other edit, and two modules claiming one slug are refused.
"""

import importlib
import pkgutil
import sys

import pytest

PUBLISHERS = ("eba", "esma", "fca_guidance", "jmlsg")


def _package(publisher):
    return importlib.import_module(f"sources.{publisher}.documents")


def _module_names(pkg):
    return {i.name for i in pkgutil.iter_modules(pkg.__path__) if not i.name.startswith("_")}


@pytest.mark.parametrize("publisher", PUBLISHERS)
def test_registry_is_exactly_the_non_underscore_modules(publisher):
    pkg = _package(publisher)
    names = _module_names(pkg)
    assert names, "a publisher with no documents would make this test vacuous"
    by_module = {
        importlib.import_module(f"{pkg.__name__}.{n}").DOCUMENT.slug for n in names
    }
    assert set(pkg.DOCUMENTS) == by_module
    assert len(pkg.DOCUMENTS) == len(names)
    assert list(pkg.DOCUMENTS) == sorted(pkg.DOCUMENTS)


def _extra_module(tmp_path, publisher, name, slug):
    """A temp module beside the real ones (via a temporary __path__ entry) that re-uses a real record."""
    pkg = _package(publisher)
    real = sorted(_module_names(pkg))[0]
    (tmp_path / f"{name}.py").write_text(
        "import dataclasses\n"
        f"from {pkg.__name__}.{real} import DOCUMENT as _D\n"
        f"DOCUMENT = dataclasses.replace(_D, slug={slug!r}) if {slug!r} else _D\n"
    )


@pytest.fixture
def extra_path(monkeypatch):
    added = []

    def add(publisher, tmp_path):
        pkg = _package(publisher)
        monkeypatch.setattr(pkg, "__path__", [*pkg.__path__, str(tmp_path)])
        added.append(pkg.__name__)

    yield add
    for name in list(sys.modules):
        if any(name.startswith(f"{p}.zz_") for p in added):
            del sys.modules[name]


@pytest.mark.parametrize("publisher", PUBLISHERS)
def test_a_new_module_is_picked_up_with_no_other_edit(publisher, tmp_path, extra_path):
    _extra_module(tmp_path, publisher, "zz_discovery_probe", "zz-discovery-probe")
    extra_path(publisher, tmp_path)
    found = _package(publisher)._discover()
    assert "zz-discovery-probe" in found
    assert list(found) == sorted(found)


@pytest.mark.parametrize("publisher", PUBLISHERS)
def test_underscore_modules_are_skipped(publisher, tmp_path, extra_path):
    (tmp_path / "_helper.py").write_text("raise RuntimeError('must not be imported')\n")
    extra_path(publisher, tmp_path)
    assert set(_package(publisher)._discover()) == set(_package(publisher).DOCUMENTS)


@pytest.mark.parametrize("publisher", PUBLISHERS)
def test_duplicate_slug_is_refused(publisher, tmp_path, extra_path):
    _extra_module(tmp_path, publisher, "zz_duplicate_probe", "")  # re-uses the real record, slug and all
    extra_path(publisher, tmp_path)
    with pytest.raises(ValueError, match="duplicate document slug"):
        _package(publisher)._discover()
