"""The table reader (`common/table_cells.py`, `common/pdf_tags.Table.columns`) on invented tables: no PDF, no poppler.

The licensed papers are checked cell by cell in test_table_cells_documents.py, which CI cannot run; these hold the same rules."""

from types import SimpleNamespace

import pytest

from common import table_cells
from common.pdf_ops import Show
from common.pdf_tags import Cell, Row, Table
from common.table_cells import CutTable, TaggedTables, _misplaced_rows, bands_outside, column_starts, reading_order

PAGE_HEIGHT = 800.0


def _word(text, x, base):
    return SimpleNamespace(text=text, x0=x, x1=x + 5 * len(text), y0=base - 8, y1=base + 2)


def _cut(rows, texts, after=(), number=None):
    """Cut a one-page table. `rows` is the tags: per row, (mcid, colspan) of each cell (a tuple of mcids for a cell tagged in pieces). `texts` is the page, in content order:
    (mcid, text, x, baseline from the top). `after` is the same for text no cell owns."""
    shows = [Show(i + 1, "Tj", text, x, PAGE_HEIGHT - base, 10.0, mcid, None, "F")
             for i, (mcid, text, x, base) in enumerate([*texts, *after])]
    reader = TaggedTables.__new__(TaggedTables)
    page = SimpleNamespace(get=lambda key, default=None: default, mediabox=SimpleNamespace(height=PAGE_HEIGHT, bottom=0.0))
    reader.reader = SimpleNamespace(pages=[page])
    reader.tables = [Table([Row([Cell("TD", [(0, k) for k in (m if isinstance(m, tuple) else (m,))], span) for m, span in row]) for row in rows])]
    words = [_word(w, x + 40 * i, base) for _, text, x, base in [*texts, *after] for i, w in enumerate(text.split())]
    original, table_cells.read_page = table_cells.read_page, lambda _: shows
    try:
        cut = reader.cut(0, words)
    finally:
        table_cells.read_page = original
    return [[" ".join(w.text for w in cell) for cell in cols] for t in cut for _, cols in t.rows], cut


def test_a_wrapped_cell_stays_whole_beside_its_neighbour():
    # line by line this reads "one left three right two left four right"
    rows, _ = _cut([[(1, 1), (2, 1)]], [(1, "one left", 50, 100), (1, "two left", 50, 112), (2, "three right", 300, 100), (2, "four right", 300, 112)])
    assert rows == [["one left two left", "three right four right"]]


def test_a_blank_cell_keeps_the_next_value_under_its_own_heading():
    rows, _ = _cut([[(1, 1), (2, 1), (3, 1)], [(4, 1), (5, 1), (6, 1)]],
                   [(1, "Cost", 50, 100), (2, "Before", 200, 100), (3, "After", 350, 100), (4, "Total", 50, 130), (6, "55", 380, 130)])
    assert rows == [["Cost", "Before", "After"], ["Total", "", "55"]]


def test_a_row_the_page_contradicts_is_placed_by_position():
    # the last row's label is tagged second, after an empty cell, and printed first
    rows, _ = _cut([[(1, 1), (2, 1)], [(3, 1), (4, 1)]],
                   [(1, "Who", 50, 100), (2, "What", 300, 100), (4, "Any", 50, 130), (9, "", 300, 130)])
    assert rows[1][0] == "Any"
    assert _misplaced_rows({0: [0, 1], 1: [0, 1]}, {(0, 0): 50, (0, 1): 300, (1, 1): 50}) == {1}
    assert _misplaced_rows({0: [0, 1], 1: [0, 1]}, {(0, 0): 50, (0, 1): 300, (1, 1): 320}) == set()


def test_paragraphs_tagged_as_more_of_the_last_cell_are_not_the_table():
    # Word tags the text after a table as more of its last cell: once other text has come between, it is the body's
    rows, _ = _cut([[(1, 1), ((2, 3), 1)]], [(1, "Left", 50, 100), (2, "Right", 300, 100)],
                   after=[(None, "Between", 50, 130), (3, "Later", 50, 160)])
    assert rows == [["Left", "Right"]]


@pytest.mark.parametrize("cols, starts, tail, data", [
    ([["a"], ["b"]], [50.0, 300.0], False, True),
    ([["a"]], [50.0], False, False),              # one column: a box
    ([["a"], []], [50.0, 300.0], True, False),    # the last row's words in one column: the paragraphs after a table
    ([["a"], []], [50.0, 300.0], False, True),
    ([["7.1"], ["b"]], [50.0, 300.0], False, False),  # a paragraph number in a cell: the text itself set in cells
])
def test_what_counts_as_a_data_table(cols, starts, tail, data):
    import re

    table = CutTable(starts, [(100.0, [[SimpleNamespace(text=t) for t in cell] for cell in cols])], tail=tail)
    assert table.is_data(re.compile(r"\d+\.\d+")) is data


@pytest.mark.parametrize("rows, columns", [
    ([[(1, 1), (1, 1)], [(1, 1), (1, 1)]], [[0, 1], [0, 1]]),
    ([[(2, 1)], [(1, 1), (1, 1)]], [[0], [0, 1]]),                     # a heading over both columns
    ([[(1, 2), (1, 1)], [(1, 1)]], [[0, 1], [1]]),                     # a label over two rows: the second row starts in column 1
    ([[(1, 1)], [(1, 1), (1, 1)]], None),                              # no full grid: only the page can say
])
def test_columns_from_the_tags(rows, columns):
    """`rows`: (colspan, rowspan) of each cell."""
    assert Table([Row([Cell("TD", [], c, r) for c, r in row]) for row in rows]).columns() == columns


def test_reading_order_is_by_printed_line_then_left_to_right():
    a, b, c, raised = _word("a", 50, 100), _word("b", 90, 100), _word("c", 50, 112), _word("2", 120, 97)
    assert [w.text for w in reading_order([(c, 112, 10), (b, 100, 10), (raised, 97, 6), (a, 100, 10)])] == ["a", "b", "2", "c"]


def test_column_starts_join_a_cell_set_a_little_off_its_column():
    assert column_starts([300, 50, 62, 310]) == [50, 300]


def test_the_strips_of_a_page_outside_its_tables():
    assert bands_outside([(300.0, 400.0), (100.0, 200.0)], 800.0) == [(0.0, 100.0), (200.0, 300.0), (400.0, 800.0)]
    assert bands_outside([(0.0, 800.0)], 800.0) == []
