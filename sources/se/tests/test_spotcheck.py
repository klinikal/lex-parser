"""Failure paths of the PDF spot-check driver.

Every one of these used to print a line and continue, leaving the run to
report "total flagged: 0" and exit 0 having verified nothing. A verification
tool that reports success for work it never did is worse than no tool, so each
path is now a tracked failure and each has a test.
"""

import pytest

from sources.se.scripts import spotcheck as mod


@pytest.fixture
def stub(monkeypatch, tmp_path):
    """Drive the driver without the mirror or the network."""
    # main() refuses to run without the dump file (exit 2) before anything
    # stubbed below is reached; an empty stand-in keeps that guard honest on a
    # fresh clone, where no mirror exists. Passed locally only because the
    # real mirror happened to be on disk.
    dump = tmp_path / "foreskrift.ndjson.gz"
    dump.touch()
    monkeypatch.setattr(mod, "DUMP", dump)

    def configure(artifacts=None, pdf=None, error=None, findings=(), checked=10, pages=2):
        monkeypatch.setattr(mod, "load_artifacts", lambda ids: artifacts or {})

        def fake_fetch(identifier, source_url):
            if error is not None:
                raise error
            return pdf

        monkeypatch.setattr(mod, "fetch_pdf", fake_fetch)
        monkeypatch.setattr(
            mod, "check", lambda doc, path: (list(findings), {"checked": checked, "pages": pages})
        )
        monkeypatch.setattr(mod.time, "sleep", lambda _s: None)
    return configure


DOC = {"FFFS 2017:2": {"source_url": "https://www.fi.se/x", "structure": []}}


def test_missing_from_mirror_is_a_failure_not_a_pass(stub):
    stub(artifacts={})
    report = mod.spotcheck(["FFFS 2017:2"])
    assert report["checked"] == 0
    assert report["ok"] is False, "reported success having checked nothing"
    assert report["skipped"] == [("FFFS 2017:2", "not in the local mirror")]


def test_pdf_fetch_failure_is_a_failure(stub):
    stub(artifacts=DOC, error=TimeoutError("fi.se timed out"))
    report = mod.spotcheck(["FFFS 2017:2"])
    assert report["checked"] == 0
    assert report["ok"] is False
    assert "pdf fetch failed" in report["skipped"][0][1]


def test_no_base_pdf_on_the_page_is_a_failure(stub):
    stub(artifacts=DOC, pdf=None)
    report = mod.spotcheck(["FFFS 2017:2"])
    assert report["checked"] == 0
    assert report["ok"] is False
    assert "no base PDF" in report["skipped"][0][1]


def test_a_clean_check_is_a_pass(stub):
    stub(artifacts=DOC, pdf="fs1702.pdf")
    report = mod.spotcheck(["FFFS 2017:2"])
    assert (report["checked"], report["flagged"], report["skipped"]) == (1, 0, [])
    assert report["ok"] is True


def test_findings_fail_the_run(stub):
    finding = {"score": 0.5, "page": 8, "type": "stycke", "note": "missing: x", "text": "..."}
    stub(artifacts=DOC, pdf="fs1702.pdf", findings=[finding])
    report = mod.spotcheck(["FFFS 2017:2"])
    assert report["flagged"] == 1
    assert report["ok"] is False


def test_a_skip_fails_the_run_even_when_others_pass(stub):
    """The dangerous case: most regulations check out, one silently isn't
    checked at all, and the summary still reads as a pass."""
    stub(artifacts=DOC, pdf="fs1702.pdf")
    report = mod.spotcheck(["FFFS 2017:2", "FFFS 9999:1"])
    assert report["checked"] == 1
    assert report["flagged"] == 0
    assert report["ok"] is False, "one unchecked regulation must fail the run"
    assert report["attempted"] == 2


def test_main_exit_code_follows_ok(stub, capsys):
    stub(artifacts={})
    monkey_exit = mod.main(["FFFS 2017:2"])
    capsys.readouterr()
    assert monkey_exit == 1
