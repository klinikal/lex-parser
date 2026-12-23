"""Every ingest runs its gate before writing: a failing parse is kept under `_failed/` (never served) and never
replaces a file that is already served. One test shape over uk, ie, ca, nl, se and au, each on its smallest fixture
with the gate stubbed."""

import json

import pytest

from common.paths import OUTPUT_DIR  # noqa: F401  (the real output folder must stay untouched: every case redirects)

DOC_SE = "2017:630"


def _uk(tmp_path, monkeypatch, gate):
    import sources.uk.ingest as m
    from gateway.adapters import uk as adapter
    from sources.uk.tests.conftest import UK_FIXTURES_DIR

    monkeypatch.setattr(m, "UK_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(adapter, "UK_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m, "fetch", lambda *a, **k: UK_FIXTURES_DIR / "invariants-e2e.xml")
    monkeypatch.setattr(m, "check_uk_document", lambda *a: gate())
    return adapter, lambda: m.ingest("ukpga/2000/1", force=True)


def _ie(tmp_path, monkeypatch, gate):
    import sources.ie.ingest as m
    from gateway.adapters import ie as adapter
    from sources.ie.tests.conftest import ACT_ENACTED

    monkeypatch.setattr(m, "IE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(adapter, "IE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m, "fetch", lambda ref, force=False: ACT_ENACTED)
    monkeypatch.setattr(m, "check_ie_document", lambda *a, **k: gate())
    return adapter, lambda: m.ingest("act/2021/3@enacted", force=True)


def _ca(tmp_path, monkeypatch, gate):
    import sources.ca.ingest as m
    from gateway.adapters import ca as adapter
    from sources.ca.tests.test_ca import FIXTURE

    monkeypatch.setattr(m, "CA_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(adapter, "CA_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m, "fetch", lambda ref, force=False: FIXTURE)
    monkeypatch.setattr(m, "check_ca_document", lambda *a: gate())
    return adapter, lambda: m.ingest("SOR/2002-184", force=True)


def _nl(tmp_path, monkeypatch, gate):
    import sources.nl.ingest as m
    from gateway.adapters import nl as adapter
    from sources.nl.tests.conftest import FIXTURE

    monkeypatch.setattr(m, "NL_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(adapter, "NL_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m.fetch, "fetch", lambda *a, **k: FIXTURE)
    monkeypatch.setattr(m, "verify", lambda xml, data: gate())
    return adapter, lambda: m.ingest("BWBR0020368", date="2026-10-01", force=True)


def _se(tmp_path, monkeypatch, gate):
    import sources.se.ingest as m
    from gateway.adapters import se as adapter

    data = {"document": {"source_url": "https://lagen.nu/2017:630"}, "articles": [], "annexes": [], "graphics_omitted": 0}
    monkeypatch.setattr(m, "SE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(adapter, "SE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m, "find_in_mirror", lambda document_id, uri: {"uri": uri})
    monkeypatch.setattr(m, "to_json", lambda artifact, document_id: dict(data))
    monkeypatch.setattr(m, "check_se_document", lambda artifact, provisions: gate())
    return adapter, lambda: m.ingest(DOC_SE, force=True)


def _au(tmp_path, monkeypatch, gate):
    import sources.au.ingest as m
    from gateway.adapters import au as adapter

    monkeypatch.setattr(m, "AU_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m, "FAILED_DIR", tmp_path / "_failed")
    monkeypatch.setattr(adapter, "AU_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(m.au_volumes, "load", lambda paths: ("doc", "vols", None))
    monkeypatch.setattr(m, "to_json", lambda paths, meta, loaded: {"v": 1})
    monkeypatch.setattr(m, "check_au_document", lambda doc, data, vols: gate())
    return adapter, lambda: m.ingest_files("C2004A00818", ["x.docx"], {})


CASES = {"uk": _uk, "ie": _ie, "ca": _ca, "nl": _nl, "se": _se, "au": _au}


@pytest.fixture(params=sorted(CASES))
def case(request, tmp_path, monkeypatch):
    problems = []  # the gate's verdict, changed by the test between runs
    adapter, run = CASES[request.param](tmp_path, monkeypatch, lambda: list(problems))
    return adapter, run, problems, tmp_path


def _served(directory):
    return sorted(p.name for p in directory.glob("*.json"))


def test_a_failing_gate_never_replaces_a_served_file(case):
    adapter, run, problems, out = case
    assert run()["status"] == "ok"
    (name,) = _served(out)
    before = (out / name).read_bytes()

    problems.append("a unit was dropped")
    result = run()

    assert result["status"] == "gate_failed" and "dropped" in result["error"]
    assert result["kept_existing"] is True and result["kept_existing_modified"]
    assert result["path"] == str(out / "_failed" / name)
    assert (out / name).read_bytes() == before  # still served, byte for byte
    assert _served(out) == [name]  # the gateway lists this folder with *.json only
    assert json.loads((out / "_failed" / name).read_text(encoding="utf-8"))
    assert len(adapter.documents()) == (0 if "@" in name else 1)  # dated versions are not listed as current


def test_a_first_ingest_that_fails_serves_nothing_and_a_later_pass_clears_it(case):
    adapter, run, problems, out = case
    problems.append("bad")
    result = run()
    assert result["status"] == "gate_failed" and result["kept_existing"] is False
    assert _served(out) == [] and adapter.documents() == []
    (failed,) = (out / "_failed").glob("*.json")

    problems.clear()
    assert run()["status"] == "ok"
    assert len(_served(out)) == 1 and not failed.exists()
