"""scripts/ingest_guidance.py: one command, a checked output and a one-page report.

Real PDFs (each publisher's committed fixture), the real checks, a real poppler. What is asserted: PASS on registered
documents with an output byte-identical to a plain ingest; a broken declaration FAILS with the item named and leaves no
output; a document the sections check cannot prove is reported NOT PROVED, never PASS.
"""

from common.licensed_fixtures import require
import dataclasses
from pathlib import Path

import pytest

from scripts.ingest_guidance import main, run
from sources.eba import documents as eba_documents
from sources.eba import ingest as eba_ingest
from sources.esma import documents as esma_documents
from sources.esma import ingest as esma_ingest
from sources.fca_guidance import documents as fca_documents
from sources.fca_guidance import ingest as fca_ingest

ROOT = Path(__file__).resolve().parent.parent / "sources"
CASES = {
    # reference: (pdf, ingest module, registry)
    "EBA/GL/2022/15": (ROOT / "eba/tests/fixtures/EBA-GL-2022-15.pdf", eba_ingest, eba_documents),
    "ESMA35-24871704-2922": (ROOT / "esma/tests/fixtures/ESMA35-24871704-2922.pdf", esma_ingest, esma_documents),
    "FG24/6": (ROOT / "fca_guidance/tests/fixtures/FG24-6.pdf", fca_ingest, fca_documents),
    # the one-command ingest used to refuse these two while their own tests passed: the table blocks poppler reads column by
    # column (declared on the document, `poppler_table_blocks`) and a contents entry the PDF words differently
    # (`sources/esma/section_variants.py`) were declared in the tests only
    "ESMA65-294529287-4737": (ROOT / "esma/tests/fixtures/ESMA65-294529287-4737.pdf", esma_ingest, esma_documents),
    "ESMA75-453128700-1263": (ROOT / "esma/tests/fixtures/ESMA75-453128700-1263.pdf", esma_ingest, esma_documents),
    "EBA/GL/2024/11": (ROOT / "eba/tests/fixtures/EBA-GL-2024-11.pdf", eba_ingest, eba_documents),
    "EBA/GL/2024/01": (ROOT / "eba/tests/fixtures/EBA-GL-2024-01.pdf", eba_ingest, eba_documents),
}


# Every guidance ingest runs the poppler check, and CI does not install poppler, so these run in the document tier.
@pytest.mark.documents
@pytest.mark.parametrize("ref", [pytest.param(r, marks=() if r in ("EBA/GL/2022/15", "FG24/6")
                                              else pytest.mark.documents) for r in CASES])
def test_a_registered_document_passes_and_its_output_is_byte_identical_to_a_plain_ingest(ref, tmp_path):
    pdf, ingest, registry = CASES[ref]
    require(pdf)
    result = run(ref, pdf=pdf, out_dir=tmp_path / "one", report=tmp_path / "report.md")
    assert result.ok, result.report
    assert result.report.startswith(f"# Guidance ingest report: ")
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == result.report
    for name in ("gate", "poppler", "sections", "metadata"):
        check = next(c for c in result.checks if c.name == name)
        assert check.blocking and check.status in ("PASS", "NOT PROVED"), (name, check)
    assert next(c for c in result.checks if c.name == "landing").blocking is False
    doc = registry.resolve(ref)
    plain = ingest.write_output(doc, pdf, tmp_path / "plain")
    assert plain["status"] == "ok"
    assert Path(result.output).read_bytes() == Path(plain["path"]).read_bytes()


def test_a_broken_declaration_fails_names_the_item_and_keeps_the_served_file(tmp_path, monkeypatch):
    pdf, _, registry = CASES["EBA/GL/2022/15"]
    doc = registry.resolve("EBA/GL/2022/15")
    monkeypatch.setitem(registry.DOCUMENTS, doc.slug, dataclasses.replace(doc, numbered_paragraphs=doc.numbered_paragraphs + 1))
    out = tmp_path / "out"
    out.mkdir()
    stale = out / f"{doc.slug}.json"
    stale.write_text("{}")  # a previously served file is left alone by a failed run
    result = run("EBA/GL/2022/15", pdf=pdf, out_dir=out, report=tmp_path / "report.md")
    assert not result.ok
    gate = next(c for c in result.checks if c.name == "gate")
    assert gate.status == "FAIL" and any("numbered" in d.lower() or "paragraph" in d.lower() for d in gate.detail), gate
    assert "**Result: FAIL**" in result.report and "no output written" in result.report
    assert gate.detail[0][:40] in result.report  # the item is named in the report
    assert stale.read_text() == "{}"


@pytest.mark.documents
def test_a_document_with_nothing_to_compare_sections_against_is_not_proved_not_passed(tmp_path):
    pdf = ROOT / "esma/tests/fixtures/ESMA75-113276571-1742.pdf"
    result = run("ESMA75-113276571-1742", pdf=pdf, out_dir=tmp_path, report=tmp_path / "r.md")
    assert result.ok
    sections = next(c for c in result.checks if c.name == "sections")
    assert sections.status == "NOT PROVED"
    assert "**Result: PASS (sections NOT PROVED)**" in result.report


def test_an_unknown_reference_fails_cleanly(tmp_path):
    result = run("XYZ/1/2", out_dir=tmp_path, report=tmp_path / "r.md")
    assert not result.ok and "no publisher registers" in result.report


def test_the_command_exits_nonzero_on_failure(tmp_path, capsys):
    assert main(["XYZ/1/2", "--report", str(tmp_path / "r.md")]) == 1
    assert "FAIL" in capsys.readouterr().out


@pytest.mark.documents
def test_an_esma_run_does_not_change_how_the_next_ebas_poppler_reading_is_made(tmp_path):
    """poppler's mode is module state: the layout reading ESMA needs must not leak into a plain-reading EBA run in the same process."""
    for ref in ("ESMA35-24871704-2922", "EBA/GL/2021/05"):
        pdf = {"ESMA35-24871704-2922": CASES["ESMA35-24871704-2922"][0],
               "EBA/GL/2021/05": ROOT / "eba/tests/fixtures/EBA-GL-2021-05.pdf"}[ref]
        result = run(ref, pdf=pdf, out_dir=tmp_path / ref.replace("/", "_"))
        assert next(c for c in result.checks if c.name == "poppler").status == "PASS", (ref, result.report)
