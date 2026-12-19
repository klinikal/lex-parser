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

_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"')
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
    if text.startswith("@@drawing:"):  # a drawing-only paragraph; the rest is its alt text (may be empty)
        alt = f' descr="{escape(text[10:])}"' if text[10:] else ""
        return f'<w:p>{ppr}<w:r><w:drawing><wp:inline><wp:docPr id="1" name="d"{alt}/></wp:inline></w:drawing></w:r></w:p>'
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
    from sources.au.opc import Node, _to_points
    entries = [Node(1, "", f"investment in {place} means:", term="investment",
                    children=[Node(2, "a", "an interest")]) for place in ("a company", "a scheme")]
    points = _to_points(entries, "section-9", "section 9", set())
    assert [p.label for p in points] == ['section 9, definition of "investment" in a company',
                                         'section 9, definition of "investment" in a scheme']
    assert points[0].sub_points[0].label.endswith('in a company (a)')
    repeated = _to_points([entries[0], entries[0]], "section-9", "section 9", set())
    assert repeated[0].label.endswith("(occurrence 1)")
    assert repeated[1].label.endswith("(occurrence 2)")


def test_dropping_a_subsection_fails_the_gate(synthetic):
    _gate_rejects_regulation_amendment_on_wrong_unit(synthetic)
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


def test_reference_parsing_and_version_selection(monkeypatch):
    _regulation_endnote_keys_and_attachment(monkeypatch)
    assert parse_reference("C2006A00169").kind == "title_id"
    assert parse_reference("C2026C00520").kind == "register_id"
    assert parse_reference("https://www.legislation.gov.au/C2006A00169/2024-06-01/text").date == "2024-06-01"
    dated = parse_reference("C2006A00169@2024-06-01")  # the slug a dated version is served under (#44)
    assert (dated.kind, dated.value, dated.date) == ("title_id", "C2006A00169", "2024-06-01")
    for bad_slug in ("C2006A00169@yesterday", "C2026C00520@2024-06-01"):
        with pytest.raises(UnresolvableReference):
            parse_reference(bad_slug)
    with pytest.raises(UnresolvableReference):
        parse_reference("C2006A00169@2024-06-01", date="2023-01-01")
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
    _schedule_uses_its_own_provision_noun(tmp_path)
    _schedule_table_rows_are_citable_and_gate_catches_loss(tmp_path)
    from gateway.adapters import au

    monkeypatch.setattr(au, "AU_OUTPUT_DIR", tmp_path)
    (tmp_path / "C0000A00000.json").write_text(json.dumps(synthetic[2]), encoding="utf-8")
    units = au.provisions("C0000A00000")
    assert len({u["id"] for u in units}) == len(units)
    assert {u["label"] for u in units} >= {"section 2(1)", 'section 2(1), definition of "widget" (a)'}
    assert [u["kind"] for u in units if u["kind"] == "note"] == ["note"]
    assert au.warnings("C0000A00000")  # Word is not the authorised copy
    assert au.resolve("Test Act 2001") == ("C0000A00000", None)


# ---- continuation text, schedule headings, multi-volume (all synthetic, fast) ----------------------------

def _write(path, body):
    xml = f'<w:document {_NS}><w:body>' + "".join(_para(s, t) for s, t in body) + "</w:body></w:document>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)
    return path


def _meta(volumes=1):
    return {
        "title": {"id": "C0000A00000", "name": "Test Act 2001", "collection": "Act", "status": "InForce"},
        "version": {"register_id": "C0000C00000", "compilation_number": "1", "start": "2026-01-01",
                    "rectification": 0, "volumes": volumes, "is_authorised": False, "pdf_is_authorised": True},
    }


_SCHEDULE = [
    ("ShortT", "Test Act 2001"),
    ("TOC5", "1\tEffect\t1"),
    ("ActHead2", "Part\u00a01\u2014Things"),
    ("ActHead5", "1  Effect"),
    ("subsection", "\t\tThis Act does not:"),
    ("paragraph", "\t(a)\tapply to a thing; or"),
    ("paragraph", "\t(b)\taffect a person who has:"),
    ("paragraphsub", "\t(i)\ta first thing; or"),
    ("paragraphsub", "\t(ii)\ta second thing;"),
    ("paragraph", "\t\tif:"),
    ("paragraphsub", "\t(iii)\tthe person is late; or"),
    ("paragraphsub", "\t(iv)\tthe person is early."),
    ("paragraph", "\t\tin any case."),
    ("paragraph", "\t(c) \ta third thing."),
    ("ActHead1", "Schedule\u00a01\u2014Forms"),
    ("ActHead3", "Form\u00a01\u2014Keep open notice"),
    ("FreeForm", "Name of the person"),
    ("ENotesHeading1", "Endnotes"),
]


@pytest.fixture(scope="module")
def schedule(tmp_path_factory):
    path = _write(tmp_path_factory.mktemp("au2") / "s.docx", _SCHEDULE)
    return path, to_json(path, _meta())


def _walk(points):
    for p in points:
        yield p
        yield from _walk(p.get("sub_points", []))


def test_unlabelled_continuation_text_belongs_to_the_item_that_owns_the_list(schedule):
    path, data = schedule
    assert check_au_document(au_docx.read(path), data) == []
    s1 = data["articles"][0]["paragraphs"][0]
    points = list(_walk(s1["points"]))
    assert [p["label"] for p in points] == [
        "section 1(a)", "section 1(b)", "section 1(b)(i)", "section 1(b)(ii)", "section 1(b)(iii)", "section 1(b)(iv)", "section 1(c)"]
    assert not [p for p in points if not p["key"]]  # no unlabelled point is a parent of labelled ones
    b = [p for p in points if p["key"] == "b"][0]
    assert b["interstitial"] == [{"after": [p for p in points if p["key"] == "ii"][0]["id"], "text": "if:"}]
    assert [p["key"] for p in b["sub_points"]] == ["i", "ii", "iii", "iv"]
    # closing words after the sub-list belong to (b), the item that owns it, not to (iv)
    assert b["trailing_text"] == "in any case."
    assert not [p for p in points if p["key"] == "iv"][0]["trailing_text"]
    # a marker followed by a space before its tab is still a labelled item, never trailing text
    c = [p for p in points if p["key"] == "c"]
    assert [p["label"] for p in c] == ["section 1(c)"] and not s1["trailing_text"]


def test_a_body_heading_is_served_and_dropping_it_fails_the_gate(schedule):
    from gateway.adapters.au import provisions_of

    path, data = schedule
    units = {u["id"]: u for u in provisions_of(data, "T")}
    assert units["part-1"]["kind"] == "title" and units["part-1"]["text"] == "Part 1\u2014Things"
    bad = copy.deepcopy(data)
    del bad["outline"][[e["kind"] for e in bad["outline"]].index("structure")]
    assert any(p.startswith("text:") for p in check_au_document(au_docx.read(path), bad))
    bad = copy.deepcopy(data)
    bad["outline"][[e["kind"] for e in bad["outline"]].index("structure")]["title"] = ""
    assert any("Things" in p or p.startswith("text:") for p in check_au_document(au_docx.read(path), bad))


def test_a_schedule_heading_is_served_and_dropping_it_fails_the_gate(schedule):
    path, data = schedule
    part = data["annexes"][0]["parts"][1]
    assert part["title"] == "Form 1\u2014Keep open notice" and part["label"] == "Schedule 1 Form 1"
    bad = copy.deepcopy(data)
    bad["annexes"][0]["parts"][1]["title"] = None
    assert any(p.startswith("text:") and "Form 1" in p for p in check_au_document(au_docx.read(path), bad))


_V1 = [
    ("ShortT", "Test Act 2001"), ("TOC5", "1\tOne\t1"), ("TOC5", "2\tTwo\t1"),
    ("ActHead2", "Part\u00a01\u2014Things"), ("ActHead5", "1  One"), ("subsection", "\t\tOne."),
    ("ActHead5", "2  Two"), ("subsection", "\t\tTwo."),
]
_V2 = [
    ("ShortT", "Test Act 2001"), ("TOC5", "3\tThree\t1"),
    ("ActHead2", "Part\u00a01\u2014Things"), ("ActHead5", "3  Three"), ("subsection", "\t\tThree."),
    ("ENotesHeading1", "Endnotes"),
]


def test_two_volumes_read_as_one_document_and_a_lost_section_fails(tmp_path):
    from sources.au.volumes import load

    paths = [_write(tmp_path / "v1.docx", _V1), _write(tmp_path / "v2.docx", _V2)]
    data = to_json(paths, _meta(2))
    doc, volumes, _ = load(paths)
    assert check_au_document(doc, data, volumes) == []
    assert [a["label"] for a in data["articles"]] == ["section 1", "section 2", "section 3"]
    assert len([e for e in data["outline"] if e["kind"] == "structure"]) == 1  # Part 1 is not announced twice
    lost = copy.deepcopy(data)
    del lost["articles"][2]
    assert any(p.startswith("volumes:") or p.startswith("outline:") for p in check_au_document(doc, lost, volumes))
    assert any("volumes:" in p for p in check_au_document(doc, data, volumes[:1]))  # a volume not read


def test_a_missing_volume_is_a_loud_failure():
    from sources.au.resolve import MissingVolume, Version, check_volumes_listed

    row = lambda n, fmt: {"volumeNumber": n, "format": fmt}  # noqa: E731
    ok = Version("C1", 0, "2026-01-01", "1", [row(1, "Word"), row(2, "Word")], [row(1, "Pdf"), row(2, "Pdf")])
    check_volumes_listed(ok)
    for word, pdf in (([row(1, "Word"), row(3, "Word")], []), ([row(1, "Word"), row(2, "Word")], [row(1, "Pdf"), row(2, "Pdf"), row(3, "Pdf")])):
        with pytest.raises(MissingVolume):
            check_volumes_listed(Version("C1", 0, "2026-01-01", "1", word, pdf))


def test_a_formula_drawing_is_served_by_its_alt_text_and_dropping_it_fails_the_gate(tmp_path):
    body = [
        ("ShortT", "Test Act 2001"), ("TOC5", "1\tRatio\t1"), ("ActHead5", "1  Ratio"),
        ("subsection", "\t(1)\tThe ratio is worked out using the formula:"),
        ("Normal", "@@drawing:start formula start fraction Total liabilities over Total equity end fraction end formula"),
        ("Normal", "@@drawing:"),
        ("subsection", "\t(2)\tThat is all."),
        ("ENotesHeading1", "Endnotes"),
    ]
    path = _write(tmp_path / "f.docx", body)
    data = to_json(path, _meta())
    assert check_au_document(au_docx.read(path), data) == []
    s1 = data["articles"][0]["paragraphs"][0]
    assert [(n["type"], n["text"], n["after"]) for n in s1["notes"]] == [
        ("formula", "start formula start fraction Total liabilities over Total equity end fraction end formula", "1")]
    assert data["document"]["exclusions"]["formulas_served"] == 1
    assert data["document"]["exclusions"]["graphics_omitted"] == 1  # the drawing with no alt text is counted
    bad = copy.deepcopy(data)
    bad["articles"][0]["paragraphs"][0]["notes"] = []
    assert any(p.startswith("notes:") for p in check_au_document(au_docx.read(path), bad))
    bad = copy.deepcopy(data)
    bad["document"]["exclusions"]["graphics_omitted"] = 0
    assert any(p.startswith("exclusions:") for p in check_au_document(au_docx.read(path), bad))


def test_request_retries_incomplete_read_then_reports_typed_error(monkeypatch):
    """A body cut off mid-stream (#24) is a transient failure, not a raw traceback."""
    import http.client

    from sources.au import fetch as au_fetch

    calls = []

    def truncated(request, timeout=None):
        calls.append(request)
        raise http.client.IncompleteRead(b"x" * 10)

    monkeypatch.setattr(au_fetch.urllib.request, "urlopen", truncated)
    monkeypatch.setattr(au_fetch, "_sleep", lambda seconds: None)
    with pytest.raises(au_fetch.AuServerError):
        au_fetch._request("https://example.invalid/x", retries=2)
    assert len(calls) == 3


def _regulation_endnote_keys_and_attachment(monkeypatch):
    from types import SimpleNamespace
    from sources.au import endnotes

    assert endnotes.key_numbers('r 1.0.02') == ['1.0.02']
    assert endnotes.key_numbers('r. 1.0.03') == ['1.0.03']
    assert endnotes.key_numbers('reg 7.1.12A(2)(a)') == ['7.1.12A']
    assert endnotes.key_numbers('r 7.1A.01') == ['7.1A.01']
    assert endnotes.key_numbers('regs 1.0.02(1), 1.0.03B(2)') == ['1.0.02', '1.0.03B']
    assert endnotes.key_numbers('rr 1.0.02–1.0.05') == []
    assert endnotes.key_numbers('r 1.0.02 heading') == []
    first = SimpleNamespace(number='1.0.02', amendments=[])
    other = SimpleNamespace(number='1.0.03', amendments=[])
    monkeypatch.setattr(endnotes, 'history_rows', lambda doc: [('r 1.0.02(1)', 'am No 8, 2010', [], False)])
    stats = endnotes.attach(None, [first, other], names={})
    assert stats['attached'] == 1 and len(first.amendments) == 1
    assert not other.amendments


def _gate_rejects_regulation_amendment_on_wrong_unit(synthetic):
    path, _meta, data = synthetic
    bad = copy.deepcopy(data)
    bad['articles'][0]['amendments'] = [{'ref': 'No 8, 2010', 'note': 'reg 2(1): am No 8, 2010'}]
    assert any("another provision's" in p for p in check_au_document(au_docx.read(path), bad))
    bad['articles'][1]['label'] = bad['articles'][0]['label']
    assert any(p.startswith("labels:") for p in check_au_document(au_docx.read(path), bad))


def _schedule_uses_its_own_provision_noun(tmp_path):
    body = [
        ('ShortT', 'Test Act 2001'), ('TOC5', '1\tEffect\t1'),
        ('ActHead5', '1  Effect'), ('subsection', 'This Act applies.'),
        ('ActHead1', 'Schedule 2—Rules'), ('ActHead5', '1-1  Operation'),
        ('subsection', '(1) This section applies.'), ('subsection', '(2) This section continues.'),
        ('SOText', 'First outline.'), ('SOText', 'Second outline.'),
        ('ActHead3', 'Division 1—First'), ('ActHead4', 'Subdivision A—First'),
        ('FreeForm', 'First words'), ('ActHead3', 'Division 2—Second'),
        ('ActHead4', 'Subdivision A—Second'), ('FreeForm', 'Second words'),
        ('ENotesHeading1', 'Endnotes'),
    ]
    data = to_json(_write(tmp_path / 'schedule.docx', body), _meta())
    part = next(p for a in data['annexes'] for p in a['parts'] if p.get('heading'))
    assert part['label'] == 'Schedule 2 section 1-1'
    assert [i['label'] for i in part['items'] if i['kind'] == 'simplified_outline'] == [
        'Schedule 2 section 1-1, paragraph 3', 'Schedule 2 section 1-1, paragraph 4']
    subdivisions = [p['label'] for a in data['annexes'] for p in a['parts'] if 'Subdivision A' in p['label']]
    assert len(subdivisions) == 2 and len(set(subdivisions)) == 2


def _schedule_table_rows_are_citable_and_gate_catches_loss(tmp_path):
    body = [('ShortT', 'Test Act 2001'), ('TOC5', '1\tEffect\t1'),
            ('ActHead5', '1  Effect'), ('subsection', 'This Act applies.'),
            ('ActHead1', 'Schedule 3—Penalties'), (None, 'Note: See section 1.')]
    table = '<w:tbl>' + ''.join('<w:tr>' + ''.join('<w:tc>' + _para(None, c) + '</w:tc>' for c in row)
                                 + '</w:tr>' for row in [('Provision', 'Penalty'), ('1', 'Fine')]) + '</w:tbl>'
    xml = f'<w:document {_NS}><w:body>' + ''.join(_para(s, t) for s, t in body) + table + _para('ENotesHeading1', 'Endnotes') + '</w:body></w:document>'
    path = tmp_path / 'table.docx'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('word/document.xml', xml)
    data = to_json(path, _meta())
    rows = [i for a in data['annexes'] for p in a['parts'] for i in p['items'] if i['kind'] == 'table_row']
    assert [(r['label'], r['text']) for r in rows] == [('Schedule 3, table row 1', 'Provision | Penalty'),
                                                        ('Schedule 3, table row 2', '1 | Fine')]
    assert check_au_document(au_docx.read(path), data) == []
    broken = copy.deepcopy(data)
    broken['annexes'][0]['parts'][0]['items'].pop()
    assert any(p.startswith('notes:') for p in check_au_document(au_docx.read(path), broken))
