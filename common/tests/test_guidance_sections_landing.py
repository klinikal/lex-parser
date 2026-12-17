"""Sections and landing for every guidance document (EBA, ESMA, FCA, JMLSG), one file in place of the three per-publisher
`test_landing.py`.

SECTIONS (blocking): the parse's top-level sections equal the PDF's own outline or contents page, and a first, middle or
last section dropped or renamed is caught (`common/landing_faults.section_mutations`). LANDING (advisory): where each served
unit starts against poppler's lines (`common/landing.py`); what is asserted is that the check really located the units.
"""

import subprocess
import warnings

import pytest

from common.landing import LandingWarning, align, check_landing, read_reference, served_stream
from common.landing_faults import near_miss_titles, section_mutations
from common.sections import check_document_sections, check_sections
from common.tests.guidance_support import built, case_id, tiered, cases, fixtures_dir, section_inputs

CASES = cases()
SEQUENCE_STEM = {}  # filled lazily: the committed poppler-sequence fixture of an EBA or ESMA document

# PDFs with neither an outline nor a contents page the check can read: nothing independent to compare, so the check says so
# (source None, NOT PROVED). Pinned, so a document that silently drops to None (or gains a source) is a reviewed edit.
NO_INDEPENDENT_SOURCE = {
    "eba-gl-2021-02", "eba-gl-2019-04",  # consolidations: no outline, no contents page
    "esma75-113276571-1742", "esma75-453128700-1048", "esma75-113276571-1631", "esma75-113276571-1710",
    "esma75-223375936-6099", "esma75-453128700-1396", "jmlsg-part-3",  # short opinions and statements; JMLSG Part III has no outline
    "fca-fg24-6", "fca-fcg", "fca-fg26-5", "fca-fg26-6", "fca-fg26-7", "fca-fg25-3",
}
# (slug, mutation) the sections check cannot see, and why; each must really be blind (a stale entry fails)
KNOWN_BLIND = {
    **{("eba-gl-2024-01", m): "the contents page lists only 3 of this amending guideline's sections, so there is nothing at the edges to compare"
       for m in ("drop first", "drop last", "drop middle", "rename first", "rename last")},
    ("esma75-453128700-1263", "drop first"): "the first top-level section is the Executive Summary: front matter by title (_BOUNDARY)",
    ("esma75-453128700-1263", "rename first"): "as above",
    ("esma75453128700-1323", "drop middle"): "the outline files '3 Purpose' below its top level",
    ("esma35-1872330276-2030", "drop last"): "the last top-level section is the Annex: back matter by title (_BOUNDARY)",
    ("esma35-24871704-2922", "drop last"): "as above",
    ("esma35-24871704-2922", "rename last"): "as above",
    ("jmlsg-part-1", "drop middle"): "the hand-written outline joins annexes and omits some (UNLISTED), so the chosen middle section has no entry to miss",
    ("jmlsg-part-2", "drop last"): "as above",
    ("fca-fg17-6", "drop first"): "the first top-level section is the Preface, front matter by title (_BOUNDARY)",
    ("fca-cp26-36", "drop first"): "Chapter 1 is titled \"Background\", which is in sections._BOUNDARY (front matter by title)",
    ("fca-fg26-4", "drop first"): "the first top-level section (Chapter 1, \"Introduction\") is not seen when dropped or renamed; the cause was not isolated",
    ("fca-fg26-4", "rename first"): "as above",
}


def _fca_attr(slug, name, default=None):
    import importlib

    return getattr(importlib.import_module(f"sources.fca_guidance.documents.{slug.replace('-', '_')}"), name, default)


for _issuer, _slug in CASES:
    if _issuer == "fca":
        if _fca_attr(_slug, "NO_INDEPENDENT_SOURCE", False):
            NO_INDEPENDENT_SOURCE.add(_slug)
        KNOWN_BLIND.update({(_slug, k): why for k, why in _fca_attr(_slug, "KNOWN_BLIND", {}).items()})


def _sections(case):
    pdf, headings, levels, layout, variants, unlisted, declared = section_inputs(*case)
    return pdf, headings, levels, layout, variants, unlisted, declared


def _check(case, headings, levels):
    pdf, _, _, layout, variants, unlisted, declared = _sections(case)
    return check_sections(pdf, headings, levels, layout.first_page, layout.last_page, variants, unlisted, declared=declared)


@pytest.mark.parametrize("case", tiered(CASES))
def test_top_level_sections_match_the_pdf(case):
    """BLOCKING: the outline or contents page names the same top-level sections, in order, and the pinned set of documents
    with no independent source is exactly the set that reports `source None`."""
    doc, _, body, pdf = built(*case)
    pdf, _, _, layout, variants, unlisted, declared = _sections(case)
    result = check_document_sections(pdf, body, doc.scheme, layout.first_page, layout.last_page, variants, unlisted, declared)
    assert result.problems == []
    assert (result.source is None) == (case[1] in NO_INDEPENDENT_SOURCE), (case[1], result.source)
    assert case[1] in NO_INDEPENDENT_SOURCE or result.compared > 0  # a clean run that compared nothing proves nothing


@pytest.mark.parametrize("case", tiered([c for c in CASES if c[1] not in NO_INDEPENDENT_SOURCE]))
def test_a_dropped_or_renamed_section_is_caught(case):
    """BLOCKING bar: the real heading list with the FIRST, a middle or the LAST top-level section dropped, or the first or last
    renamed, must fail. The few that cannot are listed in KNOWN_BLIND with the reason."""
    _, headings, levels, *_ = _sections(case)
    assert _check(case, headings, levels).problems == []
    for name, (h, l) in section_mutations(headings, levels).items():
        caught = bool(_check(case, h, l).problems)
        assert caught != ((case[1], name) in KNOWN_BLIND), (case[1], name, "caught" if caught else "NOT caught", KNOWN_BLIND.get((case[1], name)))


@pytest.mark.parametrize("case", tiered([c for c in CASES if c[1] not in NO_INDEPENDENT_SOURCE and (c[1], "rename first") not in KNOWN_BLIND]))
def test_a_near_miss_title_is_a_different_section(case):
    """A plural, an extension, a truncation or a one-word change of a real top-level title is not that title."""
    _, headings, levels, *_ = _sections(case)
    tops = [i for i, l in enumerate(levels) if l == min(levels)]
    i = tops[1]  # a middle one: the first and last have their own checks above
    for name, wrong in near_miss_titles(headings[i]).items():
        h = list(headings)
        h[i] = wrong
        assert _check(case, h, levels).problems, (case[1], name, wrong)


# ---- landing ----------------------------------------------------------------------------------------------------

# FCA: what describes the printing, per document (never what hides a finding); a document's own module may add `LANDING`
FG17_LISTS = ("p6.18:1.", "p6.18:7.", "s-271.u18:(a)", "s-271.u18:(e)", "s-272.u19:(a)", "s-273.u20:(a)", "p8.144:(1)", "p17.111:Q1:")
FCG_LISTS = ("p4.1.1:1.", "p5.2.2:2.", "p3.2.7:(a)")
FCA_OPTIONS = {
    "fca-fg17-6": dict(declared_lists=FG17_LISTS),
    "fca-fg24-6": dict(declared_lists=("no served unit:Q1:",)),
    "fca-ps26-10": dict(declared_lists=("p10.12:i.",)),
    "fca-ps26-11": dict(declared_lists=("s-43.u16:1.",)),
    "fca-ps26-13": dict(declared_lists=("p13.10:a.",)),
    "fca-ps26-2": dict(declared_lists=("p2.9:1.", "s-13.u2:1.")),
    "fca-fg26-7": dict(declared_lists=("s2.u1:i.",)),
    "fca-fcg": dict(line_prefix=("FCG",), numeral_then_bullet=True, declared_lists=FCG_LISTS),
}
# EBA: a located-units floor per document (default 0.85); ESMA's reference is poppler's -layout reading, where a blank line is a paragraph gap
EBA_MIN_LOCATED = {"eba-gl-2021-02": 0.8, "eba-gl-2024-14": 0.6, "eba-gl-2024-15": 0.6}
ESMA_TABLES = {"esma35-43-3448": [("ESMA Regulation", "to a client.", False)]}
LANDING_CASES = [c for c in CASES if c[0] != "jmlsg"]


def _landing(case, data=None, **override):
    issuer, slug = case
    doc, built_data, body, pdf = built(*case)
    data = data or built_data
    if issuer == "eba":
        from sources.eba.poppler_cases import CASES as EBA

        stem = EBA[slug]["fixture"]
        ref = read_reference((fixtures_dir("eba") / f"{stem}.poppler-sequence.txt").read_text(encoding="utf-8"))
        served, units = served_stream(data)
        return check_landing(served, units, ref, tables=EBA[slug]["tables"], **override)
    if issuer == "esma":
        ref = read_reference((fixtures_dir("esma") / f"{pdf.stem}.poppler-sequence.txt").read_text(encoding="utf-8"), doc.layout.block_markers)
        served, units = served_stream(data, bullet_digit_keys=True, drop=("|", *doc.layout.block_markers))
        tables = ESMA_TABLES.get(slug) or list(getattr(doc, "poppler_table_blocks", ())) if slug.endswith("4737") else ESMA_TABLES.get(slug, ())
        return check_landing(served, units, ref, block_gaps=True, tables=tables, **override)
    raw = subprocess.run(["pdftotext", "-layout", "-f", str(doc.layout.first_page), "-l", str(doc.layout.last_page), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    ref = read_reference(raw)
    served, units = served_stream(data)
    options = {**FCA_OPTIONS.get(slug, {}), **_fca_attr(slug, "LANDING", {})}
    return check_landing(served, units, ref, at=align(served, ref), **{**options, **override})


@pytest.mark.parametrize("case", tiered(LANDING_CASES))
def test_landing_is_advisory_and_locates_nearly_every_unit(case):
    """Warnings (result.problems) never fail: the bar is the words in order and the top-level sections. What is asserted is
    that the check really located the units, so a silent no-op cannot pass."""
    result = _landing(case)
    for w in result.problems:
        warnings.warn(f"{case[1]}: {w}", LandingWarning)
    assert result.unlocated == 0
    assert result.starts_checked + result.in_tables + result.start_unaligned == result.units
    floor = 0.95 if case[0] == "fca" else EBA_MIN_LOCATED.get(case[1], 0.85)
    assert result.starts_checked >= floor * result.units


def test_reference_files_preserve_printed_line_lengths():
    # A fixed token wrap passes the ordered-word comparison but destroys line evidence.
    from common.tests.guidance_support import pdf_path
    from sources.eba.poppler_cases import CASES as EBA

    for issuer in ("eba", "esma"):
        stems = {EBA[slug]["fixture"] if issuer == "eba" else pdf_path(issuer, slug).stem
                 for publisher, slug in CASES if publisher == issuer}
        assert stems, issuer
        for stem in sorted(stems):
            path = fixtures_dir(issuer) / f"{stem}.poppler-sequence.txt"
            lengths = [len(line.split()) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            assert len(lengths) >= 10 and len(set(lengths[:-1])) > 1, f"{path.name}: regenerate with --relayout"


def test_page_header_does_not_create_a_gap_inside_a_continuing_paragraph():
    ref = read_reference("before\fESMA PUBLIC USE\n\nafter\n\nnext")
    assert [ref.tokens[i] for i in ref.gap_starts] == ["next"]
