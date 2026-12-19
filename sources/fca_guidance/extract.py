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

SMALL = 0.72  # a word shorter than this fraction of the page's body height is footnote-sized
SAME_LINE = 0.6  # fraction of a line's height two lines must overlap vertically to be one row


class PopplerMissing(RuntimeError):
    pass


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
    # these sizes, with the heading colours.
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
    # Pages whose lines are put in position order (top to bottom, left to right in a row) because poppler's block
    # order attaches a side-by-side box's text to the wrong paragraph. Declared per page; empty by default.
    y_order_pages: tuple = ()
    # Record the lines that start a block back at the paragraph's own indent after a list of bullets (a closing
    # paragraph), counted in the extraction block as `closing_blocks`; the scheme's `closing_blocks` reads them.
    block_starts: bool = False
    # What a margin marker looks like beyond the default paragraph/bullet forms
    marker_pattern: str = ""
    # Column-header lines that open a table of lists read DOWN each column
    # ("Examples of good practice", "Examples of poor practice"). Poppler
    # interleaves the columns line by line; the lines under each header are
    # re-read column by column, headers kept as the label of their column.
    column_headers: tuple = ()
    # measured from the foot of an A4 portrait page; a landscape page (595 pt high) has the same margin from its foot
    page_number_band: float = 800.0
    footnote_zone_y: float = 700.0  # a footnote block starts below this y (pt)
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
_LINE = re.compile(r"<line [^>]*>(.*?)</line>", re.S)
_SPACE = re.compile(r"[\s\x07]+")
_WORD = re.compile(r"<word xMin=\"([\d.]+)\" yMin=\"([\d.]+)\" xMax=\"([\d.]+)\" yMax=\"([\d.]+)\">(.*?)</word>", re.S)


def read_pages(pdf_path, first: int, last: int) -> list[tuple[float, float, list[Line]]]:
    """[(width, height, lines)] per page, lines in poppler's reading order."""
    out = _run(["pdftotext", "-bbox-layout", "-f", str(first), "-l", str(last), str(pdf_path), "-"])
    pages = []
    for pm in _PAGE.finditer(out):
        lines = []
        for lm in _LINE.finditer(pm.group(3)):
            # A tab in the source (the gap after a chapter number or a list
            # marker) comes out of poppler as U+0007, glued to the next word:
            # it is whitespace. A word that is nothing else is not a word.
            words = [Word(float(a), float(b), float(c), float(d), tok)
                     for a, b, c, d, t in _WORD.findall(lm.group(1))
                     for tok in _SPACE.split(html.unescape(t)) if tok]
            if words:
                lines.append(Line(words))
        pages.append((float(pm.group(1)), float(pm.group(2)), lines))
    if len(pages) != last - first + 1:
        raise ValueError(f"pdftotext returned {len(pages)} pages for {first}-{last}")
    return pages


_FONT = re.compile(r'<fontspec id="(\d+)" size="(\d+)" family="([^"]+)" color="([^"]+)"')
_XPAGE = re.compile(r'<page number="(\d+)"[^>]*height="(\d+)"[^>]*width="(\d+)">(.*?)</page>', re.S)
_RUN = re.compile(r'<text top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(<b>)?')


@dataclass
class Run:
    x0: float
    x1: float
    cy: float  # pt
    medium: bool
    italic: bool
    size: int
    colour: str


def read_runs(pdf_path, first: int, last: int, bold_families=frozenset(), bold_markup=False) -> dict[int, list[Run]]:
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
                            "Italic" in family, size, colour))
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
    furniture: dict = field(default_factory=dict)  # PDF page -> the header and page-number lines removed from it
    pages: list = field(default_factory=list)  # page number of each line


_MARKER_LIKE = re.compile(r"(\d+\.\d+[A-Z]?|[•–\-]|\(?[a-z]\)|[a-z]\.|[ivx]+\.|\d+\.?)")


def _is_small(word: Word, body_h: float) -> bool:
    return body_h > 0 and word.height < SMALL * body_h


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
    levels = {layout.heading_sizes.get((r.size, r.italic)) for r in under}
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


_NUMBER_MARKER = re.compile(r"\d{1,2}\.\d{1,3}[A-Z]?|\d{1,2}\.\d{1,3}\.\d{1,3}\.?")
_LIST_MARKER = ("•", "–")


def _text_x(ln: Line) -> float:
    """Where a line's own text starts: past a paragraph number or list marker attached at its head."""
    first = ln.words[0].text
    if len(ln.words) > 1 and (_NUMBER_MARKER.fullmatch(first) or first in _LIST_MARKER):
        return ln.words[1].x0
    return ln.x0


def _dash_is_bullet(after_list_line: bool, prev_text: str | None) -> bool:
    """A line that starts with a dash is a list bullet when it follows a list line (a sub-bullet) or a sentence that
    has just ended (a lead-in "...:", the top of a page). A dash that wraps to the start of a line mid-sentence
    ("... which differ from / – particularly in light of ...") is a parenthetical dash, not a bullet: read as one it
    opens a phantom list and the next line back at the paragraph's indent is recorded as a closing block."""
    return after_list_line or prev_text is None or prev_text.rstrip()[-1:] in ".:;?!)"


def _block_starts(lines: list[Line], state: dict) -> set[int]:
    """Ids of the lines that start a block of text back at the paragraph's own indent after a list of bullets: a
    closing paragraph of the numbered paragraph, not more text of the last bullet. The paragraph's indent is where
    the text of the paragraph (or box) the list belongs to starts, read from the lines above the list. A bullet's
    own wrapped lines sit deeper than its marker, so a line back at the paragraph's indent (at or left of the last
    bullet's marker) while a list is open is a block start if it directly follows a list line, or is set apart by
    more than a line and a third of space. A numbered paragraph or a heading closes the list. `state` carries the
    open list across pages: the first line of a page follows the last of the one before."""
    found: set[int] = set()
    ys = sorted(b.y0 - a.y0 for a, b in zip(lines, lines[1:]) if abs(_text_x(a) - _text_x(b)) < 2 and 0 < b.y0 - a.y0 < 30)
    pitch = ys[len(ys) // 2] if ys else state.get("pitch", 14.0)
    state["pitch"] = pitch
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
        number = bool(_NUMBER_MARKER.fullmatch(first)) and len(ln.words) > 1
        is_list_line = False
        if ln.heading_level:
            after_list = False
        elif number:
            after_list, base = False, _text_x(ln)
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
        lefts.append([h.x0 for h in heads])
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
            out.extend(sorted(regions[i], key=lambda l: (column(l), (l.y0 + l.y1) / 2, l.x0)))
    return out, True


def extract_body(pdf_path, layout: FcaLayout) -> FcaBody:
    first, last = layout.first_page, layout.last_page
    pages = read_pages(pdf_path, first, last)
    runs = read_runs(pdf_path, first, last, layout.bold_families, layout.bold_markup)
    headers = [re.compile(p) for p in layout.header_patterns]
    ex = {"header_lines": 0, "page_number_lines": 0, "footnote_lines": 0, "footnote_markers": 0}
    if layout.decoration_patterns or layout.decoration_x_min is not None:
        ex["decoration_lines"] = 0
    footers = [re.compile(p) for p in layout.footer_patterns]
    decorations = [re.compile(p) for p in layout.decoration_patterns]
    marker_rx = re.compile(_MARGIN_MARKER.pattern + (f"|{layout.marker_pattern}" if layout.marker_pattern else ""))
    footnotes: dict[int, str] = {}
    footnote_pages: dict[int, int] = {}
    furniture: dict[int, list[str]] = {}
    expected = layout.footnote_first
    out_lines: list[str] = []
    out_pages: list[int] = []
    levels: dict[int, int] = {}
    inert: set[int] = set()
    table_pages: list[int] = []

    block_state: dict = {}
    block_lines: list[int] = []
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
                        and ln.y0 > layout.header_band)):
                ex["decoration_lines"] += 1
                page_decoration += 1
                furniture.setdefault(pno, []).append(ln.text)
            elif not footers and ln.y0 > layout.page_number_band - (841.89 - height) and re.fullmatch(r"\d+(?: \d)?", ln.text):
                number = True  # "10 0": the page number 100 with its last digit cut off by kerning (FG22/5 p100)
                furniture.setdefault(pno, []).append(ln.text)
            else:
                kept.append(ln)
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
                  and ln.words[0].text == str(expected) and _is_small(ln.words[0], body_h)
                  and ln.x0 < layout.footnote_number_x and ln.y0 > layout.footnote_zone_y]
        zone = starts[0].y0 - 2 if starts else None
        in_zone = [ln for ln in kept if zone is not None and ln.y0 >= zone and all(_is_small(w, body_h) for w in ln.words)]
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
            hits = [(ln, w) for ln in body for w in ln.words if w.text == str(n) and _is_small(w, body_h)]
            if len(hits) != 1:
                raise ValueError(f"page {pno}: footnote {n} marker found {len(hits)} times in the body, expected exactly 1")
            ln, w = hits[0]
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
                     if w.text.isdigit() and _is_small(w, body_h) and superscript(w)]
            if stray:
                raise ValueError(f"page {pno}: footnote-sized number(s) {stray} in a document declared to have no footnotes")

        body = _attach_margin_markers(body, marker_rx)
        if pno in layout.y_order_pages:
            body = _by_position(body)
        for ln in body:
            ln.heading_level = _heading_level(ln, runs.get(pno, []), layout)
        if layout.column_headers:
            body, columned = _column_order(body, [re.compile(h) for h in layout.column_headers])
            if columned:
                table_pages.append(pno)
        body, tabular = _row_order(body) if layout.row_order and pno not in layout.block_order_pages else (body, False)
        if tabular:
            table_pages.append(pno)

        starts = _block_starts(body, block_state) if layout.block_starts and pno not in table_pages \
            and pno not in layout.block_order_pages else set()
        if layout.block_starts and (pno in table_pages or pno in layout.block_order_pages):
            block_state.clear()  # a table or figure page: cells, not a list in running text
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
                out_lines.append(ln.text)
                out_pages.append(pno)
            prev = ln

    if layout.footnote_count is not None and len(footnotes) != layout.footnote_count:
        raise ValueError(f"{pdf_path}: {len(footnotes)} footnotes found, the layout declares {layout.footnote_count}")
    # A word the PDF's kerning cut in two ("account able") is proposed by the
    # document's own vocabulary and applied only if reviewed into
    # layout.word_repairs; a reviewed false positive goes in not_splits; any other
    # candidate is left alone and fails the gate (`unreviewed_repairs`).
    out_lines, repairs, unreviewed = repair_split_words(out_lines, COMMON_SHORT_WORDS, layout.word_repairs,
                                                        layout.not_splits)
    ex["word_repairs"] = len(repairs)
    if layout.block_starts:
        ex["closing_blocks"] = len(block_lines)
    return FcaBody(lines=out_lines, exclusions=ex, word_repairs=repairs, unreviewed_repairs=unreviewed,
                   footnotes=footnotes,
                   heading_levels=levels, pages=out_pages, no_marker_lines=frozenset(inert),
                   footnote_pages=footnote_pages, furniture=furniture, table_pages=table_pages,
                   block_starts=block_lines)
