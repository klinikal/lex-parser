"""Generic structural invariants — run against WHATEVER HTML files exist in
source_documents/ (top level and secondary/), not hardcoded to MiCA/DORA/GDPR.

Every other test file in this suite is a regression test against one of the
specific regulations we've hand-verified — real, load-bearing, but useless
to someone converting a regulation we've never seen. If you drop a new
regulation's HTML into source_documents/ and run pytest, THESE tests
automatically start running against it and catch the class of bug that
doesn't need regulation-specific knowledge to detect: crashes, duplicate
citation ids, empty text where there should be content, malformed nesting.
They can't tell you your new regulation's Article 12 says what you think it
says — only real ground-truth checking (see the eurlex-reg-parser-loop
skill/README) can do that — but they're a genuine, immediate sanity check
with zero setup beyond fetching the HTML.

No source documents fetched yet? These collect zero tests and pass
trivially — nothing to check yet, not a failure.
"""

import re
from pathlib import Path

import pytest

from common.paths import SOURCE_DIR as _SOURCE_DIR
from sources.eu import consolidated
from sources.eu.annexes import parse_annexes, roman_to_int
from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.definitions import extract_definitions
from sources.eu.export import to_json

_FIXTURE_DIR = Path(__file__).parent / "fixtures"
HTML_FILES = (
    sorted(_FIXTURE_DIR.glob("*.html"))
    + sorted(_SOURCE_DIR.glob("*.html"))
    + sorted(_SOURCE_DIR.glob("secondary/*.html"))
)


def _ids(html_path):
    return html_path.stem


def _parse(html_path):
    """(recitals, articles, annexes, definitions lead pattern) for either
    document dialect — a consolidated text is walked by its own module, and
    running the Official Journal walkers on it would pass vacuously."""
    soup = load(html_path)
    if consolidated.is_consolidated(soup):
        return [], consolidated.parse_articles(soup), consolidated.parse_annexes(soup), r"following definitions apply"
    return parse_recitals(soup), parse_articles(soup), parse_annexes(soup), None


@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_parses_without_crashing(html_path):
    """The whole pipeline — recitals, articles, annexes, definitions,
    usage tagging, JSON export — must run to completion on any real
    EUR-Lex document, or raise a ValueError with a clear message (the
    project's own "fail loud" convention), never an unhandled crash of
    some other exception type.
    """
    try:
        to_json(html_path)
    except ValueError as e:
        pytest.fail(
            f"{html_path.name}: parser hit an unhandled document shape — "
            f"{e}. This is expected to happen on genuinely new regulations "
            f"(see README Contributing) — if you hit this, a PR/issue with "
            f"this file is the most useful thing you can send."
        )


@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_recitals_are_well_formed(html_path):
    recitals = _parse(html_path)[0]
    ids = [r.id for r in recitals]
    numbers = [r.number for r in recitals]
    assert len(ids) == len(set(ids)), f"{html_path.name}: duplicate recital ids"
    assert len(numbers) == len(set(numbers)), f"{html_path.name}: duplicate recital numbers"
    assert all(r.text.strip() for r in recitals), f"{html_path.name}: a recital has empty text"


def _walk_points(points):
    for p in points:
        yield p
        yield from _walk_points(p.sub_points)


@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_articles_and_points_are_well_formed(html_path):
    articles = _parse(html_path)[1]
    article_ids = [a.id for a in articles]
    article_numbers = [a.number for a in articles]
    assert len(article_ids) == len(set(article_ids)), f"{html_path.name}: duplicate article ids"
    assert len(article_numbers) == len(set(article_numbers)), (
        f"{html_path.name}: duplicate article numbers"
    )

    for art in articles:
        for para in art.paragraphs:
            digits = "".join(c for c in art.number if c.isdigit())
            assert para.id.startswith(f"{int(digits):03d}{art.number[len(digits):]}."), (
                f"{html_path.name}: paragraph {para.id} doesn't belong to article {art.number}"
            )
            all_points = list(_walk_points(para.points))
            point_ids = [p.id for p in all_points]
            assert len(point_ids) == len(set(point_ids)), (
                f"{html_path.name}: duplicate point ids in {para.id}: {point_ids}"
            )
            for p in all_points:
                assert p.key, f"{html_path.name}: point {p.id} has an empty key"
                assert p.text.strip() or p.trailing_text.strip(), (
                    f"{html_path.name}: point {p.id} has no text at all"
                )


@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_annexes_are_well_formed(html_path):
    for annex in _parse(html_path)[2]:
        if annex.roman:
            roman_to_int(annex.roman)  # raises ValueError if malformed
        assert annex.parts or annex.data_table, (
            f"{html_path.name}: annex {annex.id} has neither parts nor a data table"
        )


@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_definitions_glossary_entries_are_well_formed(html_path):
    """extract_definitions either returns a list (empty is fine — most
    secondary legislation has no Definitions article of its own) or raises
    ValueError for genuine ambiguity — never returns malformed entries.
    """
    _, articles, _, lead_text = _parse(html_path)
    try:
        definitions = extract_definitions(articles, lead_text)
    except ValueError:
        return  # documented, deliberate failure mode — not a bug to flag here
    citation_ids = [d.citation_id for d in definitions]
    assert len(citation_ids) == len(set(citation_ids)), f"{html_path.name}: duplicate definitions"
    assert all(d.term.strip() for d in definitions), f"{html_path.name}: a definition has no term"


def _norm(text):
    return "".join(c for c in text if c.isalnum() or c in "☐") if text else ""


def _out_text(unit):
    parts = []

    def walk_points(points):
        for p in points:
            parts.append(p.text)
            walk_points(p.sub_points)
            parts.append(p.trailing_text)

    parts.append(getattr(unit, "text", ""))
    parts.append(getattr(unit, "trailing_text", ""))
    walk_points(getattr(unit, "points", []))
    for para in getattr(unit, "paragraphs", []):
        parts.append(para.text)
        walk_points(para.points)
        parts.append(para.trailing_text)
    for part in getattr(unit, "parts", []):
        parts.append(part.title or "")
        walk_points(part.items)
        parts.append(part.trailing_text)
    parts.extend(" ".join(r) for r in (getattr(unit, "data_table", None) or []))
    parts.append(getattr(unit, "title", "") or "")
    return _norm(" ".join(parts))


@pytest.mark.documents
@pytest.mark.parametrize("html_path", HTML_FILES, ids=_ids)
def test_no_source_paragraph_text_is_silently_dropped(html_path):
    """Every non-footnote <p> inside an article's numbered-paragraph div or an
    annex must appear in that unit's output. Compares letters and digits only,
    so it is order-blind; checks <p> only (not other tags); skips strings of
    10 characters or fewer (point keys, "ANNEX I") and consolidated texts (their
    walker raises on unknown blocks). Data tables and their captions
    (oj-ti-tbl) are not served and are not compared. Guards the MiCA Art 6(3) wrapper-<div> drop."""
    soup = load(html_path)
    if consolidated.is_consolidated(soup):
        pytest.skip("consolidated walker raises on any unknown block")
    units = {a.id: a for a in parse_annexes(soup)}
    for art in parse_articles(soup):
        for para in art.paragraphs:
            units[para.id] = para
    missing = []
    for div in soup.find_all("div", id=True):
        unit = units.get(div["id"])
        if unit is None:
            continue
        if re.fullmatch(r"\d{3}\.\d{3}", div["id"]):
            # Skip a quoted amending paragraph whose id merely collides.
            parent = div.find_parent("div", id=True)
            if parent is None or parent["id"] != f"art_{int(div['id'][:3])}":
                continue
        out = _out_text(unit)
        for p in div.find_all("p"):
            if {"oj-note", "oj-ti-tbl"} & set(p.get("class") or []) or p.find_parent("div", id=True) is not div:
                continue
            text = _norm(re.sub(r"^\s*\d+\.\s", "", p.get_text()))
            # Point keys "(ii)" and the "ANNEX I" label are structure, not text.
            if len(text) <= 10 or re.fullmatch(r"annex[ivxlcdm]*", text, re.I):
                continue
            if text not in out:
                missing.append((div["id"], p.get_text()[:80]))
    assert not missing, f"{html_path.name}: source text absent from output: {missing[:5]}"
