"""`render` replays a page's content stream parsed once; it must give pypdf's own text and never leak a blanking."""

from pathlib import Path

import pytest

from common import pdf_ops

FIXTURE = Path(__file__).resolve().parents[2] / "sources/esma/tests/fixtures/ESMA35-1872330276-2030.pdf"


@pytest.mark.skipif(not FIXTURE.exists(), reason="ESMA fixture not present")
def test_render_matches_a_fresh_parse_and_is_repeatable():
    from pypdf import PdfReader

    page = PdfReader(str(FIXTURE)).pages[1]
    shows = pdf_ops.read_page(page)
    assert len(shows) > 3
    keep = {s.ordinal for s in shows[::2]}

    cached = pdf_ops.render(page, keep)
    ops = page.__dict__["_lex_operations"]
    assert ops  # the parse was stored by the first render
    assert pdf_ops.render(page, keep) == cached  # a second replay is unaffected by the first one's blanking
    assert page.__dict__["_lex_operations"] is ops  # and reused, not parsed again

    page._lex_operations = None  # force pypdf's own parse
    assert pdf_ops.render(page, keep) == cached
