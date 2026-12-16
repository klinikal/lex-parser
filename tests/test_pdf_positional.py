"""Positional extraction (common/narrative_pdf.py, `positional_footnotes`): structure and error paths.

Synthetic one-to-three-page PDFs (tests/pdf_builder.py) carry no publisher text:
what is under test is how an operand is classified, from its size and place, and
that anything that does not reconcile is refused rather than guessed at. The
real-document assertions are in sources/esma/tests/.
"""

import pytest

from common import narrative_pdf
from common.narrative_pdf import PdfLayout, extract_body
from tests.pdf_builder import make_pdf, marker, page

BODY_Y = 700
FOOT_Y = 120


def layout(pages=1, **kw):
    return PdfLayout(first_page=1, last_page=pages, header_patterns=(), positional_footnotes=True,
                     footnote_first=1, **kw)


def one_footnote_page(number="1", scale=1.0, fn=1, tj=False, extra_body=()):
    """Body "1. The firm must comply" + superscript fn, footer "fn Source text"."""
    body = [(BODY_Y, "1. The firm must comply with"), (BODY_Y - 15 * scale, "the guideline.")] + list(extra_body)
    content = page(body=body, footer=[(FOOT_Y, "Source text of the note")], number=number, scale=scale)
    content += marker(72 + 190 * scale, BODY_Y + 4 * scale, fn, scale, tj) + marker(72, FOOT_Y + 3 * scale, fn, scale, tj)
    return content


def read(tmp_path, pages, **kw):
    pdf = make_pdf(tmp_path / "t.pdf", pages)
    return extract_body(pdf, layout(len(pages), **kw))


def test_marker_is_removed_and_footnote_text_attached(tmp_path):
    body = read(tmp_path, [one_footnote_page()])
    assert body.lines == ["1. The firm must comply with", "the guideline."]
    assert body.footnotes == {1: "Source text of the note"}
    assert [(n, p) for n, p, _ in body.positional_markers] == [(1, 1)]
    assert body.exclusions == {"header_lines": 0, "page_number_lines": 1, "footnote_lines": 1,
                               "footnote_markers": 1, "word_repairs": 0}


def test_sizes_are_read_from_the_document_not_declared(tmp_path):
    """The same page at 1.7x and at 0.6x gives the same result: no size is written down."""
    base = read(tmp_path, [one_footnote_page()])
    for scale in (1.7, 0.6):
        scaled = read(tmp_path, [one_footnote_page(scale=scale)])
        assert scaled.lines == base.lines and scaled.footnotes == base.footnotes


def test_markers_shown_through_a_TJ_array_are_found_and_removed(tmp_path):
    body = read(tmp_path, [one_footnote_page(tj=True)])
    assert body.lines == ["1. The firm must comply with", "the guideline."]
    assert body.footnotes == {1: "Source text of the note"}


def test_multi_digit_marker_and_two_footnotes_on_one_page(tmp_path):
    content = page(body=[(BODY_Y, "1. First sentence"), (BODY_Y - 15, "second sentence.")],
                   footer=[(FOOT_Y, "Note ten"), (FOOT_Y - 12, "Note eleven")])
    content += (marker(150, BODY_Y + 4, 10) + marker(150, BODY_Y - 11, 11)
                + marker(72, FOOT_Y + 3, 10) + marker(72, FOOT_Y - 9, 11))
    body = extract_body(
        make_pdf(tmp_path / "m.pdf", [content]),
        PdfLayout(first_page=1, last_page=1, header_patterns=(), positional_footnotes=True, footnote_first=10))
    assert body.footnotes == {10: "Note ten", 11: "Note eleven"}
    assert body.lines == ["1. First sentence", "second sentence."]


def test_a_lone_space_operand_between_words_is_kept(tmp_path):
    """"compatible" ' ' "with": dropping the blank operand glued the words."""
    # three operands of one text object: they abut, so the middle one IS the space
    content = ("BT /F1 12 Tf 1 0 0 1 72 700 Tm (1. a product is compatible) Tj ( ) Tj (with, including) Tj ET\n"
               + page(footer=[(FOOT_Y, "Note")]) + marker(72, FOOT_Y + 3, 1) + marker(320, 704, 1))
    body = read(tmp_path, [content])
    assert body.lines == ["1. a product is compatible with, including"]


def test_footnote_text_that_runs_onto_the_next_page_is_attached(tmp_path):
    p1 = one_footnote_page()
    p2 = page(body=[(BODY_Y, "2. Second page paragraph.")], footer=[(FOOT_Y + 30, "carried on from the page before")],
              number="2")
    body = read(tmp_path, [p1, p2])
    assert body.footnotes == {1: "Source text of the note carried on from the page before"}


@pytest.mark.parametrize("name, build, message", [
    ("marker in the body, no footnote", lambda: page(body=[(BODY_Y, "1. Text")], footer=[(FOOT_Y, "Note")])
        + marker(150, BODY_Y + 4, 1), "1 body-side and 0 footnote-side"),
    ("body marker with no footer number", lambda: page(body=[(BODY_Y, "1. Text")], footer=[(FOOT_Y, "Note")])
        + marker(150, BODY_Y + 4, 1) + marker(72, FOOT_Y + 3, 2), "expected exactly one of each"),
    ("footer number with no body marker", lambda: page(body=[(BODY_Y, "1. Text")], footer=[(FOOT_Y, "Note")])
        + marker(72, FOOT_Y + 3, 1), "expected exactly one of each"),
    ("the same marker twice in the body", lambda: page(body=[(BODY_Y, "1. Text"), (BODY_Y - 15, "more")],
        footer=[(FOOT_Y, "Note")]) + marker(150, BODY_Y + 4, 1) + marker(160, BODY_Y - 11, 1)
        + marker(72, FOOT_Y + 3, 1), "expected exactly one of each"),
    ("footnotes out of order down the page", lambda: page(body=[(BODY_Y, "1. Text"), (BODY_Y - 15, "more")],
        footer=[(FOOT_Y, "Two"), (FOOT_Y - 12, "One")]) + marker(150, BODY_Y + 4, 1) + marker(150, BODY_Y - 11, 2)
        + marker(72, FOOT_Y + 3, 2) + marker(72, FOOT_Y - 9, 1), "unbroken ascending run"),
    ("a footnote with no text", lambda: page(body=[(BODY_Y, "1. Text")], footer=[(FOOT_Y + 20, "Orphan")])
        + marker(150, BODY_Y + 4, 1) + marker(72, FOOT_Y - 30, 1), "above the first footnote marker|has no text"),
    ("no page-number artifact", lambda: page(body=[(BODY_Y, "1. Text")], artifact=False),
        "page-number artifact"),
    ("the wrong page number", lambda: page(body=[(BODY_Y, "1. Text")], number="7"), "page-number artifact '1'"),
])
def test_what_does_not_reconcile_is_refused(tmp_path, name, build, message):
    with pytest.raises(ValueError, match=message):
        read(tmp_path, [build()])


def test_footnote_numbers_must_run_on_across_pages(tmp_path):
    p1 = one_footnote_page()
    p2 = page(body=[(BODY_Y, "2. Next page")], footer=[(FOOT_Y, "Wrong number")], number="2")
    p2 += marker(150, BODY_Y + 4, 3) + marker(72, FOOT_Y + 3, 3)
    with pytest.raises(ValueError, match="footnote 3 found where 2 is next"):
        read(tmp_path, [p1, p2])


def test_declared_footnote_count_is_checked(tmp_path):
    with pytest.raises(ValueError, match="1 footnotes found, the layout declares 2"):
        read(tmp_path, [one_footnote_page()], footnote_count=2)


def test_tagged_tables_declared_but_pdf_untagged_fails_loudly(tmp_path):
    with pytest.raises(ValueError, match="no structure tree"):
        read(tmp_path, [one_footnote_page()], tables="tagged")


def test_default_layout_never_reads_by_position(tmp_path, monkeypatch):
    """EBA's layouts do not opt in; their extraction must not touch the operand reader."""
    assert PdfLayout(1, 1, ()).positional_footnotes is False and PdfLayout(1, 1, ()).tables is None
    monkeypatch.setattr(narrative_pdf, "read_page", lambda *a: pytest.fail("positional reader used"))
    pdf = make_pdf(tmp_path / "d.pdf", [page(body=[(BODY_Y, "Some body text.")], artifact=False)])
    body = extract_body(pdf, PdfLayout(first_page=1, last_page=1, header_patterns=(r"nothing",)))
    assert body.lines == ["Some body text."] and body.positional_markers == []
