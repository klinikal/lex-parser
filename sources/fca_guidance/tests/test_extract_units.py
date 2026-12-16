"""The geometric rules of extract.py on invented boxes (no PDF, no publisher text)."""


from sources.fca_guidance import extract as E


def line(text, x0, y0, h=21.0, w_each=40.0):
    words, x = [], x0
    for tok in text.split():
        words.append(E.Word(x, y0, x + w_each, y0 + h, tok))
        x += w_each + 4
    return E.Line(words)


def test_a_paragraph_number_is_joined_to_the_text_on_its_row_not_to_the_next_number():
    # poppler's order: both numbers, then both texts
    n1, n2 = line("1.3", 51, 100, w_each=20), line("1.4", 51, 160, w_each=20)
    t1, t2 = line("First text here", 93.5, 100), line("Second text here", 93.5, 160)
    out = E._attach_margin_markers([n1, n2, t1, t2])
    assert [ln.text for ln in out] == ["1.3 First text here", "1.4 Second text here"]


def test_a_marker_with_nothing_beside_it_is_left_alone_for_the_gate_to_see():
    out = E._attach_margin_markers([line("7.7", 51, 100, w_each=20), line("Elsewhere", 93.5, 300)])
    assert [ln.text for ln in out] == ["7.7", "Elsewhere"]


def test_a_bullet_joins_its_text_but_two_neighbouring_bullets_do_not_merge():
    out = E._attach_margin_markers([line("•", 93.5, 100, w_each=8), line("•", 93.5, 130, w_each=8),
                                    line("one", 107, 100), line("two", 107, 130)])
    assert [ln.text for ln in out] == ["• one", "• two"]


def test_a_table_is_read_by_row_and_its_cells_are_joined():
    # a label column and a value column, as poppler hands them over: all labels, then all values
    labels = [line("Row A", 60, 100), line("Row B", 60, 130), line("Row C", 60, 160)]
    values = [line("Yes", 300, 100), line("No", 300, 130), line("Yes", 300, 160)]
    out, tabular = E._row_order(labels + values)
    assert tabular
    assert [ln.text for ln in out] == ["Row A | Yes", "Row B | No", "Row C | Yes"]


def test_a_page_of_prose_is_returned_as_poppler_gave_it():
    lines = [line("first line", 93.5, 100), line("second line", 93.5, 130), line("third line", 93.5, 160)]
    out, tabular = E._row_order(lines)
    assert not tabular and out is lines


def test_headings_stay_out_of_the_row_join():
    h = line("A heading", 93.5, 70)
    h.heading_level = 4
    labels = [line("Row A", 60, 100), line("Row B", 60, 130), line("Row C", 60, 160)]
    values = [line("Yes", 300, 100), line("No", 300, 130), line("Yes", 300, 160)]
    out, tabular = E._row_order([h] + labels + values)
    assert tabular and out[0] is h and len(out) == 4


def test_a_tab_comes_out_of_poppler_as_a_bell_and_is_whitespace(monkeypatch):
    page = ('<page width="595.0" height="842.0"><flow><block><line xMin="1" yMin="1" xMax="2" yMax="2">'
            '<word xMin="1" yMin="1" xMax="2" yMax="2">1</word>'
            '<word xMin="3" yMin="1" xMax="4" yMax="2">\x07Introduction</word>'
            '<word xMin="5" yMin="1" xMax="6" yMax="2">\x07</word></line></block></flow></page>')
    monkeypatch.setattr(E, "_run", lambda cmd: page)
    (_, _, lines), = E.read_pages("x.pdf", 1, 1)
    assert [ln.text for ln in lines] == ["1 Introduction"]


LAYOUT = E.FcaLayout(first_page=1, last_page=1, header_patterns=(),
                     heading_sizes={(30, False): 1, (17, False): 4}, heading_colours=frozenset({"#701b45"}),
                     heading_colour_text={"#000000": r"Figure \d+ – .*"}, heading_exclude=(r"Q\d+:",))


def _heading(text, size=17, colour="#701b45", medium=True, italic=False):
    ln = line(text, 93.5, 100, w_each=20)
    runs = [E.Run(90, 500, ln.words[0].cy, medium, italic, size, colour)]
    return E._heading_level(ln, runs, LAYOUT)


def test_a_bold_purple_line_is_a_heading_of_its_size():
    assert _heading("Brexit") == 4


def test_what_is_set_in_the_heading_face_but_is_not_a_heading():
    assert _heading("Q1:") is None  # a question label
    assert _heading("4.67") is None  # a paragraph number
    assert _heading("•") is None
    assert _heading("Brexit", medium=False) is None  # not bold
    assert _heading("Emphasis", colour="#000000") is None  # black bold is emphasis...
    assert _heading("Figure 2 – CET1 capital", colour="#000000") == 4  # ...unless it is a figure title


def test_a_chapter_number_alone_is_a_level_one_heading_so_it_can_join_its_title():
    assert _heading("12", size=30) == 1
    assert _heading("4.67", size=30) is None  # only a bare number


# -- generalisations made for the Word-export template documents (landscape tables, field ids, split heading words)

def test_a_word_the_pdf_sets_in_two_runs_is_carried_by_both_and_a_gap_is_not():
    ln = line("anisms", 133, 100, w_each=60)  # one word, 133..193
    one = [E.Run(133, 193, ln.words[0].cy, True, False, 18, "#6f1b45")]
    assert E._runs_under(ln, one) == one
    first = E.Run(133, 160, ln.words[0].cy, True, False, 18, "#6f1b45")
    second = E.Run(160, 193, ln.words[0].cy, True, False, 18, "#6f1b45")
    assert E._runs_under(ln, [first, second]) == [first, second]  # side by side, covering it end to end
    assert E._runs_under(ln, [first, E.Run(170, 193, ln.words[0].cy, True, False, 18, "#6f1b45")]) is None  # a gap
    assert E._runs_under(ln, [first]) is None  # not covered


def _synthetic_pages(monkeypatch, height, footer_y, rows):
    """One page `height` pt high with a footer line at footer_y and `rows` as body lines."""
    foot = line("Footer text", 80, footer_y, h=9)
    page = (595.0 if height > 700 else 842.0, height, rows + [foot])
    monkeypatch.setattr(E, "read_pages", lambda *a, **k: [page])
    monkeypatch.setattr(E, "read_runs", lambda *a, **k: {})


def test_the_footer_band_follows_the_page_height(monkeypatch):
    lay = E.FcaLayout(first_page=1, last_page=1, header_patterns=(), has_running_head=False,
                      footer_patterns=(r"Footer text",), footnote_count=None)
    body_line = line("1.1 Some text here", 80, 300)
    # a portrait page: the footer sits low (y 810) and is removed and counted
    _synthetic_pages(monkeypatch, 841.9, 810, [body_line])
    assert E.extract_body("x.pdf", lay).furniture[1] == ["Footer text"]
    # a landscape page (595 pt): the same footer sits at y 585, and is found the same way
    _synthetic_pages(monkeypatch, 595.3, 585, [line("1.1 Some text here", 80, 300)])
    assert E.extract_body("x.pdf", lay).furniture[1] == ["Footer text"]


def test_a_table_row_that_opens_with_a_field_id_is_inert_only_where_declared(monkeypatch):
    cells = []
    for i, (fid, a, b) in enumerate((("1.01", "Reporting", "Required"), ("1.02", "Submission", "Required"),
                                     ("1.03", "Firm name", "Optional"))):
        y = 100 + 40 * i
        cells += [line(fid, 50, y), line(a, 150, y), line(b, 400, y)]
    for flag in (False, True):
        lay = E.FcaLayout(first_page=1, last_page=1, header_patterns=(), has_running_head=False,
                          footer_patterns=(r"Footer text",), footnote_count=None, row_ids_inert=flag)
        _synthetic_pages(monkeypatch, 841.9, 810, list(cells))
        body = E.extract_body("x.pdf", lay)
        assert body.table_pages == [1]
        assert [i in body.no_marker_lines for i, ln in enumerate(body.lines) if ln.startswith("1.0")] == [flag] * 3
