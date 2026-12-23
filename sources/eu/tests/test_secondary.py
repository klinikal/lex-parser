"""Regression tests for the two structural fixes found parsing MiCA secondary
legislation (2026-07-07): formula tables inside a paragraph, and multi-chunk
annex data tables. Real fixtures, not synthetic HTML, per project convention.
"""

from sources.eu.tests.conftest import require_source_document
from common.paths import SOURCE_DIR
from sources.eu.export import to_json

SOURCE_DOCS = SOURCE_DIR / "secondary"


def test_formula_table_does_not_crash_and_is_not_lost():
    data = to_json(require_source_document(SOURCE_DOCS / "32024R1506.html"))
    art2 = next(a for a in data["articles"] if a["number"] == "2")
    para2 = next(p for p in art2["paragraphs"] if p["number"] == "2")
    # Two real lettered points (a)/(b) must still parse correctly.
    assert [pt["key"] for pt in para2["points"]] == ["a", "b"]
    # The formula's own content must survive somewhere, not be silently
    # dropped — it lands in trailing_text (interleaved with the two
    # "...following formula:" lead sentences already captured there).
    assert "total aggregate value of transactions" in para2["trailing_text"]


def test_multi_chunk_annex_data_table_does_not_crash_and_keeps_all_rows():
    data = to_json(require_source_document(SOURCE_DOCS / "32024R2902.html"))
    annex1 = next(a for a in data["annexes"] if a["roman"] == "I")
    assert annex1["data_table"] is not None
    flat = [cell for row in annex1["data_table"] for cell in row]
    # A borderOj divider box's content ("Country:") must survive alongside
    # the oj-table chunks' own content (a template header) — proves both
    # table classes route into the same flat data_table, in order, with
    # nothing silently dropped.
    assert any("Country" in cell for cell in flat)
    assert any("ISSUER TEMPLATES" in cell for cell in flat)


def test_toc_shaped_annex_table_does_not_crash_and_keeps_content():
    # Annex II/IV both open with an unclassed table-of-contents table: 3
    # real, non-empty cells (section label, title, page number) — not a
    # point table (no empty spacer cell) and not classed, so it must still
    # route to data_table rather than being mis-parsed as a point.
    data = to_json(require_source_document(SOURCE_DOCS / "32024R2902.html"))
    annex2 = next(a for a in data["annexes"] if a["roman"] == "II")
    assert annex2["data_table"] is not None
    flat = [cell for row in annex2["data_table"] for cell in row]
    assert any("GENERAL INSTRUCTIONS" in cell for cell in flat)


def test_letter_dot_key_format_recognized():
    # Annex II item 10's sub-points use a bare lowercase letter + period
    # ("a.", "b.") instead of either existing key format ("(a)" or "N.") —
    # a third real key shape, found via direct HTML inspection. Used
    # throughout Annexes II and IV (10 items across both), not a one-off.
    # Part index is .005 (not .004) because "PART I: GENERAL INSTRUCTIONS"
    # is now correctly counted as its own (empty) part — see the annex
    # title-extraction fix in sources/eu/annexes.py (2026-07-07).
    data = to_json(require_source_document(SOURCE_DOCS / "32024R2902.html"))
    annex2 = next(a for a in data["annexes"] if a["roman"] == "II")
    item10 = next(
        item
        for part in annex2["parts"]
        for item in part["items"]
        if item["id"].endswith(".005.point_10")
    )
    assert [sp["key"] for sp in item10["sub_points"]] == ["a", "b"]
    assert "habitual residence" in item10["sub_points"][0]["text"]


def test_unnumbered_single_annex_with_digit_id_is_not_dropped():
    # A single unnumbered "ANNEX" (no printed roman numeral) gets
    # id="anx_1" instead of "anx_I" — the old regex only matched roman
    # numerals, so 12 of 37 secondary-legislation instruments silently
    # produced an empty annexes array (2026-07-07 QA wave 1 fan-out).
    data = to_json(require_source_document(SOURCE_DOCS / "32025R0292.html"))
    assert len(data["annexes"]) == 1
    annex = data["annexes"][0]
    assert annex["roman"] == ""
    assert annex["number"] == "1"
    assert annex["id"] == "anx_1"
    assert "Template document for cooperation arrangements" in annex["title"]
    assert len(annex["parts"]) == 11


def test_annex_title_in_second_doc_ti_paragraph_not_missed():
    # Most secondary-legislation annexes print their title as a second
    # consecutive <p class="oj-doc-ti"> right after the "ANNEX N" label,
    # not folded into the first oj-ti-grseq-1 paragraph like MiCA's own
    # annexes. The old code only checked oj-ti-grseq-1, so these titles
    # came out empty or, worse, got mis-set to the first Part header's
    # text (2026-07-07 QA wave 1 fan-out).
    data = to_json(require_source_document(SOURCE_DOCS / "32024R2545.html"))
    annex1 = next(a for a in data["annexes"] if a["roman"] == "I")
    assert annex1["title"] == "FORM FOR REQUEST FOR COOPERATION OR EXCHANGE OF INFORMATION"


def test_annex_part_trailing_text_not_dropped():
    # A closing sentence after an annex part's final item table (same shape
    # as Paragraph/Point.trailing_text) was silently dropped — AnnexPart
    # had no field to hold it. Found via QA wave 2 fan-out (2026-07-08),
    # 32025R0299's single annex part.
    data = to_json(require_source_document(SOURCE_DOCS / "32025R0299.html"))
    annex = data["annexes"][0]
    part = annex["parts"][0]
    assert part["trailing_text"] == (
        "For the purposes of points (b)(iii) to (viii), the crypto-asset "
        "service provider shall use for the self-assessment the daily "
        "average over a one-year reference period."
    )


def test_paragraph_with_two_separate_point_lists_gets_unique_ids():
    # Art 6(1) has a main (a)/(b)/(c) list, then a sentence introducing its
    # OWN (a)/(b)/(c) list ("For the purposes of ... point (b)(ii), ...
    # shall mean any of the following:"). Flattening both runs into one
    # id-space collided identical printed keys. Found via QA wave 4 fan-out
    # (2026-07-08).
    data = to_json(require_source_document(SOURCE_DOCS / "32025R1142.html"))
    art6 = next(a for a in data["articles"] if a["number"] == "6")
    para1 = next(p for p in art6["paragraphs"] if p["number"] == "1")
    ids = [pt["id"] for pt in para1["points"]]
    assert len(ids) == len(set(ids)), f"duplicate point ids: {ids}"
    keys = [pt["key"] for pt in para1["points"]]
    assert keys == ["a", "b", "a", "b", "c"]
    assert ids == [
        "006.001.point_a",
        "006.001.point_b",
        "006.001.grp1.point_a",
        "006.001.grp1.point_b",
        "006.001.grp1.point_c",
    ]
    # the sentence between the two lists is the paragraph's own, in print order: not point (b)'s text
    assert para1["points"][1]["trailing_text"] == "" and para1["trailing_text"] == ""
    (between,) = para1["interstitial"]
    assert between["after"] == "006.001.point_b" and "family relationship" in between["text"]
