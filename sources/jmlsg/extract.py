"""PDF -> the body lines `common.narrative.split` reads, for JMLSG guidance.

JMLSG prints a Word document with no running head and no page numbers in its
text layer. What it does print, and this module separates BY POSITION (never by
matching words), all counted in `JmlsgBody.exclusions`:

- a MARGIN column left of the paragraph numbers: the legal sources each
  paragraph rests on ("Regulation 28(1),(2)", "POCA ss 327-330"). Served in
  `margin_notes`, keyed by the paragraph they stand beside, not mixed into the
  paragraph's words;
- footnotes at the foot of the page (a lone small number, then its text) and
  their markers (small raised digits) in the body; the footnote texts are served in
  `footnotes`, "*" notes in `page_notes`;
- one declared red line of web-revision pointer (`REVISION_POINTERS`).

Everything else is read in rows (words that share a printed row, left to right)
and top to bottom; a number and its text, or a bullet glyph and its text, share a
row. Pages declared in `table_pages` join the cells of a row with " | ".
Headings: a chapter or annex heading is several rows at the top of a declared
page, joined into one line; a bold or italic row that is a whole line, left of
the text column, is a sub-heading (chapters only; an annex is read as flat text).
"""

import html
import re
import subprocess
from dataclasses import dataclass, field

from common.narrative_pdf import NarrativeBody
from common.table_cells import TaggedTables
from sources.fca_guidance.extract import Word, read_pages

_SAME_ROW = 0.5  # share of the smaller word height two words must overlap to sit on one row
_CELL_GAP = 18.0  # pt of white space between two words that makes them two cells of a table row


@dataclass(frozen=True)
class JmlsgLayout:
    first_page: int
    last_page: int
    # pages (1-based) with margin notes and typographic sub-headings: the numbered chapters and the preface
    chapter_pages: frozenset
    # pages read flat: annexes (forms, risk-factor lists). No markers, no sub-headings, no margin column.
    flat_pages: frozenset
    # page -> number of rows at the top that make ONE heading line ("CHAPTER 1" + its title)
    heading_rows: dict
    # pages whose rows are table rows
    table_pages: frozenset = frozenset()
    footnote_count: int = 0
    # pages that print a lone page number at the foot (a row of one integer below `page_number_y`): removed,
    # counted as page_number_lines. A page not declared keeps whatever it prints at the foot.
    page_number_pages: frozenset = frozenset()
    page_number_y: float = 778.0
    page_number_x: float = 480.0
    # page -> exact text of a declared note line that is not body text (counted, served in page_notes)
    revision_pointers: dict = field(default_factory=dict)
    # a word is margin text on a chapter page when it is set at or below this size (pdftohtml px) and
    # starts left of `margin_x_max` and ends left of `margin_right`
    margin_size_max: int = 15
    margin_x_max: float = 160.0
    margin_right: float = 215.0
    # the pages that have a margin column; None = every chapter page (Part I)
    margin_pages: frozenset | None = None
    # a paragraph number as the document prints it at the start of a row (Part I: "5.3.94A", "6."; Part II: "1A.4", "3.21.")
    number_pattern: str = r"\d{1,2}(?:\.\d{1,3}){1,2}[A-Z]?|\d{1,3}\."
    # a "*" note at the foot starts below this y
    star_zone_y: float = 640.0
    # a note's number is the first word of its printed line (Part II); Part I's can follow other words
    note_number_opens_line: bool = False
    # the joined heading row is read as a level-1 typographic heading (Part I); False = the scheme's heading rules
    # read it as a numbered heading (their flags, `qualify` and `lines`, then apply)
    typed_headings: bool = True
    # pages where poppler's own -layout reading is expected to differ from the row-by-row reading (see order_check)
    cell_order_pages: frozenset = frozenset()
    # Opt-in: every tagged table is read cell by cell (common.table_cells): the publisher's own rows and cells, each row
    # served "whole cell | whole cell", so a cell that wraps keeps its sentence. The rest of the page is read as before.
    # Off for Part I, whose tables are a layout grid, not data.
    read_tagged_tables: bool = False
    # a paragraph number the PDF prints with a space inside it ("16. 25"), each exact string, joined ("16.25") at the
    # start of a chapter-page row and recorded in word_repairs
    spaced_numbers: tuple = ()
    # an ordinal whose suffix is a separate raised word ("26 th November") is joined ("26th"); recorded in word_repairs
    join_ordinals: bool = False
    # chapter-page lines that open with a paragraph-number-shaped token and are NOT a marker (a wrapped
    # cross-reference "13.61 - 13.67 below)" that would otherwise be read as the next paragraph): exact prefixes
    inert_line_starts: tuple = ()
    # rows set wholly in bold or italic that are running prose, not headings: line prefixes, each seen at least once
    not_headings: tuple = ()
    # pages whose bold/italic rows are table or figure cells, never headings
    no_subheading_pages: frozenset = frozenset()
    # a heading printed over two rows (the second starts less than this many pt under the first) is one line
    join_heading_rows: float = 0.0
    heading_max_words: int = 14
    # a styled row set directly under a not_headings row is that prose running on, not a heading (off: Parts I and II read as declared)
    prose_runs_on: bool = False
    # footnote block: its first number sits left of this x and below this y
    footnote_number_x: float = 100.0
    footnote_zone_y: float = 400.0
    footnote_size_max: int = 12  # pdftohtml px: a footnote number is set at or below this size
    # page -> footnote numbers whose marker sits on this page though the note is on a later one
    footnote_lookahead: dict = field(default_factory=dict)
    not_splits: frozenset = frozenset()


@dataclass
class JmlsgBody(NarrativeBody):
    heading_levels: dict = field(default_factory=dict)  # line index -> level
    no_marker_lines: frozenset = frozenset()
    footnote_pages: dict = field(default_factory=dict)
    footnote_printed: dict = field(default_factory=dict)  # running key -> the number printed beside it ("22A" is one)
    table_pages: list = field(default_factory=list)
    # page -> [(top, bottom, the body lines that are its rows)] of each tagged data table read by cell on it
    cell_tables: dict = field(default_factory=dict)
    furniture: dict = field(default_factory=dict)
    pages: list = field(default_factory=list)  # page number of each line
    margin_notes: dict = field(default_factory=dict)  # paragraph number -> [margin text, ...]
    margin_rows: list = field(default_factory=list)  # (page, paragraph number or None, text), every margin row
    margin_orphans: list = field(default_factory=list)  # margin text with no paragraph number on its page
    page_notes: dict = field(default_factory=dict)  # page -> [text]
    body_box: dict = field(default_factory=dict)  # page -> (x0, y1) of the body words: the crop an independent read uses


@dataclass
class Run:
    cy: float
    x0: float
    x1: float
    size: int
    bold: bool
    italic: bool
    text: str


_FONT = re.compile(r'<fontspec id="(\d+)" size="(\d+)"')
_XPAGE = re.compile(r'<page number="(\d+)"[^>]*height="(\d+)"[^>]*width="(\d+)">(.*?)</page>', re.S)
_RUN = re.compile(r'<text top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(.*?)</text>', re.S)


def _poppler(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8").stdout
    except FileNotFoundError as error:
        raise RuntimeError(f"{cmd[0]} not found: install poppler-utils") from error


def read_runs(pdf_path, first: int, last: int) -> dict[int, list[Run]]:
    """Text runs with their size and whether the WHOLE run is bold or italic (pdftohtml's markup)."""
    out = _poppler(["pdftohtml", "-xml", "-i", "-f", str(first), "-l", str(last), "-stdout", str(pdf_path)])
    sizes = {m.group(1): int(m.group(2)) for m in _FONT.finditer(out)}
    pages: dict[int, list[Run]] = {}
    for pm in _XPAGE.finditer(out):
        pno, h_px, w_px = int(pm.group(1)), int(pm.group(2)), int(pm.group(3))
        scale = max(h_px, w_px) / 841.89
        runs = []
        for m in _RUN.finditer(pm.group(4)):
            top, left, width, height, fid = (int(g) for g in m.groups()[:5])
            raw = m.group(6)
            text = html.unescape(re.sub(r"<[^>]+>", "", raw))
            if not text.strip():
                continue
            inner = raw.strip()
            bold = bool(re.fullmatch(r"(<i>)?<b>.*</b>(</i>)?", inner, re.S))
            italic = bool(re.fullmatch(r"(<b>)?<i>.*</i>(</b>)?", inner, re.S))
            runs.append(Run((top + height / 2) / scale, left / scale, (left + width) / scale,
                            sizes[str(fid)], bold, italic, text))
        pages[pno] = runs
    return pages


def _style(word: Word, runs: list[Run]) -> Run | None:
    """The run a word sits in: the one whose row and span contain its centre."""
    best, dist = None, 4.0
    for r in runs:
        if r.x0 - 1.5 <= (word.x0 + word.x1) / 2 <= r.x1 + 1.5 and abs(r.cy - word.cy) < dist:
            best, dist = r, abs(r.cy - word.cy)
    return best


def _rows(words: list[Word]) -> list[list[Word]]:
    """Group words into printed rows. Poppler's own lines stay whole; two lines share a row only when they
    overlap vertically AND sit side by side (the second wholly to the right of the first): a number and its text,
    a bullet glyph and its text. A section heading and a text line that merely share a height (the heading
    spans across the text column) are two rows, never one with their words interleaved."""
    by_line: dict[int, list[Word]] = {}
    for w in words:
        by_line.setdefault(getattr(w, "line", id(w)), []).append(w)
    lines = [sorted(ws, key=lambda w: w.x0) for ws in by_line.values()]

    def cy(ws):
        return sum(w.cy for w in ws) / len(ws)

    rows: list[list[list[Word]]] = []
    for ln in sorted(lines, key=lambda ws: (cy(ws) + (0.5 if getattr(ws[0], "late", False) else 0.0), ws[0].x0)):
        y0, y1 = min(w.y0 for w in ln), max(w.y1 for w in ln)
        for row in rows:
            ry0, ry1 = min(w.y0 for l2 in row for w in l2), max(w.y1 for l2 in row for w in l2)
            clear = all(ln[0].x0 >= l2[-1].x1 - 2 or ln[-1].x1 <= l2[0].x0 + 2 for l2 in row)
            if min(ry1, y1) - max(ry0, y0) >= _SAME_ROW * min(ry1 - ry0, y1 - y0) and clear:
                row.append(ln)
                break
        else:
            rows.append([ln])
    return [sorted((w for l2 in row for w in l2), key=lambda w: w.x0) for row in rows]


def _join(row: list[Word], cells: bool) -> str:
    out = [row[0].text]
    for prev, w in zip(row, row[1:]):
        out.append((" | " if cells and w.x0 - prev.x1 > _CELL_GAP else " ") + w.text)
    return "".join(out)


_ORDINAL = re.compile(r"(?<=\b)(\d+) (st|nd|rd|th)\b")
_NOTE_NUMBER = re.compile(r"\d{1,2}[A-Z]?")


def extract_body(pdf_path, layout: JmlsgLayout) -> JmlsgBody:
    first, last = layout.first_page, layout.last_page
    pages = read_pages(pdf_path, first, last)
    runs = read_runs(pdf_path, first, last)
    ex = {"footnote_lines": 0, "footnote_markers": 0, "margin_note_lines": 0, "page_note_lines": 0,
          "footnote_rules": 0, "heading_overprints": 0}
    lines: list[str] = []
    page_of: list[int] = []
    levels: dict[int, int] = {}
    no_marker: set[int] = set()
    footnotes: dict[int, str] = {}
    footnote_pages: dict[int, int] = {}
    footnote_printed: dict[int, int] = {}
    margin_notes: dict[str, list[str]] = {}
    orphans: list[list] = []
    margin_rows: list[tuple] = []
    page_notes: dict[int, list[str]] = {}
    body_box: dict[int, tuple] = {}
    table_pages: list[int] = []
    cell_tables: dict[int, list[tuple[float, float, list[int]]]] = {}
    tagged = None
    previous_number: str | None = None  # the last paragraph number printed, for a margin note that leads a page
    number_rx = re.compile(layout.number_pattern)
    repairs: list[tuple[str, str]] = []
    seen_prose: set[str] = set()
    prev_head = None  # (page, line index, y1) of the last sub-heading row
    prev_prose = None  # (page, line index, y1) of the last row declared in not_headings, or read as its continuation

    for offset, (width, height, plines) in enumerate(pages):
        pno = first + offset
        prs = runs.get(pno, [])
        words = []
        for li, ln in enumerate(plines):
            for w in ln.words:
                w.line = li
                words.append(w)
        flat = pno in layout.flat_pages
        # --- declared note line (a red pointer to the website's revisions) -----------------
        pointer = layout.revision_pointers.get(pno)
        if pointer:
            rows = _rows(words)
            hit = [r for r in rows if _join(r, False) == pointer]
            if len(hit) != 1:
                raise ValueError(f"page {pno}: the declared revision pointer {pointer!r} was not found exactly once")
            words = [w for w in words if w not in hit[0]]
            page_notes.setdefault(pno, []).append(pointer)
            ex["page_note_lines"] += 1
        # --- the printed page number at the foot ---------------------------------------------
        if pno in layout.page_number_pages:
            hit = [w for w in words if w.y0 >= layout.page_number_y and w.x0 >= layout.page_number_x
                   and re.fullmatch(r"\d{1,3}", w.text)]
            if len(hit) != 1:
                raise ValueError(f"page {pno}: a declared page number was not found exactly once at the foot")
            words = [w for w in words if w is not hit[0]]
            ex["page_number_lines"] = ex.get("page_number_lines", 0) + 1
        # --- footnotes: a lone number set at footnote size at the foot, then its text; "*" notes ------
        body_h = sorted(w.height for w in words)[len(words) // 2] if words else 10.0
        small = lambda w: w.height < 0.75 * body_h  # noqa: E731
        zone_y, numbers_here = _footnote_zone(words, prs, layout)
        page_markers: list[int] = []
        if zone_y is not None:
            zone = [w for w in words if w.y0 >= zone_y]
            words = [w for w in words if w.y0 < zone_y]
            current, star = None, False
            for row in _rows(zone):
                head = row[0]
                if _NOTE_NUMBER.fullmatch(head.text) and head in numbers_here:
                    # a number set in two glyph runs ("2" "5") is one number; printed numbers restart
                    # (Word sections), so the served key is the running order
                    k = 0
                    while k < len(row) and _NOTE_NUMBER.fullmatch(row[k].text) and sum(len(w.text) for w in row[:k + 1]) <= 3 and (
                            k == 0 or row[k] in numbers_here or row[k].x0 - row[k - 1].x1 < 3):
                        k += 1
                    printed = "".join(w.text for w in row[:k])
                    current, star = len(footnotes) + 1, False
                    footnotes[current] = _join(row[k:], False)
                    footnote_pages[current] = pno
                    footnote_printed[current] = printed
                    page_markers.append(printed)
                elif any("*" in w.text for w in row[:2]):
                    current, star = None, True
                    page_notes.setdefault(pno, []).append(_join(row, False))
                elif current is not None:
                    footnotes[current] += " " + _join(row, False)
                elif star:
                    page_notes[pno][-1] += " " + _join(row, False)
                else:
                    raise ValueError(f"page {pno}: a line at the foot that is neither a footnote nor a note: {_join(row, False)!r}")
                ex["page_note_lines" if (star and current is None) else "footnote_lines"] += 1
        # footnote markers: a small raised digit equal to a footnote number of this page or the next
        wanted = set(page_markers) | set(layout.footnote_lookahead.get(pno, ()))
        for n in sorted(wanted):
            hits = [w for w in words if w.text == str(n) and (small(w) or (
                (_style(w, prs) is not None) and _style(w, prs).size <= layout.footnote_size_max))]
            if len(hits) > 1:
                raise ValueError(f"page {pno}: footnote marker {n} found {len(hits)} times in the body, expected once")
            if hits:
                words = [w for w in words if w is not hits[0]]
                ex["footnote_markers"] += 1
        # --- margin column (chapter pages): small words left of the text column -----------------
        margin: list[Word] = []
        if not flat and pno in layout.chapter_pages and (layout.margin_pages is None or pno in layout.margin_pages):
            for w in words:
                r = _style(w, prs)
                if (r is not None and r.size <= layout.margin_size_max and w.x0 < layout.margin_x_max
                        and w.x1 < layout.margin_right and not r.bold and not r.italic):
                    margin.append(w)
            words = [w for w in words if w not in margin]
        # --- rows -------------------------------------------------------------------------------
        cells = pno in layout.table_pages
        if cells:
            table_pages.append(pno)
        if words:
            body_box[pno] = (min(w.x0 for w in words), max(w.y1 for w in words))
        if not flat:
            ex["heading_overprints"] += _claim_headings(words, prs)
        table_entries: list[tuple[str, list[Word]]] = []
        row_of: dict[int, list[int]] = {}  # id of a table row's words -> the lines of its table
        if layout.read_tagged_tables:
            if tagged is None:
                tagged = TaggedTables(pdf_path)
            # (a tagged table of one column is a box, and one with a paragraph number in a cell is the text itself set in
            # cells: neither is a data table)
            cut = [t for t in tagged.cut(pno - 1, words) if t.is_data(number_rx)]
            taken = set().union(*(t.words for t in cut))
            words = [w for w in words if id(w) not in taken]
            for table in cut:
                for _, cell_words in table.rows:
                    ws = [w for c in cell_words for w in c]
                    table_entries.append((" | ".join(" ".join(w.text for w in c) for c in cell_words), ws))
                own = table_entries[-len(table.rows):]
                cell_tables.setdefault(pno, []).append((min(w.y0 for _, ws in own for w in ws), max(w.y1 for _, ws in own for w in ws), []))
                row_of.update({id(ws): cell_tables[pno][-1][2] for _, ws in own})
            if table_entries:
                if pno not in table_pages:
                    table_pages.append(pno)
        rows = _rows(words)
        # a chapter / annex heading: the declared number of rows at the top, one line
        head_n = layout.heading_rows.get(pno, 0)
        joined: list[tuple[str, list[Word]]] = []
        if head_n:
            top = rows[:head_n]
            joined.append((" ".join(_join(r, False) for r in top), [w for r in top for w in r]))
            rows = rows[head_n:]
        for r in rows:
            joined.append((_join(r, cells), r))
        for entry in table_entries:  # the cell-read table rows go in by height among the page's other rows
            y = min(w.y0 for w in entry[1])
            at = next((i for i, (_, ws) in enumerate(joined) if ws and min(w.y0 for w in ws) > y), len(joined))
            joined.insert(at, entry)
        number_rows: list[tuple[float, str]] = []
        kept_rows = []
        for text, ws in joined:
            if re.fullmatch(r"_{5,}", text):
                ex["footnote_rules"] += 1  # the printed rule above a footnote block
            else:
                kept_rows.append((text, ws))
        joined = kept_rows
        for i, (text, ws) in enumerate(joined):
            if not flat:
                for spaced in layout.spaced_numbers:
                    if text.startswith(spaced + " "):
                        fixed = spaced.replace(" ", "")
                        repairs.append((spaced, fixed))
                        text = fixed + text[len(spaced):]
                        break
            if layout.join_ordinals:
                text = _ORDINAL.sub(lambda m: repairs.append((m.group(0), m.group(1) + m.group(2))) or m.group(1) + m.group(2), text)
            idx = len(lines)
            if id(ws) in row_of:
                row_of[id(ws)].append(idx)
            lines.append(text)
            page_of.append(pno)
            if head_n and i == 0:
                if layout.typed_headings:
                    levels[idx] = 1
            elif flat or any(text.startswith(x) for x in layout.inert_line_starts):
                no_marker.add(idx)
            else:
                m = number_rx.match(text.split(" ", 1)[0])
                if m and m.group(0) == text.split(" ", 1)[0] and ws[0].x0 < 200:
                    number_rows.append((sum(w.cy for w in ws[:1]), m.group(0)))
                    previous_number = m.group(0).rstrip(".")
                else:
                    level = None if pno in layout.no_subheading_pages else _heading_level(ws, prs, layout)
                    prose = next((x for x in layout.not_headings if text.startswith(x)), None)
                    if level and prose:
                        seen_prose.add(prose)
                        level = None
                        prev_prose = (pno, idx, max(w.y1 for w in ws))
                    elif level and layout.prose_runs_on and layout.join_heading_rows and prev_prose and prev_prose[0] == pno and idx - 1 == prev_prose[1] \
                            and ws[0].y0 - prev_prose[2] < layout.join_heading_rows:
                        # a styled row set directly under a declared prose row is that prose running on, not a heading
                        level = None
                        prev_prose = (pno, idx, max(w.y1 for w in ws))
                    if level and layout.join_heading_rows and prev_head and prev_head[0] == pno and idx - 1 == prev_head[1] \
                            and ws[0].y0 - prev_head[2] < layout.join_heading_rows:
                        # the second row of a wrapped heading
                        lines.pop()
                        page_of.pop()
                        lines[-1] += " " + text
                        prev_head = (pno, idx - 1, max(w.y1 for w in ws))
                        continue
                    if level:
                        levels[idx] = level
                        prev_head = (pno, idx, max(w.y1 for w in ws))
            if flat and head_n and i == 0:
                no_marker.discard(idx)
        # --- attach each margin row to the paragraph number beside it ---------------------------
        for row in _rows(margin):
            text = _join(row, False)
            ex["margin_note_lines"] += 1
            cy = sum(w.cy for w in row) / len(row)
            if number_rows:
                near = min(number_rows, key=lambda nr: abs(nr[0] - cy) if nr[0] <= cy + 4 else abs(nr[0] - cy) + 400)
                margin_notes.setdefault(near[1].rstrip("."), []).append(text)
                margin_rows.append((pno, near[1].rstrip("."), text))
            else:
                orphans.append([pno, text])
                margin_rows.append((pno, None, text))

    if repairs:
        ex["word_repairs"] = len(repairs)
    body = JmlsgBody(lines=lines, exclusions=ex, word_repairs=repairs, footnotes=footnotes)
    body.heading_levels = levels
    body.no_marker_lines = frozenset(no_marker)
    body.footnote_pages = footnote_pages
    body.footnote_printed = footnote_printed
    body.table_pages = table_pages
    body.cell_tables = cell_tables
    body.pages = page_of
    body.margin_notes = margin_notes
    body.margin_orphans = orphans
    body.margin_rows = margin_rows
    body.body_box = body_box
    body.page_notes = page_notes
    if set(layout.not_headings) != seen_prose:
        raise ValueError(f"declared not_headings never seen as a bold/italic row: {sorted(set(layout.not_headings) - seen_prose)}")
    if len(footnotes) != layout.footnote_count:
        raise ValueError(f"{len(footnotes)} footnotes found, the layout declares {layout.footnote_count}")
    return body


def _footnote_zone(words: list[Word], runs: list[Run], layout: JmlsgLayout):
    """(y where the foot block starts, the number words that open each note) for one page."""
    numbers = []
    first_of_line: dict = {}
    for w in words:
        k = getattr(w, "line", None)
        if k not in first_of_line or w.x0 < first_of_line[k]:
            first_of_line[k] = w.x0
    for w in words:
        # a raised marker glued to the end of a word in the body ("credit19") is not the number that opens a note
        if layout.note_number_opens_line and w.x0 > first_of_line[getattr(w, "line", None)] + 1:
            continue
        if _NOTE_NUMBER.fullmatch(w.text) and w.x0 < layout.footnote_number_x and w.y0 > layout.footnote_zone_y:
            r = _style(w, runs)
            if r is not None and r.size <= layout.footnote_size_max:
                numbers.append(w)
    star = [w for w in words if "*" in w.text and len(w.text) <= 3 and w.x0 < layout.footnote_number_x + 20 and w.y0 > layout.star_zone_y
            or w.text.startswith("*") and w.x0 < layout.footnote_number_x + 20 and w.y0 > layout.star_zone_y]
    ys = [w.y0 - 5 for w in numbers + star]
    return (min(ys) if ys else None), numbers


def _claim_headings(words: list[Word], runs: list[Run]) -> int:
    """A section heading that overprints the last line of a paragraph: poppler then builds its lines from words of
    both, and no ordering of those lines reads either text whole. The heading's words are claimed by matching
    the printed bold/italic run token by token (it is the document's own record of what the heading says) and
    given a line of their own, read after the words that were not claimed. Only a heading poppler FRAGMENTED
    (its words spread over several lines, or sharing a line with other words) is touched. Returns how many."""
    n = 0
    for r in runs:
        if not (r.bold or r.italic) or r.x0 > 100:
            continue
        tokens = r.text.split()
        if len(tokens) < 2:
            continue
        cand = sorted((w for w in words if abs(w.cy - r.cy) < 4 and r.x0 - 1.5 <= w.x0 and w.x1 <= r.x1 + 1.5),
                      key=lambda w: w.x0)
        claimed, i = [], 0
        for w in cand:
            if i < len(tokens) and w.text == tokens[i]:
                claimed.append(w)
                i += 1
        if i != len(tokens):
            continue
        # fragmented only when a word that is NOT the heading shares a poppler line with it AND sits across the
        # heading's own span (a bullet glyph, a section number beside it, or a heading poppler split into two
        # lines, is not that)
        line_ids = {w.line for w in claimed}
        shared = [w for w in words if w.line in line_ids and w not in claimed and any(c.isalnum() for c in w.text)
                  and abs(w.cy - r.cy) < 4 and any(w.x0 < c.x1 and w.x1 > c.x0 for c in claimed)]
        if not shared:
            continue
        n += 1
        for w in claimed:
            w.line = 100000 + n
            w.late = True
    return n


def _heading_level(ws: list[Word], runs: list[Run], layout: JmlsgLayout) -> int | None:
    """A whole row set in bold (or italic), starting at the left margin of the section titles."""
    if ws[0].x0 > 100 or len(ws) > layout.heading_max_words:
        return None
    styled = [_style(w, runs) for w in ws]
    if any(r is None for r in styled):
        return None
    if all(r.bold for r in styled) or all(r.italic for r in styled):
        return 2
    return None
