"""FCA guidance PDF -> the `NarrativeBody` common/narrative.py splits.

WHY NOT common/narrative_pdf.extract_body. That reads with pypdf, and FCA's
InDesign PDFs print every inter-word space as a glyph (id 0003) carrying
`/ActualText <0020>` that pypdf does not decode: whole lines come out as
"ThePSRs2017containconductofbusinessrules". Poppler honours ActualText, so it
reads the same PDF correctly. Two poppler tools are used, because neither
gives both things this needs:

  pdftotext -bbox-layout   every word with its box, in poppler's reading
                           order (a paragraph number is its own block, the
                           text follows). Spacing is right.
  pdftohtml -xml           every text run with its FONT (weight, size, colour).
                           Spacing is wrong (the same joined words) but the
                           font is what tells a sub-heading from a paragraph
                           that starts with the same words, since both sit at
                           the same indent. Joined to the words above by
                           position, never by text.

WHAT IS TAKEN OUT, ALL COUNTED in `NarrativeBody.exclusions` under the kinds
`check_guidance_document` already knows:

  header_lines       the running head ("The FCA's role under ..." + "Chapter N")
  page_number_lines  the page number at the foot
  footnote_lines     the footnote block at the foot of a page, recognised by its
                     type size (about 0.65 of body text), and
  footnote_markers   its superscript number inside the body, recognised by the
                     same size; each footnote's marker must be found exactly once

Headings are NOT removed; they are reported in `heading_levels` (line index ->
level) for the splitter. Consecutive lines of one heading are joined first, so
a wrapped title is one line.

Needs `pdftotext` and `pdftohtml` (poppler-utils) on PATH. They are a hard
requirement of this adapter, not an optional one: CI installs them.
"""

import collections
import html
import re
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from common.narrative_pdf import COMMON_SHORT_WORDS, NarrativeBody, repair_split_words
from common.table_cells import TaggedTables

SMALL = 0.72  # a word shorter than this fraction of the page's body height is footnote-sized
SAME_LINE = 0.6  # fraction of a line's height two lines must overlap vertically to be one row


class PopplerMissing(RuntimeError):
    pass


DESCRIPTION_MAX = 200


@dataclass(frozen=True)
class Figure:
    """A diagram the document does not reproduce, declared (see `FcaLayout.figures`).

    The words of the diagram's text layer inside `area` are left out of the served text, counted (`figure_lines`) and
    recorded as removed text; the paragraph that holds the caption (or, with no caption, the words of `anchor`) gains a
    `figures` entry carrying `description`, which is OUR plain reading of the page image and never part of `text`."""
    page: int  # 1-based PDF page the diagram is on
    # In our own words, at most DESCRIPTION_MAX characters: what kind of diagram it is and what it relates. Not its labels,
    # dates or box text, which are the FCA's and stay out of this public repo; the entry points to the page.
    description: str
    caption: str | None = None  # the caption as printed, or None for a diagram with none; reported in the entry
    # Where the paragraph that holds the figure is found: the caption, which stays in the served text, unless `anchor` (a run
    # of words of that paragraph, unique in the body) is given. A diagram with no caption in the text layer needs an anchor.
    anchor: str | None = None
    # (x0, y0, x1, y1) in pt: a word whose centre is inside is the diagram's. None: no text is left out (the boxes are
    # whole sentences of guidance and are served), the entry only says the diagram itself is not reproduced.
    area: tuple[float, float, float, float] | None = None
    lines: int = 0  # how many printed lines of the page have a word inside `area`, read off the page by a person

    def __post_init__(self):
        if self.caption is None and self.anchor is None:
            raise ValueError(f"figure on p{self.page}: declare a caption or an anchor to find its paragraph by")
        if len(self.description) > DESCRIPTION_MAX:
            raise ValueError(f"figure on p{self.page}: the description is {len(self.description)} characters, at most {DESCRIPTION_MAX}")
        if self.area is None and self.lines:
            raise ValueError(f"figure on p{self.page}: lines declared but no area")


@dataclass(frozen=True)
class FcaLayout:
    first_page: int  # 1-based, inclusive
    last_page: int
    # Full-line regexes, at least one of which must match a line of EVERY page's running head (the
    # title). The head itself is removed by position: every line above `header_band` is the head,
    # whatever its label says ("Preface", "Chapter 7", "Annex 1", a part title).
    header_patterns: tuple[str, ...]
    footnote_first: int | None = 1
    footnote_count: int | None = None
    # heading detection: (font-size in pdftohtml px, italic) -> level. A line is
    # a heading when every word on it is set in a Medium (bold) face, at one of
    # these sizes, with the heading colours. A key may carry the colour as a third item ((21, False, "#d6828a")),
    # which then wins over the same size and style in any other colour.
    heading_sizes: dict = field(default_factory=dict)
    heading_colours: frozenset = frozenset()
    # Colours that make a heading ONLY when the line's text matches the regex
    # (black bold is also used for emphasis, so a bare colour is not enough). A key may also be (colour, italic).
    heading_colour_text: dict = field(default_factory=dict)
    # Bold lines that are labels, not headings ("Q1:" before each question).
    heading_exclude: tuple = ()
    # Footnote/page-number geometry (pt)
    # Read by check_guidance_document: this adapter uses the text rules, not tagged furniture
    positional_footnotes: bool = False
    # Diagrams the document does not reproduce (`Figure`): their text is left out, counted under `figure_lines` and
    # recorded as removed text, and the paragraph holding the caption says so in a `figures` key.
    figures: tuple = ()
    # False for a document with no running head (a consultation paper prints only a page number)
    has_running_head: bool = True
    header_band: float = 50.0
    # A footer is a block of lines at the foot that carries no page number
    # (the Handbook's printed sourcebooks): matched in the band below
    # `footer_band`, removed, and counted once per page under `page_number_lines`.
    footer_patterns: tuple = ()
    # measured for an A4 portrait page; a page of another height (a landscape A4 table page is 595pt) is shifted by the
    # difference, as `page_number_band` is
    footer_band: float = 790.0
    # Decoration (chapter-title pages: rows of dots, "CHAPTER", the title again
    # sideways): lines matching these regexes, or left of nothing and right of
    # `decoration_x_min`, removed and counted under `decoration_lines`.
    decoration_patterns: tuple = ()
    decoration_x_min: float | None = None
    # Opt-in: with `decoration_x_min`, only lines LEFT of this x are decoration (a pull quote set in from the margin,
    # on a page whose number is set at the right edge). Off by default.
    decoration_x_max: float | None = None
    # Decoration is removed ONLY on these pages (a chapter-title page), and the
    # exact number of lines removed over all of them is declared and asserted
    # by the gate (`decoration_lines`): a "." or "CHAPTER" line anywhere else is body.
    decoration_pages: tuple = ()
    decoration_count: int | None = None
    # Face of bold text when the PDF names it plainly ("Arial" vs regular "ArialMT")
    bold_families: frozenset = frozenset()
    # Bold read from pdftohtml's own <b> markup. For a PDF whose bold face is subset under the regular
    # face's family name (Word's "BCDEEE+Verdana" and "BCDFEE+Verdana-Bold" both read as "Verdana"), so
    # neither the family name nor `bold_families` can tell them apart. Off by default: opted into per
    # document, so no other document's headings are read any differently.
    bold_markup: bool = False
    # Likewise for italics: read from pdftohtml's own <i> markup, for a PDF whose italic face is subset under the
    # regular face's family name. Off by default.
    italic_markup: bool = False
    # (size, italic) pairs at which a heading is set in the REGULAR weight (an underlined section title). Off
    # by default, so a heading is bold unless a layout declares a size that is not; the colour and size
    # still have to match, so regular body text never reads as one.
    regular_heading_sizes: frozenset = frozenset()
    # Re-read table pages by row? Off where tables are lists in columns
    # (the FCG's good/poor-practice tables): column order keeps each item whole.
    row_order: bool = True
    # On a page re-read by row, a row that opens with a number-shaped cell ("1.01 Reporting | N/A | Required | ...": the
    # field id of a reporting-template table) is a table row, not a numbered paragraph; so is an id alone on its line (a
    # cell set apart from the rest of its multi-line row). Off by default.
    row_ids_inert: bool = False
    # Pages read in poppler's own block order, cell by cell, instead of by printed row: a table whose cells are
    # several lines tall and vertically centred (a diagram table), where a row read splices one cell's lines
    # into the middle of another's sentence. Declared per page; empty by default.
    block_order_pages: tuple = ()
    # Opt-in, per page: a table read CELL by cell. Poppler's blocks are the cells' paragraphs; the table's first column
    # gives the rows (each of its blocks opens one, down to the next), every other block goes to the row it starts in, and
    # a row is served "whole cell | whole cell" with each cell's lines in order, so a cell's sentence is never cut by its
    # neighbour's. Rows read by printed line ("row_order") splice a cell that wraps over several lines with the next cell's.
    # The table is the run of rows with two or more cells, down to a line left of its first column (a paragraph number) or
    # a heading. Empty by default.
    cell_order_pages: tuple = ()
    # Opt-in, per document: every page with a tagged data table is read by cell, from the PDF's own table tags (see
    # `common.table_cells`), as `cell_order_pages` are; a table that is layout (a box, paragraphs set in cells) is left to the
    # page's own reading. `cell_order_pages` then only has to list the pages that have no table tags (a diagram of boxes).
    read_tagged_tables: bool = False
    # Opt-in, {page: y (pt)}: on that page the table ends above this line (a box under it, an "Example" panel, is not a cell).
    cell_order_stop: dict = field(default_factory=dict)
    # Pages whose lines are put in position order (top to bottom, left to right in a row) because poppler's block
    # order attaches a side-by-side box's text to the wrong paragraph. Declared per page; empty by default.
    y_order_pages: tuple = ()
    # Record the lines that start a block back at the paragraph's own indent after a list of bullets (a closing
    # paragraph), counted in the extraction block as `closing_blocks`; the scheme's `closing_blocks` reads them.
    block_starts: bool = False
    # Opt-in, with `block_starts`: ALSO record the first line of a paragraph of running text set apart from the one above
    # by more than a line and a third of space, or, at the top of a page, below a line that ends a sentence. For a document with unnumbered paragraphs only (a letter). Off by default.
    blank_line_blocks: bool = False
    # Opt-in, with `block_starts`: in a list that directly follows a heading (no lead-in paragraph), every bullet starts a
    # block of its own, so each item is its own unit; a list that follows a lead-in stays one unit with it, and so does a
    # sub-list whose lead-in is a bullet ending in a colon. Off by default.
    bullet_blocks: bool = False
    # Opt-in, with `blank_line_blocks`: a line right after one that fully matches one of these patterns continues that
    # line's block (a signatory's job title under the name), however far apart they are printed.
    block_join_after: tuple = ()
    # Opt-in: {page: x (pt)}. A side panel (a coloured statistic box) is read whole after the page's text: the lines at
    # or right of this x are moved to the end of the page, in position order, and open a block of their own; the rest of
    # the page is read in position order. Each such page is also declared in `block_order_pages` (it no longer reads in
    # poppler's -layout order, which interleaves the panel's lines with the text's).
    panel_x_min: dict = field(default_factory=dict)
    # What a margin marker looks like beyond the default paragraph/bullet forms
    marker_pattern: str = ""
    # Words that are a bullet drawn in a symbol font (a private-use glyph such as U+F0B7) and are read as "•". Empty by default.
    bullet_glyphs: tuple = ()
    # Words whose joined letters ("fi", "ff") the PDF prints but does not map to text, so every engine reads U+FFFD: the
    # word as read -> the word as printed, read off the page image by a person. Empty by default.
    unmapped_words: dict = field(default_factory=dict)
    # Column-header lines that open a table of lists read DOWN each column
    # ("Examples of good practice", "Examples of poor practice"). Poppler
    # interleaves the columns line by line; the lines under each header are
    # re-read column by column, headers kept as the label of their column.
    column_headers: tuple = ()
    # Opt-in, with `column_headers`: the number of column headings a box repeats at the top of the page it runs over (the
    # box goes on there, it is not a new list). They are dropped, counted and asserted by the gate; the box is read as one.
    repeated_box_headers: int | None = None
    # measured from the foot of an A4 portrait page; a landscape page (595 pt high) has the same margin from its foot
    page_number_band: float = 800.0
    # Opt-in: a page number is only a lone-digit line at or right of this x (pt), for a page number set right-aligned
    # among footnotes that are lone digits too (a letter whose numbers sit at 770-796 pt, level with its footnotes).
    page_number_x_min: float | None = None
    # Opt-in: the share of the body height below which a word is footnote-sized (default SMALL), for a document whose
    # footnote text is only a little smaller than its body.
    small_ratio: float | None = None
    footnote_zone_y: float = 700.0  # a footnote block starts below this y (pt)
    # A marker set in the same small type as the punctuation after it ("UK" + "38." in a Word export, where the full
    # stop is part of the superscript run). Off by default: the marker must then be a word of its own, digits only.
    # On, a small "38." is the marker 38 and its full stop, which stays in the text, joined to the word before it.
    footnote_marker_punct: bool = False
    list_marker_max_x: float = 125.0  # a list marker or paragraph number is left of this x (pt)
    footnote_number_x: float = 100.0  # a footnote's number sits left of this x
    # satisfied by the cached PDF's known split-word problems, if any
    word_repairs: frozenset = frozenset()
    not_splits: frozenset = frozenset()


@dataclass
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def height(self):
        return self.y1 - self.y0

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2


@dataclass
class Line:
    words: list
    heading_level: int | None = None
    block: int = -1  # poppler's own text block on the page (a table cell's paragraph is one block), -1 if not read from one

    @property
    def text(self):
        return " ".join(w.text for w in self.words)

    @property
    def y0(self):
        return min(w.y0 for w in self.words)

    @property
    def y1(self):
        return max(w.y1 for w in self.words)

    @property
    def x0(self):
        return min(w.x0 for w in self.words)


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8").stdout
    except FileNotFoundError as error:
        raise PopplerMissing(f"{cmd[0]} not found: install poppler-utils") from error


_PAGE = re.compile(r"<page width=\"([\d.]+)\" height=\"([\d.]+)\">(.*?)</page>", re.S)
_BLOCK = re.compile(r"<block\b[^>]*>(.*?)</block>", re.S)
_LINE = re.compile(r"<line [^>]*>(.*?)</line>", re.S)
_SPACE = re.compile(r"[\s\x07]+")
_WORD = re.compile(r"<word xMin=\"([\d.]+)\" yMin=\"([\d.]+)\" xMax=\"([\d.]+)\" yMax=\"([\d.]+)\">(.*?)</word>", re.S)


def read_pages(pdf_path, first: int, last: int) -> list[tuple[float, float, list[Line]]]:
    """[(width, height, lines)] per page, lines in poppler's reading order."""
    out = _run(["pdftotext", "-bbox-layout", "-f", str(first), "-l", str(last), str(pdf_path), "-"])
    pages = []
    for pm in _PAGE.finditer(out):
        lines = []
        for bi, bm in enumerate(_BLOCK.finditer(pm.group(3))):
            for lm in _LINE.finditer(bm.group(1)):
                # A tab in the source (the gap after a chapter number or a list
                # marker) comes out of poppler as U+0007, glued to the next word:
                # it is whitespace. A word that is nothing else is not a word.
                words = [Word(float(a), float(b), float(c), float(d), tok)
                         for a, b, c, d, t in _WORD.findall(lm.group(1))
                         for tok in _SPACE.split(html.unescape(t)) if tok]
                if words:
                    lines.append(Line(words, block=bi))
        pages.append((float(pm.group(1)), float(pm.group(2)), lines))
    if len(pages) != last - first + 1:
        raise ValueError(f"pdftotext returned {len(pages)} pages for {first}-{last}")
    return pages


_FONT = re.compile(r'<fontspec id="(\d+)" size="(\d+)" family="([^"]+)" color="([^"]+)"')
_XPAGE = re.compile(r'<page number="(\d+)"[^>]*height="(\d+)"[^>]*width="(\d+)">(.*?)</page>', re.S)
_RUN = re.compile(r'<text top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(<b>)?(<i>)?')


@dataclass
class Run:
    x0: float
    x1: float
    cy: float  # pt
    medium: bool
    italic: bool
    size: int
    colour: str


def read_runs(pdf_path, first: int, last: int, bold_families=frozenset(), bold_markup=False, italic_markup=False) -> dict[int, list[Run]]:
    """Text runs with their face, in PDF points, keyed by page number."""
    out = _run(["pdftohtml", "-xml", "-i", "-f", str(first), "-l", str(last), "-stdout", str(pdf_path)])
    fonts = {m.group(1): (int(m.group(2)), m.group(3).split("+")[-1], m.group(4)) for m in _FONT.finditer(out)}
    pages: dict[int, list[Run]] = {}
    for pm in _XPAGE.finditer(out):
        pno, h_px, w_px = int(pm.group(1)), int(pm.group(2)), int(pm.group(3))
        scale = max(h_px, w_px) / 841.89  # A4, portrait or landscape: the long side is 841.89 pt
        runs = []
        for m in _RUN.finditer(pm.group(4)):
            top, left, width, height, fid = (int(g) for g in m.groups()[:5])
            size, family, colour = fonts[str(fid)]
            runs.append(Run(left / scale, (left + width) / scale, (top + height / 2) / scale,
                            "Medium" in family or "Bold" in family or family in bold_families
                            or (bold_markup and m.group(6) is not None),
                            "Italic" in family or (italic_markup and m.group(7) is not None), size, colour))
        pages[pno] = runs
    return pages


def _row_group(words: list[Word]) -> list[list[Word]]:
    """Group words that sit on one printed row (poppler splits a row into
    blocks: a paragraph number, then the text)."""
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        for row in rows:
            ref = row[0]
            overlap = min(ref.y1, w.y1) - max(ref.y0, w.y0)
            if overlap >= SAME_LINE * min(ref.height, w.height):
                row.append(w)
                break
        else:
            rows.append([w])
    return rows


def _body_height(lines: list[Line]) -> float:
    heights = [round(w.height, 1) for ln in lines for w in ln.words if len(w.text) >= 3 and w.text.isalpha()]
    return statistics.mode(heights) if heights else 0.0


@dataclass
class FcaBody(NarrativeBody):
    """A NarrativeBody that also says which lines are headings (typography)."""
    heading_levels: dict = field(default_factory=dict)  # line index -> level
    # lines that open like a marker but sit in a table cell or figure (too far
    # right to be a list marker): text, never a marker
    no_marker_lines: frozenset = frozenset()
    footnote_pages: dict = field(default_factory=dict)  # footnote number -> PDF page
    table_pages: list = field(default_factory=list)  # pages re-read by row (they hold tables)
    # page -> [(top, bottom, the body lines that are its rows)] of each tagged data table read by cell on it
    cell_tables: dict = field(default_factory=dict)
    furniture: dict = field(default_factory=dict)  # PDF page -> the header and page-number lines removed from it
    pages: list = field(default_factory=list)  # page number of each line
    figure_text: dict = field(default_factory=dict)  # PDF page -> the words of declared figures left out of it


_MARKER_LIKE = re.compile(r"(\d+\.\d+[A-Z]?|[•–\-]|\(?[a-z]\)|[a-z]\.|[ivx]+\.|\d+\.?)")


def _is_small(word: Word, body_h: float, ratio: float = SMALL) -> bool:
    return body_h > 0 and word.height < ratio * body_h


def _runs_under(line: Line, runs: list[Run]) -> list[Run] | None:
    """The runs that carry this line's words; None if any word has no run."""
    found = []
    for w in line.words:
        hit = next((r for r in runs if r.x0 - 2 <= w.x0 and w.x1 <= r.x1 + 2 and abs(r.cy - w.cy) < 5), None)
        if hit is None:
            # a word the PDF sets in two runs ("Mech" + "anisms", a kerning cut in a heading): carried by those runs
            # together if, side by side on the row, they cover it end to end
            part = sorted((r for r in runs if abs(r.cy - w.cy) < 5 and r.x1 > w.x0 and r.x0 < w.x1), key=lambda r: r.x0)
            if len(part) < 2 or part[0].x0 - 2 > w.x0 or w.x1 > part[-1].x1 + 2 \
                    or any(b.x0 - a.x1 > 2 for a, b in zip(part, part[1:])):
                return None
            found.extend(part)
            continue
        found.append(hit)
    return found


def _heading_level(line: Line, runs: list[Run], layout: FcaLayout) -> int | None:
    under = _runs_under(line, runs)
    def by_text(r):
        # a colour alone, or (colour, italic): the same words are a heading in italic and a bold lead-in upright
        rx = layout.heading_colour_text.get((r.colour, r.italic), layout.heading_colour_text.get(r.colour))
        return rx is not None and re.fullmatch(rx, line.text)

    if not under or not all((r.medium or (r.size, r.italic) in layout.regular_heading_sizes) and (
            r.colour in layout.heading_colours or by_text(r))
            for r in under):
        return None
    if any(re.fullmatch(x, line.text) for x in layout.heading_exclude):
        return None
    levels = {layout.heading_sizes.get((r.size, r.italic, r.colour), layout.heading_sizes.get((r.size, r.italic)))
              for r in under}
    if len(levels) != 1 or None in levels:
        return None
    level = levels.pop()
    # "4.67", "•", "(a)" are set in the heading face too. Only the outermost
    # level may be a bare number: a chapter's number is its own line, and is
    # joined to the title that follows.
    if _MARKER_LIKE.fullmatch(line.text) and not (level == 1 and line.text.isdigit()):
        return None
    return level


# A box that labels a question ("Q5:", "Question 3:", "CP25/15 Question 3:") or a lettered item ("a."):
# the label and the text beside it are one sentence, not two cells of a table.
_QUESTION_LABEL = re.compile(r"(?:CP\d+/\d+\s+)?(?:Q|Question)\s*\d+\s*:|[a-z]\.")

ROW_TOLERANCE = 4.0  # pt: two lines whose centres are this close are one printed row
CELL_GAP = 20.0  # pt: lines on one row closer than this are one cell, not two


def _row_order(lines: list[Line]) -> tuple[list[Line], bool]:
    """Read a page that has tables by ROW, not by column.

    Poppler reads a table column by column: every "Yes"/"No" of a matrix,
    after every row label, so a value is detached from the row it answers.
    On a page where at least three printed rows hold two or more separate
    cells, the non-heading lines are re-read top to bottom, left to right,
    and the cells of one row are joined by " | " (the convention sources/uk
    uses for schedule tables), except a question label and its box, which read as one sentence. Pages without such rows are returned as given.
    Returns (lines, whether the page was re-read)."""
    plain = [ln for ln in lines if not ln.heading_level]
    rows: list[list[Line]] = []
    for ln in sorted(plain, key=lambda l: ((l.y0 + l.y1) / 2, l.x0)):
        cy = (ln.y0 + ln.y1) / 2
        if rows and abs((rows[-1][0].y0 + rows[-1][0].y1) / 2 - cy) < ROW_TOLERANCE:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    cells = sum(1 for r in rows if len({round(l.x0 / CELL_GAP) for l in r}) >= 2)
    if cells < 3:
        return lines, False
    out: list[tuple[float, Line]] = []
    for r in rows:
        r.sort(key=lambda l: l.x0)
        words: list[Word] = []
        for i, l in enumerate(r):
            if i and not (i == 1 and _QUESTION_LABEL.fullmatch(r[0].text)):
                words.append(Word(l.words[0].x0, l.y0, l.words[0].x0, l.y1, "|"))
            words.extend(l.words)
        row = Line(words)
        out.append(((row.y0 + row.y1) / 2, row))
    out.extend(((ln.y0 + ln.y1) / 2, ln) for ln in lines if ln.heading_level)
    return [ln for _, ln in sorted(out, key=lambda t: t[0])], True


def _cell_order_tagged(lines: list[Line], tagged: TaggedTables, page_index: int, stop: float | None = None) -> tuple[list[Line], bool]:
    """Read the tagged tables of a page by cell (see `FcaLayout.read_tagged_tables`): each word is the cell the PDF's own tags
    give it (`common.table_cells`), a row is served "whole cell | whole cell". (lines, whether a table was read.)"""
    plain = [ln for ln in lines if not ln.heading_level and ln.block >= 0]
    tables = [t for t in tagged.cut(page_index, [w for ln in plain for w in ln.words], stop) if t.is_data()]
    if not tables:
        return lines, False
    taken = set().union(*(t.words for t in tables))
    rest: list[Line] = []
    for ln in lines:
        kept = [w for w in ln.words if id(w) not in taken]
        if kept:
            ln.words = kept
            rest.append(ln)
    for table in tables:
        out_rows: list[Line] = []
        for top_y, cols in table.rows:
            words: list[Word] = []
            for c, cell in enumerate(cols):
                if c:
                    words.append(Word(table.starts[c], top_y, table.starts[c], top_y + 1, "|"))
                words.extend(cell)
            out_rows.append(Line(words))
        cells = [w for _, cols in table.rows for cell in cols for w in cell]
        box = (min(w.y0 for w in cells), max(w.y1 for w in cells), [])
        for ln in out_rows:
            ln.table = box
        top = min(top_y for top_y, _ in table.rows)
        rest = [ln for ln in rest if ln.y0 < top] + out_rows + [ln for ln in rest if ln.y0 >= top]
    return rest, True


def _cell_order(lines: list[Line], marker_rx=None, stop: float | None = None) -> tuple[list[Line], bool]:
    """Read the table of a page that has no table tags by cell, from poppler's blocks and the page's geometry (see
    `FcaLayout.cell_order_pages`). Returns (lines, whether a table was read)."""
    plain = [ln for ln in lines if not ln.heading_level and ln.block >= 0]
    rows: list[list[Line]] = []
    for ln in sorted(plain, key=lambda l: ((l.y0 + l.y1) / 2, l.x0)):
        cy = (ln.y0 + ln.y1) / 2
        if rows and abs((rows[-1][0].y0 + rows[-1][0].y1) / 2 - cy) < ROW_TOLERANCE:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    # a paragraph's margin number, or a bullet, beside its text is two cells to the eye and not a table row: a row of
    # exactly a lone marker and one block set right after it
    marker_rx = marker_rx or _MARGIN_MARKER

    def margin_row(r):
        if len(r) != 2:
            return False
        a, b = sorted(r, key=lambda l: l.x0)
        return (bool(marker_rx.fullmatch(a.text)) or a.text in _LIST_MARKER) and 0 < b.x0 - max(w.x1 for w in a.words) < 60
    multi = [r for r in rows if len({round(l.x0 / CELL_GAP) for l in r}) >= 2 and not margin_row(r)]
    if len(multi) < 2:
        return lines, False
    # the table opens at the first block that has a line on a multi-cell row, whole: a header cell that wraps over two
    # lines has its first line above the row the other cells sit on
    in_rows = {l.block for r in multi for l in r}
    top = min(l.y0 for l in plain if l.block in in_rows) - 1
    col0 = min(l.x0 for r in multi for l in r)
    # the tail of a row that began on the page before sits above the first label, in the later columns only: walk up
    # from the table's top over lines set in from the first column that follow on from each other
    edge = top
    for ln in sorted((l for l in plain if l.y0 < top and l.x0 >= col0 + 20), key=lambda l: -l.y0):
        if edge - ln.y1 > 50:
            break
        edge = min(edge, ln.y0 - 1)
    top = edge
    bottom = stop if stop is not None else 1e9
    for ln in sorted(lines, key=lambda l: l.y0):
        if ln.y0 > top and (ln.heading_level or ln.x0 < col0 - 3):
            bottom = min(bottom, ln.y0 - 1)
            break
    table = [ln for ln in plain if ln.y0 >= top and ln.y0 < bottom and ln.x0 >= col0 - 3]
    blocks: dict[int, list[Line]] = {}
    for ln in table:
        blocks.setdefault(ln.block, []).append(ln)
    # columns: blocks that share a left edge (left-aligned cells, or one indented by up to 20pt as a list in a cell is) or a
    # centre line (centred cells, within 8pt) are one column
    ids = list(blocks)
    box = {i: (min(l.x0 for l in blocks[i]), (min(l.x0 for l in blocks[i]) + max(w.x1 for l in blocks[i] for w in l.words)) / 2,
               max(w.x1 for l in blocks[i] for w in l.words) - min(l.x0 for l in blocks[i]),
               min(l.y0 for l in blocks[i]), max(l.y1 for l in blocks[i])) for i in ids}
    parent = {i: i for i in ids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in ids:
        for j in ids:
            if i >= j:
                continue
            bi, bj = box[i], box[j]
            above_below = bi[4] <= bj[3] + 1 or bj[4] <= bi[3] + 1  # no vertical overlap: stacked in one cell
            marker_pair = min(bi[2], bj[2]) < 12  # a list marker ("–", "o") block beside its text
            if (abs(bi[0] - bj[0]) <= 8 or abs(bi[1] - bj[1]) <= 8
                    # a block set in by up to 20pt from another's left edge: the indent of a list inside a cell
                    or (abs(bi[0] - bj[0]) <= 20 and (above_below or marker_pair))):
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in ids:
        groups.setdefault(find(i), []).append(i)
    ordered = sorted(groups.values(), key=lambda g: min(box[i][0] for i in g))
    starts = [min(box[i][0] for i in g) for g in ordered]
    col_index = {i: k for k, g in enumerate(ordered) for i in g}

    def col_of(b):
        return col_index[b[0].block]
    cells = {bid: (col_of(b), min(l.y0 for l in b), sorted(b, key=lambda l: l.y0)) for bid, b in blocks.items()}
    # a row opens at a label block when another column has a block starting between the previous row's top and this label
    # (the row's own cells begin: level with the label, or a little above a label centred on its cell), or after a clear
    # gap. A label poppler cut into two blocks has no cell starting between them and no gap above the second: one cell.
    other_tops = [y for c, y, _ in cells.values() if c]
    row_tops: list[float] = []
    last_bottom = None
    for c, y, ls in sorted(cells.values(), key=lambda t: t[1]):
        if c:
            continue
        if last_bottom is None or y - last_bottom >= 6 or any(row_tops[-1] + 3 < t <= y + 3 for t in other_tops):
            row_tops.append(y)
        last_bottom = max(l.y1 for l in ls)
    if len(starts) < 2 or not row_tops:
        return lines, False
    # column heads above the first row label; a head that runs down level with the label (a two-line head over a label
    # centred in the same row) is that row's own cell
    first_top = row_tops[0]
    header = [t for t in cells.values() if t[1] < first_top - 3 and max(l.y1 for l in t[2]) <= first_top + 1]
    if header:
        row_tops = [min(t[1] for t in header)] + row_tops
    grid: dict[int, dict[int, list]] = {i: {} for i in range(len(row_tops))}
    for c, y, ls in sorted(cells.values(), key=lambda t: (t[1], t[0])):
        k = max((i for i, t in enumerate(row_tops) if t - 3 <= y), default=0)
        grid[k].setdefault(c, []).append(ls)  # one entry per block: a cell's paragraphs
    row_list = [(row_tops[k], grid[k]) for k in range(len(row_tops))]
    # a page that opens with the tail of a row of the page before has the table's header repeated above it: the header
    # (every cell one line) is a row, and the lower blocks of its columns are that row's tail, not more header
    first = row_list[0][1]
    # (the tail may sit in the header cell's own poppler block, set in from the header's left edge)
    for c, bl in list(first.items()):
        if c and len(bl[0]) > 1 and bl[0][1].x0 > bl[0][0].x0 + 8 and all(len(b[0]) == 1 for b in first.values()
                                                                          if b is not bl):
            first[c] = [bl[0][:1], bl[0][1:]] + bl[1:]
    if 0 in first and all(len(bl[0]) == 1 for bl in first.values()) and any(len(bl) > 1 for bl in first.values()):
        tail = {c: bl[1:] for c, bl in first.items() if len(bl) > 1}
        row_list[0] = (row_list[0][0], {c: bl[:1] for c, bl in first.items()})
        row_list.insert(1, (min(bl[1][0].y0 for bl in first.values() if len(bl) > 1), tail))
    out_rows: list[Line] = []
    for top_y, cols in row_list:
        words: list[Word] = []
        for c in range(len(starts)):
            if c:
                x = starts[c]
                words.append(Word(x, top_y, x, top_y + 1, "|"))
            for bl in cols.get(c, []):
                for ln in bl:
                    words.extend(ln.words)
        out_rows.append(Line(words))
    taken = {id(ln) for ln in table}
    before = [ln for ln in lines if id(ln) not in taken and ln.y0 < top]
    after = [ln for ln in lines if id(ln) not in taken and ln.y0 >= top]
    return before + out_rows + after, True


_MARGIN_MARKER = re.compile(r"\d{1,2}\.\d{1,3}[A-Z]?|[•–]|\([a-z]\)|[a-z]\.|[ivx]+\.")


def _attach_margin_markers(lines: list[Line], marker_rx=_MARGIN_MARKER) -> list[Line]:
    """Poppler prints a paragraph's number as a block of its own, and puts
    the numbers of neighbouring paragraphs together before their texts
    ("1.3", "1.4", then both texts). A marker is therefore joined to the
    nearest line to its right on the same printed row; a marker with no such
    line is left alone (and will fail the gate rather than be dropped)."""
    out = list(lines)
    for ln in lines:
        if not marker_rx.fullmatch(ln.text):
            continue
        right = max(w.x1 for w in ln.words)
        cy = ln.words[0].cy
        targets = [t for t in out if t is not ln and t.x0 > right - 1
                   and abs(t.words[0].cy - cy) < 4 and t.x0 - right < 100
                   and not marker_rx.fullmatch(t.text)]
        if not targets:
            continue
        target = min(targets, key=lambda t: t.x0)
        target.words = ln.words + target.words
        out.remove(ln)
    return out


def _by_position(lines: list[Line]) -> list[Line]:
    """Top to bottom, and left to right within a printed row: for a page where poppler's block order puts a
    box's text after the paragraph that follows it (a lone "Question 12:" label and its text, which sit side by
    side, come out after the next paragraph's first lines). Lines whose centres are within 4pt are one row."""
    ordered = sorted(lines, key=lambda l: (l.words[0].cy, l.x0))
    out: list[Line] = []
    row: list[Line] = []
    for ln in ordered:
        if row and abs(ln.words[0].cy - row[0].words[0].cy) >= ROW_TOLERANCE:
            out.extend(sorted(row, key=lambda l: l.x0))
            row = []
        row.append(ln)
    out.extend(sorted(row, key=lambda l: l.x0))
    return out


_BULLET = re.compile(r"[•–]")
_NUMBER_MARKER = re.compile(r"\d{1,2}\.\d{1,3}[A-Z]?|\d{1,2}\.\d{1,3}\.\d{1,3}\.?")
_LIST_MARKER = ("•", "–")


def _text_x(ln: Line, marker_rx=None) -> float:
    """Where a line's own text starts: past a paragraph number or list marker attached at its head (`marker_rx`: the
    layout's own marker pattern, a number the PDF prints in another shape such as the appendices' "31.")."""
    first = ln.words[0].text
    if len(ln.words) > 1 and (_NUMBER_MARKER.fullmatch(first) or first in _LIST_MARKER
                              or (marker_rx is not None and marker_rx.fullmatch(first))):
        return ln.words[1].x0
    return ln.x0


def _dash_is_bullet(after_list_line: bool, prev_text: str | None) -> bool:
    """A line that starts with a dash is a list bullet when it follows a list line (a sub-bullet) or a sentence that
    has just ended (a lead-in "...:", the top of a page). A dash that wraps to the start of a line mid-sentence
    ("... which differ from / – particularly in light of ...") is a parenthetical dash, not a bullet: read as one it
    opens a phantom list and the next line back at the paragraph's indent is recorded as a closing block."""
    return after_list_line or prev_text is None or prev_text.rstrip()[-1:] in ".:;?!)"


def _block_starts(lines: list[Line], state: dict, blank_line_blocks: bool = False, bullet_blocks: bool = False,
                  join_after: tuple = (), marker_rx=None) -> set[int]:
    """Ids of the lines that start a block of text back at the paragraph's own indent after a list of bullets: a
    closing paragraph of the numbered paragraph, not more text of the last bullet. The paragraph's indent is where
    the text of the paragraph (or box) the list belongs to starts, read from the lines above the list. A bullet's
    own wrapped lines sit deeper than its marker, so a line back at the paragraph's indent (at or left of the last
    bullet's marker) while a list is open is a block start if it directly follows a list line, or is set apart by
    more than a line and a third of space. A numbered paragraph or a heading closes the list. `state` carries the
    open list across pages: the first line of a page follows the last of the one before."""
    found: set[int] = set()
    ys = sorted(b.y0 - a.y0 for a, b in zip(lines, lines[1:]) if abs(_text_x(a, marker_rx) - _text_x(b, marker_rx)) < 2 and 0 < b.y0 - a.y0 < 30)
    pitch = ys[len(ys) // 2] if ys else state.get("pitch", 14.0)
    state["pitch"] = pitch
    if blank_line_blocks:
        # a page of short paragraphs has as many paragraph gaps as lines, so its median is a gap: the line pitch is the
        # smallest of the pages' first quartiles
        pitch = state["blank_pitch"] = min(state.get("blank_pitch", 1e9), ys[len(ys) // 4] if ys else pitch)
    base = state.get("base")  # where the paragraph's own text starts
    marker_x = state.get("marker_x")  # where the open list's bullets sit
    after_list = state.get("after_list", False)
    prev = state.get("prev")  # (y0, was a list line); y0 None across a page break
    prev_text = state.get("prev_text")  # the text of the line above, possibly on the last page
    for ln in lines:
        first = ln.words[0].text
        bullet = first in _LIST_MARKER and len(ln.words) > 1
        if bullet and first == "–" and not _dash_is_bullet(prev is not None and prev[1], prev_text):
            bullet = False
        number = bool(_NUMBER_MARKER.fullmatch(first) or (marker_rx is not None and marker_rx.fullmatch(first))) and len(ln.words) > 1
        is_list_line = False
        if blank_line_blocks and not ln.heading_level and not bullet and not number and not (
                after_list and ln.x0 > marker_x + 2):
            if prev is not None and (
                    (prev[0] is not None and ln.y0 - prev[0] > 1.3 * pitch)
                    or (prev[0] is None and prev_text is not None and prev_text.rstrip()[-1:] in ".:?!")) \
                    and not (prev_text is not None and any(re.fullmatch(j, prev_text) for j in join_after)):
                found.add(id(ln))
        if bullet_blocks:
            if bullet and not after_list:
                state["led"] = bool(state.get("prev_heading"))  # a new list: led by a heading, not by a lead-in
            if bullet and state.get("led") and not (after_list and (prev_text or "").rstrip().endswith(":")):
                found.add(id(ln))
            state["prev_heading"] = bool(ln.heading_level)
        if ln.heading_level:
            after_list = False
        elif number:
            after_list, base = False, _text_x(ln, marker_rx)
        elif bullet:
            after_list, marker_x, is_list_line = True, ln.x0, True
        elif after_list:
            if ln.x0 > marker_x + 2:
                is_list_line = True  # a bullet's own wrapped line
            elif base is not None and abs(ln.x0 - base) <= 2:
                if (prev is not None and prev[1]) or (prev is not None and prev[0] is not None
                                                      and ln.y0 - prev[0] > 1.3 * pitch):
                    found.add(id(ln))
        else:
            base = ln.x0
        prev = (ln.y0, is_list_line)
        prev_text = ln.text
    state.update(prev_text=prev_text, base=base, marker_x=marker_x, after_list=after_list, prev=(None, prev[1]) if prev else None)
    return found


def _split_bullets(lines: list[Line]) -> list[Line]:
    """A bullet that opens the second column of a box sits on the same printed line as the last words of the first column, and
    poppler reads the two as one line ("Small firms are able •"). A bullet set apart from the word before it opens its own line."""
    # a bullet the PDF prints twice on one line (a poor-practice cell opens "• • The firm's ..."): one item, one bullet. The
    # second, set where the cell's text begins, is dropped.
    lone = [ln for ln in lines if ln.text == "•"]
    twice = {id(b) for a in lone for b in lone if b is not a and abs(a.y0 - b.y0) < 2 and 0 < b.x0 - a.x0 < 130}
    lines = [ln for ln in lines if id(ln) not in twice]
    # a bullet with no text beside it opens nothing (an empty cell of the box prints one): one item, one bullet
    empty = {id(b) for b in lone if id(b) not in twice and not any(
        o is not b and abs(o.y0 - b.y0) < 4 and 0 < o.x0 - b.x0 < 140 for o in lines)}
    lines = [ln for ln in lines if id(ln) not in empty]
    for ln in lines:  # ... or opens the text's own line ("• • The firm's"): the text's bullet goes
        if len(ln.words) > 1 and ln.words[0].text == "•" and any(
                b is not ln and abs(b.y0 - ln.y0) < 2 and 0 < ln.x0 - b.x0 < 130 for b in lone):
            ln.words = ln.words[1:]
    out: list[Line] = []
    for ln in lines:
        words = sorted(ln.words, key=lambda w: w.x0)
        cuts = [i for i in range(1, len(words)) if words[i].text == "•" and words[i].x0 - words[i - 1].x1 > 8]
        if not cuts:
            out.append(ln)
            continue
        bounds = [0, *cuts, len(words)]
        for a, b in zip(bounds, bounds[1:]):
            part = Line(words[a:b], ln.heading_level, ln.block)
            out.append(part)
    return out


def _column_order(lines: list[Line], headers: list) -> tuple[list[Line], bool]:
    """Re-read each table headed by `headers` (one regex per column) column by
    column. A table region starts at a line matching the first header and
    takes every line at or right of that header's left edge, until a line
    further left (prose) appears in reading order down the page. Lines of the
    region are emitted at the place of its first line: column 1 top to bottom,
    then column 2 ... Returns (lines, whether any table was re-read)."""
    first = [ln for ln in lines if headers[0].fullmatch(ln.text)]
    if not first:
        return lines, False
    by_y = sorted(lines, key=lambda l: ((l.y0 + l.y1) / 2, l.x0))
    regions: list[list[Line]] = []
    cur: list[Line] | None = None
    left = 0.0
    for ln in by_y:
        if headers[0].fullmatch(ln.text):
            cur, left = [], ln.x0 - 2.0
            regions.append(cur)
        if cur is None:
            continue
        if ln.x0 >= left:
            cur.append(ln)
        else:
            cur = None
    members = {id(ln): i for i, r in enumerate(regions) for ln in r}
    lefts = []
    for r in regions:
        heads = sorted((ln for ln in r if any(h.fullmatch(ln.text) for h in headers)), key=lambda l: l.x0)
        edges = [h.x0 for h in heads]
        # the column boundary is the box's own: the left edge of each column's bullets (a heading can be set in from them:
        # a poor-practice bullet at x 305 under a heading at x 342). Used when the bullets form as many columns as headings.
        bullets = sorted({round(l.x0) for l in r if l.text.startswith("•") and l.text != "•"})
        clusters: list[int] = []
        for x in bullets:
            if not clusters or x - clusters[-1] > 40:
                clusters.append(x)
        if len(clusters) == len(edges):
            edges = [float(c) for c in clusters]
        lefts.append(edges)
    out: list[Line] = []
    emitted: set[int] = set()
    for ln in lines:
        i = members.get(id(ln))
        if i is None:
            out.append(ln)
        elif i not in emitted:
            emitted.add(i)
            edges = lefts[i]
            def column(l, edges=edges):
                return max((k for k, e in enumerate(edges) if l.x0 >= e - 2.0), default=0)
            ordered = sorted(regions[i], key=lambda l: (column(l), (l.y0 + l.y1) / 2, l.x0))
            for l in ordered:  # (what a box that runs over a page break needs to know: see `_join_open_boxes`)
                l.region, l.col = i, column(l)
                l.box_header = any(h.fullmatch(l.text) for h in headers)
            out.extend(ordered)
    return out, True


def _join_open_boxes(body: list[Line], pending: list[Line], height: float, pno: int, runs_on: bool = False):
    """A good/poor-practice box can run over a page break: the next page repeats the box's column headings and goes on
    with the text of the item that was cut. Read column by column, the first page's right-hand column then stands between
    the cut item and its end. So the later columns of a box that reaches the foot of the page are held back (`pending`),
    and on the next page, when its first line is a repeated heading of the same box, the headings are dropped (returned as
    the third list: furniture there, not a new list) and the box reads: left column of both pages, then the later columns
    of both. Lines must carry `src_page`. Returns (lines to serve now, lines held back, repeated headings dropped)."""
    regions = [ln.region for ln in body if hasattr(ln, "region")]
    dropped: list[Line] = []
    if pending:
        first_y = min((ln.y0 for ln in body), default=0.0)
        r0 = min(regions) if regions else None
        heads = [ln for ln in body if r0 is not None and getattr(ln, "region", None) == r0 and ln.box_header
                 and ln.y0 <= first_y + 1]
        if heads:
            dropped = heads
            gone = {id(h) for h in heads}
            reg = [ln for ln in body if getattr(ln, "region", None) == r0 and id(ln) not in gone]
            for ln in pending:
                ln.region = r0  # the same box
            body = [ln for ln in reg if ln.col == 0] + pending + [ln for ln in reg if ln.col > 0] + \
                [ln for ln in body if getattr(ln, "region", None) != r0]
        else:
            for ln in pending:
                del ln.region
            body = pending + body
        pending = []
    here = [ln for ln in body if hasattr(ln, "region")]
    if here:
        last = max(ln.region for ln in here)
        in_last = [ln for ln in here if ln.region == last]
        reach = max(ln.y1 for ln in in_last if ln.src_page == pno)
        # open: the next page goes on under the box's headings and nothing else follows the box on this one (prose after it
        # means the box ended, and the next page's headings open a new one)
        prose_after = any(not hasattr(ln, "region") and ln.src_page == pno and ln.y0 >= reach - 1 for ln in body)
        if runs_on and not prose_after:
            held = [ln for ln in in_last if ln.col > 0]
            keep = {id(h) for h in held}
            body = [ln for ln in body if id(ln) not in keep]
            pending = held
    return body, pending, dropped


def extract_body(pdf_path, layout: FcaLayout) -> FcaBody:
    first, last = layout.first_page, layout.last_page
    tagged = TaggedTables(pdf_path) if layout.cell_order_pages or layout.read_tagged_tables else None

    pages = read_pages(pdf_path, first, last)
    if layout.bullet_glyphs or layout.unmapped_words:
        reread = {**dict.fromkeys(layout.bullet_glyphs, "•"), **layout.unmapped_words}
        for _, _, page_lines in pages:
            for ln in page_lines:
                for w in ln.words:
                    w.text = reread.get(w.text, w.text)
    runs = read_runs(pdf_path, first, last, layout.bold_families, layout.bold_markup, layout.italic_markup)
    headers = [re.compile(p) for p in layout.header_patterns]
    ex = {"header_lines": 0, "page_number_lines": 0, "footnote_lines": 0, "footnote_markers": 0}
    if layout.decoration_patterns or layout.decoration_x_min is not None:
        ex["decoration_lines"] = 0
    if any(f.area is not None and first <= f.page <= last for f in layout.figures):
        ex["figure_lines"] = 0
    figure_text: dict[int, list[str]] = {}
    if layout.repeated_box_headers is not None:
        ex["repeated_box_headers"] = 0
    footers = [re.compile(p) for p in layout.footer_patterns]
    decorations = [re.compile(p) for p in layout.decoration_patterns]
    marker_rx = re.compile(_MARGIN_MARKER.pattern + (f"|{layout.marker_pattern}" if layout.marker_pattern else ""))
    footnotes: dict[int, str] = {}
    footnote_pages: dict[int, int] = {}
    furniture: dict[int, list[str]] = {}
    expected = layout.footnote_first
    out_lines: list[str] = []
    out_pages: list[int] = []
    pending_box: list[Line] = []
    levels: dict[int, int] = {}
    inert: set[int] = set()
    table_pages: list[int] = []
    cell_tables: dict[int, list[tuple[float, float, list[int]]]] = {}

    block_state: dict = {}
    block_lines: list[int] = []
    small = layout.small_ratio or SMALL
    doc_body_h = _body_height([ln for _, _, lines in pages for ln in lines])
    for offset, (width, height, lines) in enumerate(pages):
        pno = first + offset
        body_h = doc_body_h
        kept: list[Line] = []
        header = number = head_matched = False
        footer_lines: list[str] = []
        page_decoration = 0
        for ln in lines:
            if ln.y1 < layout.header_band and not layout.has_running_head:
                # declared headless: a line up there is NOT furniture to drop quietly, it is a layout the
                # declaration does not describe
                raise ValueError(f"page {pno}: a line in the header band ({ln.text[:50]!r}) but the layout declares no running head")
            if ln.y1 < layout.header_band:
                header = True
                head_matched = head_matched or any(h.fullmatch(ln.text) for h in headers)
                furniture.setdefault(pno, []).append(ln.text)
            elif footers and ln.y0 > layout.footer_band - (841.89 - height) and any(f.fullmatch(ln.text) for f in footers):
                number = True
                footer_lines.append(ln.text)
                furniture.setdefault(pno, []).append(ln.text)
            elif pno in layout.decoration_pages and (
                    (decorations and any(d.fullmatch(ln.text) for d in decorations)) or (
                        layout.decoration_x_min is not None and ln.x0 > layout.decoration_x_min
                        and (layout.decoration_x_max is None or ln.x0 < layout.decoration_x_max)
                        and ln.y0 > layout.header_band)):
                ex["decoration_lines"] += 1
                page_decoration += 1
                furniture.setdefault(pno, []).append(ln.text)
            elif not footers and ln.y0 > layout.page_number_band - (841.89 - height) \
                    and (layout.page_number_x_min is None or ln.x0 >= layout.page_number_x_min) and re.fullmatch(r"\d+(?: \d)?", ln.text):
                number = True  # "10 0": the page number 100 with its last digit cut off by kerning (FG22/5 p100)
                furniture.setdefault(pno, []).append(ln.text)
            else:
                kept.append(ln)
        for fig in layout.figures:
            if fig.page != pno or fig.area is None:
                continue
            ax0, ay0, ax1, ay1 = fig.area
            touched, gone = 0, []
            for ln in kept:
                hit = [w for w in ln.words if ax0 <= (w.x0 + w.x1) / 2 <= ax1 and ay0 <= w.cy <= ay1]
                if hit:
                    touched += 1
                    gone.append(" ".join(w.text for w in hit))
                    ln.words = [w for w in ln.words if not any(w is h for h in hit)]
            kept = [ln for ln in kept if ln.words]
            if touched != fig.lines:
                raise ValueError(f"page {pno}: the figure area holds {touched} printed lines, the layout declares {fig.lines}")
            ex["figure_lines"] += touched
            furniture.setdefault(pno, []).extend(gone)
            figure_text.setdefault(pno, []).extend(gone)
        if footers:
            # every declared footer line, exactly once: a page that lost one, or gained a stray line in the
            # footer band that happens to match, is a layout mismatch, not a counted page
            matched = [sum(1 for t in footer_lines if re.fullmatch(f.pattern, t)) for f in footers]
            if matched != [1] * len(footers):
                raise ValueError(f"page {pno}: footer lines matched {matched} times per declared pattern, "
                                 f"expected exactly once each: {footer_lines}")
        if pno in layout.decoration_pages and not page_decoration:
            raise ValueError(f"page {pno}: declared a decoration page but no decoration line was found")
        if header and headers and not head_matched:
            raise ValueError(f"page {pno}: the running head has no line matching the declared title patterns")
        ex["header_lines"] += header
        ex["page_number_lines"] += number

        # footnote block. Its numbers and its texts are separate lines in
        # poppler's order (all the numbers, then all the texts), so a text is
        # given to the nearest number at or above it. The block starts at the
        # first lone, footnote-sized, margin number equal to the one expected;
        # footnote-sized text above that (a diagram's labels) stays in the body.
        page_notes: list[int] = []
        starts = [ln for ln in kept if expected is not None and len(ln.words) == 1
                  and ln.words[0].text == str(expected) and _is_small(ln.words[0], body_h, small)
                  and ln.x0 < layout.footnote_number_x and ln.y0 > layout.footnote_zone_y]
        zone = starts[0].y0 - 2 if starts else None
        in_zone = [ln for ln in kept if zone is not None and ln.y0 >= zone and all(_is_small(w, body_h, small) for w in ln.words)]
        body = [ln for ln in kept if ln not in in_zone]
        numbers = []
        while True:
            nxt = [ln for ln in in_zone if len(ln.words) == 1 and ln.words[0].text == str(expected)
                   and ln.x0 < layout.footnote_number_x and ln.y0 > layout.footnote_zone_y]
            if not nxt:
                break
            numbers.append((nxt[0].y0, expected))
            footnotes[expected] = ""
            page_notes.append(expected)
            expected += 1
        for ln in in_zone:
            if len(ln.words) == 1 and ln.x0 < layout.footnote_number_x and ln.words[0].text.isdigit() \
                    and int(ln.words[0].text) in page_notes:
                ex["footnote_lines"] += 1
                continue
            owner = max((n for y, n in numbers if y <= ln.y0 + 3), default=None)
            if owner is None:
                raise ValueError(f"page {pno}: footnote text above any footnote number: {ln.text[:60]!r}")
            footnotes[owner] += " " + ln.text
            ex["footnote_lines"] += 1
        for n in page_notes:
            footnotes[n] = footnotes[n].strip()
            footnote_pages[n] = pno
        # each footnote's marker: one footnote-sized digit word in the body
        for n in page_notes:
            punct = r"[.,;:]?" if layout.footnote_marker_punct else ""
            hits = [(ln, w) for ln in body for w in ln.words if re.fullmatch(f"{n}{punct}", w.text) and _is_small(w, body_h, small)]
            if len(hits) != 1:
                raise ValueError(f"page {pno}: footnote {n} marker found {len(hits)} times in the body, expected exactly 1")
            ln, w = hits[0]
            at = ln.words.index(w)
            if w.text != str(n) and at:
                # the stop after the marker is text: join it to the word before, as it would print
                before = ln.words[at - 1]
                ln.words[at - 1] = Word(before.x0, before.y0, w.x1, before.y1, before.text + w.text[len(str(n)):])
            ln.words.remove(w)
            ex["footnote_markers"] += 1
        body = [ln for ln in body if ln.words]
        if layout.footnote_count == 0:
            # the document has no footnotes, declared: a footnote-sized number in the body is a stray
            # superscript the extractor would otherwise leave glued into the text
            # small by its box AND a run of its own: a footnote marker is set apart in a smaller type, so it is
            # a run holding nothing but the digit. A digit-only word's box can be shorter than a letter's in
            # the same size, and a digit inside a line of text ("CASS 17", "at least 3") is in a longer run.
            page_runs = runs.get(pno, [])

            def superscript(w):
                under = _runs_under(Line([w]), page_runs)
                return not under or all(r.x1 - r.x0 <= (w.x1 - w.x0) + 3 for r in under)

            stray = [w.text for ln in body for w in ln.words
                     if w.text.isdigit() and _is_small(w, body_h, small) and superscript(w)]
            if stray:
                raise ValueError(f"page {pno}: footnote-sized number(s) {stray} in a document declared to have no footnotes")

        # (a page read by cell attaches its margin numbers after the table is read: a table's own id column, "4.10", is
        # a cell of its own and must not be joined to the cell beside it)
        if layout.column_headers:
            body = _split_bullets(body)
        # (list bullets are joined to their text at once, as everywhere: a bullet line read apart reads as a different font)
        cell_page = pno in layout.cell_order_pages or (layout.read_tagged_tables and tagged.has_tables(pno - 1))
        body = _attach_margin_markers(body, marker_rx if not cell_page else _BULLET)
        if pno in layout.y_order_pages:
            body = _by_position(body)
        for ln in body:
            ln.heading_level = _heading_level(ln, runs.get(pno, []), layout)
        if layout.column_headers:
            body, columned = _column_order(body, [re.compile(h) for h in layout.column_headers])
            if columned:
                table_pages.append(pno)
            if layout.repeated_box_headers is not None:
                for ln in body:
                    ln.src_page = pno
                # the box runs on if the next page opens with the box's column heading (and not only if this one is full)
                nxt = pages[offset + 1][2] if offset + 1 < len(pages) else []
                top = [l for l in nxt if 40 < l.y0 < 120]
                runs_on = bool(top) and any(re.fullmatch(layout.column_headers[0], l.text) for l in top) and \
                    min(l.y0 for l in top if re.fullmatch(layout.column_headers[0], l.text)) <= min(l.y0 for l in top) + 1
                body, pending_box, dropped = _join_open_boxes(body, pending_box, height, pno, runs_on)
                if dropped:
                    ex["repeated_box_headers"] += len(dropped)
                    furniture.setdefault(pno, []).extend(h.text for h in dropped)
        panel: list[Line] = []
        if pno in layout.panel_x_min:
            panel = sorted((ln for ln in body if ln.x0 >= layout.panel_x_min[pno]), key=lambda ln: (ln.y0, ln.x0))
            body = _by_position([ln for ln in body if ln.x0 < layout.panel_x_min[pno]])
        if cell_page:
            body, tabular = _cell_order_tagged(body, tagged, pno - 1, layout.cell_order_stop.get(pno))
            if not tabular and pno in layout.cell_order_pages:  # a page the PDF does not tag as a table (a diagram of boxes)
                body, tabular = _cell_order(body, marker_rx, layout.cell_order_stop.get(pno))  # read by the page's own geometry
            body = _attach_margin_markers(body, marker_rx)
        else:
            body, tabular = _row_order(body) if layout.row_order and pno not in layout.block_order_pages else (body, False)
        if tabular:
            table_pages.append(pno)

        # a page with a diagram left out is read as a figure page, as it was while the diagram's text was served: cells and
        # boxes, not a list in running text, so no closing block is read there (a diagram is not part of a bullet list's
        # paragraph, and the ids of the units that follow must not move)
        figure_page = any(f.page == pno and f.area is not None for f in layout.figures)
        reads_blocks = (pno not in layout.block_order_pages or layout.blank_line_blocks) and not figure_page
        starts = _block_starts(body, block_state, layout.blank_line_blocks, layout.bullet_blocks, layout.block_join_after,
                              re.compile(layout.marker_pattern) if layout.marker_pattern else None) if layout.block_starts and pno not in table_pages \
            and reads_blocks else set()
        if layout.block_starts and (pno in table_pages or not reads_blocks):
            block_state.clear()  # a table or figure page: cells, not a list in running text
        if panel:
            body = body + panel
            if layout.block_starts:
                starts.add(id(panel[0]))
        # join the lines of one wrapped heading
        prev = None
        for ln in body:
            if ln.heading_level and prev is not None and prev.heading_level == ln.heading_level \
                    and ln.y0 - prev.y1 < prev.y1 - prev.y0:
                out_lines[-1] += " " + ln.text
            else:
                if ln.heading_level:
                    levels[len(out_lines)] = ln.heading_level
                elif ln.x0 > layout.list_marker_max_x and marker_rx.fullmatch(ln.words[0].text):
                    inert.add(len(out_lines))
                elif layout.row_ids_inert and tabular and ("|" in [w.text for w in ln.words] or len(ln.words) == 1) \
                        and marker_rx.fullmatch(ln.words[0].text):
                    inert.add(len(out_lines))
                if id(ln) in starts:
                    block_lines.append(len(out_lines))
                box = getattr(ln, "table", None)
                if box is not None:
                    if box not in cell_tables.setdefault(pno, []):
                        cell_tables[pno].append(box)
                    box[2].append(len(out_lines))
                out_lines.append(ln.text)
                out_pages.append(getattr(ln, "src_page", pno))
            prev = ln

    for ln in pending_box:  # a box still held at the end of the region
        out_lines.append(ln.text)
        out_pages.append(ln.src_page)
    if layout.footnote_count is not None and len(footnotes) != layout.footnote_count:
        raise ValueError(f"{pdf_path}: {len(footnotes)} footnotes found, the layout declares {layout.footnote_count}")
    # A word the PDF's kerning cut in two ("account able") is proposed by the
    # document's own vocabulary and applied only if reviewed into
    # layout.word_repairs; a reviewed false positive goes in not_splits; any other
    # candidate is left alone and fails the gate (`unreviewed_repairs`).
    # A reviewed cut that falls at the end of a line ("authenticatio" / "n for devices," in a narrow cell) is brought
    # onto the first line, where the per-line repair joins it.
    for head, tail in (e.split(" ") for e in layout.word_repairs if re.fullmatch(r"\w+ \w+", e)):
        for i in range(len(out_lines) - 1):
            if out_lines[i].split(" ")[-1] == head and out_lines[i + 1].startswith(tail + " "):
                out_lines[i] += f" {tail}"
                out_lines[i + 1] = out_lines[i + 1][len(tail) + 1:]
    out_lines, repairs, unreviewed = repair_split_words(out_lines, COMMON_SHORT_WORDS, layout.word_repairs,
                                                        layout.not_splits)
    ex["word_repairs"] = len(repairs)
    if layout.block_starts:
        ex["closing_blocks"] = len(block_lines)
    return FcaBody(lines=out_lines, exclusions=ex, word_repairs=repairs, unreviewed_repairs=unreviewed,
                   footnotes=footnotes,
                   heading_levels=levels, pages=out_pages, no_marker_lines=frozenset(inert),
                   footnote_pages=footnote_pages, furniture=furniture, table_pages=table_pages,
                   block_starts=block_lines, figure_text=figure_text, cell_tables=cell_tables)
