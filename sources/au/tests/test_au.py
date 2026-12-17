"""Per-change tests for sources/au: one tiny synthetic .docx, the mutation nets, the pure resolver.

Whole-document checks over the real Register documents are in the `documents` tier
(test_documents.py); nothing here touches the network.
"""

import copy
import json
import zipfile
from xml.sax.saxutils import escape

import pytest

from sources.au import docx as au_docx
from sources.au.export import to_json
from sources.au.invariants import check_au_document
from sources.au.resolve import UnresolvableReference, group_versions, parse_reference, select_version

_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_BODY = [
    ("ShortT", "Test Act 2001"),
    (None, "Contents"),
    ("TOC5", "1\tShort title\t1"),
    ("TOC5", "2\tDefinitions\t1"),
    ("ActHead2", "Part\u00a01\u2014Preliminary"),
    ("ActHead5", "1  Short title"),
    ("subsection", "\t\tThis Act is the Test Act 2001."),
    ("ActHead5", "2  Definitions"),
    ("subsection", "\t(1)\tIn this Act:"),
    ("Definition", "**widget** means a small thing:"),
    ("paragraph", "\t(a)\tmade of tin; or"),
    ("paragraph", "\t(b)\tmade of wood."),
    ("notetext", "Note:\tSee also section\u00a01."),
    ("subsection", "\t(2)\tA widget must be registered."),
    ("ENotesHeading1", "Endnotes"),
]


def _para(style, text):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    runs = ""
    if text.startswith("**"):
        term, _, rest = text[2:].partition("**")
        runs = f"<w:r><w:rPr><w:b/><w:i/></w:rPr><w:t>{escape(term)}</w:t></w:r>"
        text = rest
    runs += f'<w:r><w:t xml:space="preserve">{escape(text).replace(chr(9), "</w:t><w:tab/><w:t xml:space=" + chr(34) + "preserve" + chr(34) + ">")}</w:t></w:r>'
    return f"<w:p>{ppr}{runs}</w:p>"


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory):
    path = tmp_path_factory.mktemp("au") / "t.docx"
    xml = f'<w:document {_NS}><w:body>' + "".join(_para(s, t) for s, t in _BODY) + "</w:body></w:document>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
    meta = {
        "title": {"id": "C0000A00000", "name": "Test Act 2001", "collection": "Act", "status": "InForce"},
        "version": {"register_id": "C0000C00000", "compilation_number": "1", "start": "2026-01-01",
                    "rectification": 0, "volumes": 1, "is_authorised": False, "pdf_is_authorised": True},
    }
    return path, meta, to_json(path, meta)


def test_synthetic_document_parses_and_passes_the_gate(synthetic):
    path, _meta, data = synthetic
    assert check_au_document(au_docx.read(path), data) == []
    assert [a["label"] for a in data["articles"]] == ["section 1", "section 2"]
    s2 = data["articles"][1]["paragraphs"][0]
    assert s2["points"][0]["term"] == "widget" and len(s2["points"][0]["sub_points"]) == 2
    assert s2["points"][0]["notes"][0]["type"] == "note"  # typed content on its definition, not glued onto the text
    assert data["definitions"][0]["term"] == "widget"


def test_dropping_a_subsection_fails_the_gate(synthetic):
    path, _meta, data = synthetic
    bad = copy.deepcopy(data)
    del bad["articles"][1]["paragraphs"][1]
    assert any("text:" in p for p in check_au_document(au_docx.read(path), bad))


def test_moving_a_paragraph_across_sections_fails_the_gate(synthetic):
    path, _meta, data = synthetic
    bad = copy.deepcopy(data)
    moved = bad["articles"][1]["paragraphs"].pop(1)
    bad["articles"][0]["paragraphs"].append(moved)
    assert len([p for p in check_au_document(au_docx.read(path), bad) if p.startswith("text:")]) == 2


def test_dropping_a_note_fails_the_gate(synthetic):
    path, _meta, data = synthetic
    bad = copy.deepcopy(data)
    bad["articles"][1]["paragraphs"][0]["points"][0]["notes"] = []
    assert any(p.startswith("notes:") for p in check_au_document(au_docx.read(path), bad))


def test_reference_parsing_and_version_selection():
    assert parse_reference("C2006A00169").kind == "title_id"
    assert parse_reference("C2026C00520").kind == "register_id"
    assert parse_reference("https://www.legislation.gov.au/C2006A00169/2024-06-01/text").date == "2024-06-01"
    for bad in ("uksi/2017/752", "https://www.legislation.gov.uk/ukpga/2000/8", "C2006A00169/asmade", ""):
        with pytest.raises(UnresolvableReference):
            parse_reference(bad)
    row = lambda rid, start, fmt, auth, rect=0, vol=0, comp="1": {  # noqa: E731
        "registerId": rid, "start": start + "T00:00:00", "format": fmt, "isAuthorised": auth, "type": "Primary",
        "rectificationVersionNumber": rect, "volumeNumber": vol, "compilationNumber": comp}
    rows = [row("C1", "2020-01-01", "Word", False, comp="1"), row("C1", "2020-01-01", "Pdf", True, comp="1"),
            row("C2", "2024-01-01", "Word", False, comp="2"), row("C2", "2024-01-01", "Pdf", True, comp="2")]
    versions = group_versions(rows)
    assert select_version(versions).register_id == "C2"
    assert select_version(versions, "2023-12-31").register_id == "C1"
    with pytest.raises(UnresolvableReference):
        select_version(versions, "2019-01-01")


def test_adapter_serves_typed_units_and_warns(synthetic, tmp_path, monkeypatch):
    from gateway.adapters import au

    monkeypatch.setattr(au, "AU_OUTPUT_DIR", tmp_path)
    (tmp_path / "C0000A00000.json").write_text(json.dumps(synthetic[2]), encoding="utf-8")
    units = au.provisions("C0000A00000")
    assert len({u["id"] for u in units}) == len(units)
    assert {u["label"] for u in units} >= {"section 2(1)", 'section 2(1), definition of "widget" (a)'}
    assert [u["kind"] for u in units if u["kind"] == "note"] == ["note"]
    assert au.warnings("C0000A00000")  # Word is not the authorised copy
    assert au.resolve("Test Act 2001") == ("C0000A00000", None)
