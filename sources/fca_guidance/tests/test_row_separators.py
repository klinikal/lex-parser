"""Issue #27: a question box ("Q5:" beside its question) is one sentence, not two table cells; a real table row keeps " | "."""

from sources.fca_guidance.extract import Line, Word, _row_order


def _line(x, y, text):
    return Line([Word(x, y, x + 8 * len(text), y + 10, w) for w in text.split()])


def _page(label):
    # three rows of two cells (so the page counts as one with a table); the first is the row under test
    rows = [(label, "Do you agree with our proposal?"), ("Fee", "£10"), ("Fee", "£20"), ("Fee", "£30")]
    return [_line(x, 20 * i, cell) for i, row in enumerate(rows) for x, cell in zip((0, 200), row)]


def test_question_labels_are_joined_by_a_space_and_a_real_row_is_not():
    for label in ("Q5:", "Question 3:", "CP25/15 Question 3:", "a."):
        out, reread = _row_order(_page(label))
        assert reread
        assert out[0].text == f"{label} Do you agree with our proposal?", label
        assert out[1].text == "Fee | £10"


def test_other_first_cells_keep_the_separator():
    out, _ = _row_order(_page("Distributor"))
    assert out[0].text == "Distributor | Do you agree with our proposal?"
