"""ESMA35-1872330276-2030 (reverse solicitation under MiCA), committed fixture.

New shapes against the first two ESMA documents: page numbers that start at 1 on the third PDF
page, bullets set as "●" and "•", chapter 6 printed without a dot, and an Annex table of
examples whose tree merges rows and mis-tags a row's continuation, so columns and rows both
come from text positions.
"""

import copy
import re
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative_pdf import _join_wrapped
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from sources.esma.scheme_2030 import ANNEX_TITLE
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA35-1872330276-2030.pdf"
DOC = DOCUMENTS["esma35-1872330276-2030"]


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def fires(found, *needles):
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def annex(data):
    art = next(a for a in data["articles"] if a["title"] == ANNEX_TITLE)
    return [p for p in art["paragraphs"] if re.search(r"\.r\d+$", p["id"])]


def test_paragraphs_chapters_and_the_dotless_chapter_six(built):
    data, _ = built
    assert [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]] == [
        str(n) for n in range(1, 41)]
    h = data["extraction"]["headings"]
    assert "6 Guidelines on the supervision practices to detect and prevent the circumvention of the " \
           "reverse solicitation exemption" in h
    assert "5.4 When is a crypto-asset or a crypto-asset service of the same type as another one (Guideline 4)" in h
    assert len(h) == 22


def test_bullets_in_both_glyphs_are_points(built):
    data, _ = built
    p = paragraphs(data)
    assert [b["label"] for b in p["p12"]["points"]][:2] == ["paragraph 12 bullet 1", "paragraph 12 bullet 2"]
    assert len(p["p12"]["points"]) == 15 and len(p["p32"]["points"]) == 6
    assert p["p12"]["points"][0]["text"] == "internet commercials,"
    assert "●" not in str(data["articles"]) and "•" not in str(data["articles"])


def test_the_annex_keeps_fifteen_examples_and_their_nested_blocks(built):
    data, body = built
    rows = annex(data)
    nested = [p for p in paragraphs(data).values() if re.search(r"\.r\d+\.u\d+$", p["id"])]
    assert [p["id"].split(".r")[-1] for p in nested] == ["1.u2", "1.u3", "12.u2"]
    assert [pt["key"] for p in nested for pt in p["points"]] == ["i", "ii", "iii", "iv"]
    assert len(rows) == 15 and body.exclusions["table_header_rows"] == 1
    assert [r["text"].split(" | ")[0] for r in rows] == (
        ["Guideline 1"] * 7 + ["Guideline 2"] * 3 + ["Guideline 3"] * 2 + ["Guideline 4"] * 3)
    assert all("Description" not in r["text"].split(" | ")[0] for r in rows)  # the heading row is excluded
    assert paragraphs(data)[next(a for a in data["articles"] if a["title"] == ANNEX_TITLE)["id"] + ".u1"]["text"] \
        .startswith("The examples of circumstances mentioned in the table")


def test_an_example_that_runs_onto_the_next_page_is_one_row(built):
    """Guideline 3's first example: its second paragraph is on the next page and the tree files it
    under the first cell. Same row, text in order, no "Guideline 3" cell inside the description."""
    data, _ = built
    row = annex(data)[10]
    term, _, text = row["text"].partition(" | ")
    assert term == "Guideline 3" and text.startswith("A third-country firm is contacted by an EU client")
    assert "Two days after the initial transaction" in text and "Guideline" not in text
    assert text.index("installs the third-country firm’s mobile application") < text.index("Two days after")


def test_a_wrapped_hyphen_and_a_spaced_dash_are_told_apart(built):
    data, _ = built
    texts = " ".join(r["text"] for r in annex(data))
    assert "crypto-asset. The EU client" in texts  # "crypto-" / "asset." wrapped at the hyphen
    assert "regulated or not - to display" in texts  # the author's dash, inside a line
    assert "regional- or country-specific" in texts  # a suspended hyphen keeps its space after it
    assert _join_wrapped(["a crypto -", "asset."]) == "a crypto-asset."
    assert _join_wrapped(["not - to", "go"]) == "not - to go"


def test_the_tree_is_wrong_for_this_table_and_the_rows_still_come_out(built):
    """The structure tree has fewer rows than the page shows: rows come from positions, and the
    columns of each from where the text starts, so a mis-tagged continuation lands in the description."""
    _, body = built
    assert body.table_problems == []
    assert [len(r.cells) for r in body.table_rows] == [2] * len(body.table_rows)


def test_two_examples_merged_by_a_looser_gap_rule_fail_the_declared_count(built):
    """The row gap is a layout field, so no patching: loosened, the gap rule runs examples together
    and the DECLARED per-table row counts are what fails, with their own message."""
    import dataclasses

    from common.narrative_pdf import extract_body

    data, _ = built
    assert DOC.layout.table_row_counts == (2, 3, 1, 1, 14)
    loose = dataclasses.replace(DOC.layout, row_gap_lines=3.0)
    body = extract_body(PDF, loose)
    counted = [p for p in body.table_problems if p.startswith("rows per table are")]
    assert counted and "(1, 2, 1, 1, 2), the layout declares (2, 3, 1, 1, 14)" in counted[0], body.table_problems
    out = check_guidance_document(body, data, DOC.scheme, loose, DOC.numbered_paragraphs)
    assert any(p.startswith("table: rows per table are") for p in out)


def test_a_wrong_declared_count_or_header_count_fails(built):
    import dataclasses

    from common.narrative_pdf import extract_body

    for field, value, message in [
        ("table_row_counts", (2, 3, 1, 1, 13), "the layout declares (2, 3, 1, 1, 13)"),
        ("table_header_row_count", 0, "1 table header rows found and dropped, the layout declares 0"),
        ("table_header_row_count", 2, "1 table header rows found and dropped, the layout declares 2"),
        ("table_row_counts", (), "must declare table_row_counts"),
    ]:
        body = extract_body(PDF, dataclasses.replace(DOC.layout, **{field: value}))
        assert any(message in p for p in body.table_problems), (field, body.table_problems)


def test_the_empty_first_column_rule_is_opt_in(built):
    """Without the opt-in, an example whose second paragraph sits in the description column alone
    stops the extraction (a row with an empty first cell), instead of being quietly folded into the row above."""
    import dataclasses

    from common.narrative_pdf import extract_body

    with pytest.raises(ValueError, match="a cell contains the cell separator"):
        extract_body(PDF, dataclasses.replace(DOC.layout, empty_first_column_continues=False))


def test_column_edges_belong_to_their_own_table(built):
    """Six tree tables, four of them with two columns: each learns its own left edges (or takes
    those of the table it continues), so a table is never read with another's."""
    from common.narrative_pdf import extract_body

    body = extract_body(PDF, DOC.layout)
    assert body.table_problems == []
    by_table = {}
    for r in body.table_rows:
        by_table.setdefault(r.table, []).append(r)
    assert [len(v) for _, v in sorted(by_table.items())] == [2, 3, 1, 1, 14]
    assert all(len(r.cells) == len(r.kinds) and all(c.strip() for c in r.cells) for r in body.table_rows)


def test_a_merged_annex_example_and_a_dropped_one_fail(fresh):
    data, body = fresh
    art = next(a for a in data["articles"] if a["title"] == ANNEX_TITLE)
    rows = [p for p in art["paragraphs"] if re.search(r"\.r\d+$", p["id"])]
    rows[0]["text"] += " | " + rows[1]["text"]
    art["paragraphs"].remove(rows[1])
    fires(problems(data, body), f"table row {rows[0]['id']}: served text is not its cells joined by ' | '",
          f"table row {rows[1]['id']} is in the body but not served")
    data2, _ = copy.deepcopy(built_data()), None
    art2 = next(a for a in data2["articles"] if a["title"] == ANNEX_TITLE)
    del art2["paragraphs"][5]
    fires(problems(data2, body), "is in the body but not served", "served markers differ from the source's")


def built_data():
    return build(PDF, DOC)[0]


def test_a_bullet_list_merged_into_its_paragraph_fails(fresh):
    data, body = fresh
    para = paragraphs(data)["p32"]
    para["text"] += " " + para["points"][0]["text"]
    del para["points"][0]
    fires(problems(data, body), "served markers differ from the source's")


def test_the_declared_column_heading_row_is_counted_not_served(built):
    import dataclasses

    from common.narrative_pdf import extract_body

    _, body = built
    undeclared = extract_body(PDF, dataclasses.replace(DOC.layout, table_headers=()))
    assert len(undeclared.table_rows) == len(body.table_rows) + 1
    assert "Guideline | Description" in undeclared.lines and "Guideline | Description" not in body.lines
    assert "table_header_rows" not in undeclared.exclusions and body.exclusions["table_header_rows"] == 1


def test_every_kept_spaced_dash_is_declared_and_the_list_is_gated(built):
    import dataclasses

    data, body = built
    assert DOC.scheme.keep_spaced_dashes == ("not - to",)
    for kept, message in [
        (("not - to", "not - to"), "declared but absent {'not - to': 1}"),
        (("or - to",), "undeclared {'not - to': 1}"),
    ]:
        scheme = dataclasses.replace(DOC.scheme, keep_spaced_dashes=kept)
        out = check_guidance_document(body, data, scheme, DOC.layout, DOC.numbered_paragraphs)
        assert any("spaced dashes in the body differ" in p and message in p for p in out), out


def test_the_two_hyphen_rules_belong_to_the_scheme_not_to_every_publisher():
    """Real text (ESMA's 1742 Opinion): "non-" at the end of a line, "MiCA" at the start of the next. With the
    rule on it is joined; with it off (every other scheme, EBA and the FCA's) it is left as printed. This
    document's own example, "non-" / "EU", is one line to pypdf 7."""
    import dataclasses

    from common.narrative import split
    from common.narrative_pdf import tidy
    from common.tests.guidance_support import built

    doc, _, body, _ = built("esma", "esma75-113276571-1742")
    assert doc.scheme.wrapped_hyphen_rules is True
    on = " ".join(p.text for a in split(body, doc.scheme).articles for p in a.paragraphs)
    off = " ".join(p.text for a in split(body, dataclasses.replace(doc.scheme, wrapped_hyphen_rules=False)).articles
                   for p in a.paragraphs)
    assert "to non-MiCA compli" in on and "to non- MiCA compli" in off
    assert tidy("the non- EU trading") == "the non- EU trading"  # default: untouched
    assert tidy("the non- EU trading", True) == "the non-EU trading"


class _Show:
    def __init__(self, ordinal, x, y, size=9.0):
        self.ordinal, self.x, self.y, self.size, self.blank = ordinal, x, y, size, False


def test_one_tables_column_edges_are_never_applied_to_another_with_as_many_columns():
    """Table 0 shows both columns, so its edges are learned (100 and 300). Table 1, on the next
    page, has two columns too but shows only text in the second, set at x=250. With edges keyed by
    column count it would be read with table 0's edges and land in column 0; it must stay in
    column 1, as the tree says, because it does not continue table 0 (a row of table 0 did not end
    on the page before)."""
    from common import narrative_pdf

    typography = (11.0, 8.0, 14.0)
    geo = {"ncols": {0: 2, 1: 2}, "kinds": {0: ["TD", "TD"], 1: ["TD", "TD"]}, "count": {}, "last": {}, "continues": True}
    accs: dict = {}
    page1 = {(0, 0, 0): [_Show(1, 100.0, 700.0)], (0, 0, 1): [_Show(2, 300.0, 700.0)]}
    narrative_pdf._rows_from_positions(1, page1, set(), typography, accs, geo)
    assert geo["xstarts"][0] == [100.0, 300.0]
    page3 = {(1, 0, 1): [_Show(3, 250.0, 700.0)]}  # page 2 had no table: not a continuation
    out, _, _ = narrative_pdf._rows_from_positions(3, page3, set(), typography, accs, geo)
    assert list(out) == [(1, 0, 1)] and 1 not in geo["xstarts"]


# --- the in-order comparison against a committed poppler reading, and a vocabulary check -------------------------------------------

SEQUENCE = FIX / "ESMA35-1872330276-2030.poppler-sequence.txt"
WORDS = FIX / "ESMA35-1872330276-2030.poppler-words.txt"


def wrapped_joined(tokens):
    """A word wrapped at its hyphen is one token in the reference (the script that writes it joins
    them), so the served words get the same join."""
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


def problems_vs_reference(data):
    """In order, nothing exempted: the annex table is read in row order by both sides. The one
    declared class is a paragraph number poppler prints beside a bullet list, which must reappear
    within common.moved_numbers.WINDOW words."""
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)),
                       set(), [], [], moved_numbers=True)


def test_a_moved_number_must_reappear_beside_where_it_went_missing(fresh):
    data, _ = fresh
    p33 = paragraphs(data)["p33"]
    assert p33["number"] == "33"
    p33["number"] = ""  # the number is lost: poppler's "33" has no partner
    found = problems_vs_reference(data)
    assert any("paragraph number 33 is missing" in x for x in found), found
    data2, _ = copy.deepcopy(built_data()), None
    paragraphs(data2)["p14"]["text"] += " 33"  # reappears, but a long way from where it went
    found = problems_vs_reference(data2)
    assert any("paragraph number 33" in x and "does not reappear" in x for x in found), found


def test_the_moved_number_window_is_pinned(built):
    """poppler prints paragraph 33's number about 80 words from where it sits (beside a bullet list):
    the default window of 100 covers it and a window of 70 does not."""
    data, _ = built
    assert DOC.layout.moved_number_window == 100
    tokens, reference = wrapped_joined(served_tokens(data)), SEQUENCE.read_text(encoding="utf-8").split()
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=100) == []
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=70)


