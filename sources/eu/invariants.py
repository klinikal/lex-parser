"""The gate for a parsed EUR-Lex document: `check_eu_document(source_html, document)`.

It reads the source HTML with a deliberately dumb reader that shares nothing with the parsers (`core.py`,
`points.py`, `annexes.py`, `consolidated.py`): it walks the body in document order and takes the text of every
element, whatever its tag (`p`, `td`, `span`, a bare `div`). A recital, an article or an annex is the `div` the
source gives that id; its words, in order, are compared with the words of the served unit (title, paragraphs,
points, sub-points, trailing text, annex parts and data tables). Every source word must be served, every served
word must come from the source, and the units must come in source order.

What the source holds that is not served is declared, structural and counted, never skipped silently
(`report["excluded_words"]`, written into the document as `source_check`):

* footnote bodies (`oj-note`, `footnote`): the call marker "(1)" in the text is served, the note is not;
* amendment markers (`modref`: ▼M1 ...): not text of the law, carried as `amendments`;
* a unit's own heading ("Article 6", "ANNEX I") and its list markers ("(a)", "1."): structure, served as
  `number` / `key` / `id` and checked against them rather than compared as words;
* glyph tokens (a bullet dash, a form tick box, the " / " the parser puts between table rows) and the
  quotation marks round quoted text: dropped from both sides alike;
* captions of annex data tables (`oj-ti-tbl`): the table is served, its caption is not;
* the frame of the Official Journal page: header, title, preamble, chapter and section headings, signature.
  Identified by class and position (outside every unit); any other text outside a unit, or text between two
  articles or two recitals that is not a heading, is a problem;
* images: a formula printed as a picture has no text. Allowed only where the document declares it.

A declared exclusion the source does not hold is a problem too. What the gate cannot see is in the README.
"""

import re
from collections import Counter
from difflib import SequenceMatcher

from bs4 import BeautifulSoup, Comment, NavigableString

_UNIT_RE = re.compile(r"^(rct_\d+|art_\d+[a-z]*|anx_[IVXLCDM\d]+)$")
_PARAGRAPH_ID_RE = re.compile(r"^\d{3}\.\d{3}$")
_BLOCK = frozenset(
    "p div table tbody thead tfoot tr td th li ul ol dl dt dd br hr caption blockquote h1 h2 h3 h4 h5 h6".split()
)
_SKIP_TAGS = frozenset({"script", "style", "head"})
_EXCLUDED_CLASSES = {"oj-note": "footnote bodies", "footnote": "footnote bodies", "modref": "amendment markers"}
_ARTICLE_HEADING = {"oj-ti-art", "title-article-norm"}
_CAPTION = "oj-ti-tbl"
# Text outside every unit: only these classes are the page frame; chapter and section headings are the only
# frame text that may sit between two articles or two recitals.
_HEADING_FRAME = re.compile(r"^(oj-ti-section|oj-ti-grseq|title-division|title-gr-seq)")
_FRAME = re.compile(
    r"^(oj-hd-|oj-doc-ti$|oj-signatory$|oj-normal$|oj-final$|reference$|disclaimer$|arrow$|title-doc-|hd-|toc-|"
    r"title-fam-|norm$|normal$|p$|table$|body$)|^(oj-ti-section|oj-ti-grseq|title-division|title-gr-seq)"
)
_MARKER_RE = re.compile(r"^(?:[☐□]\s*)?[‘“'\"]?\(?[0-9A-Za-z]{1,10}[.)]?[’”'\"]?$|^[—–-]$")
_GLYPHS = frozenset({"—", "–", "‒", "☐", "□", "/"})
_QUOTES = "‘’‛“”\"'"
_NUMBER_RE = re.compile(r"^[‘’“”'\"]?\d+\.$")
_ANNEX_LABEL_RE = re.compile(r"^annex(?: ([ivxlcdm]+|\d+))?$", re.I)

# Documents that declare an exclusion by product decision: the check fails if the source does not hold it.
DECLARED_EXCLUSIONS = {"32024R1503": ("images",)}  # Article 5 formula is an embedded picture (status partial)


def _classes(el):
    return el.get("class") or []


def _text(el):
    return " ".join(el.get_text().split())


def _clean(words):
    """Glyph tokens dropped and quotation marks trimmed from the edges of a word, on both sides alike."""
    return [w.strip(_QUOTES) or w for w in words if w not in _GLYPHS]


def _first_row_cells(table):
    rows = [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]
    return rows, (rows[0].find_all("td", recursive=False) if rows else [])


def _is_point_table(table):
    """An unclassed table whose first row is two cells (or an empty spacer and two): what a lettered or
    numbered point looks like. Anything else in an annex is a data table."""
    if _classes(table):
        return False
    _rows, cells = _first_row_cells(table)
    return len(cells) == 2 or (len(cells) == 3 and not _text(cells[0]))


class _Source:
    """Words of the source by unit, and what was left out and why."""

    def __init__(self):
        self.prose = {}  # unit id -> words
        self.tabled = {}  # annex id -> words inside item tables / lists (served as items)
        self.data = {}  # unit id -> words of its annex data tables
        self.order = []
        self.headings = {}
        self.excluded = Counter()
        self.frame = Counter()
        self.images = 0
        self.problems = []
        self._run = []
        self._sink = ("frame", "body")
        self._expect_number = False
        self._quoted = 0  # inside another act's quoted text
        self._data = 0  # inside an annex data table
        self._gap = Counter()
        self._last_kind = None

    # -- sinks ---------------------------------------------------------------------------------
    def _flush(self):
        if not self._run:
            return
        words = "".join(self._run).split()
        self._run = []
        if not words:
            return
        kind, key = self._sink
        if self._expect_number:
            self._expect_number = False
            if kind in ("unit", "tabled") and _NUMBER_RE.match(words[0]):
                self.excluded["list markers and paragraph numbers"] += 1
                words.pop(0)
        if kind in ("unit", "data", "tabled"):
            self.excluded["glyph tokens (bullet dashes, tick boxes, row separators)"] += sum(w in _GLYPHS for w in words)
            self.excluded["words with quotation marks trimmed"] += sum(
                1 for w in words if w not in _GLYPHS and w.strip(_QUOTES) != w
            )
            {"unit": self.prose, "data": self.data, "tabled": self.tabled}[kind][key].extend(_clean(words))
        elif kind == "heading":
            self.headings.setdefault(key, []).extend(words)
        elif kind == "marker":
            self.excluded["list markers and paragraph numbers"] += len(words)
        elif kind == "excluded":
            self.excluded[key] += len(words)
        else:
            self.frame[key] += len(words)
            self._gap[key] += len(words)

    def _enter(self, sink):
        self._flush()
        self._sink = sink

    # -- walk ----------------------------------------------------------------------------------
    def read(self, soup):
        self._walk(soup.body or soup, None)
        self._flush()
        return self

    def _begin_unit(self, unit_id):
        kind = unit_id.split("_")[0]
        if kind == self._last_kind and kind in ("rct", "art"):
            for key, words in self._gap.items():
                if not _HEADING_FRAME.match(key):
                    self.problems.append(
                        f"{words} word(s) of '{key}' text between two {kind} units, before {unit_id}, are outside every unit"
                    )
        self._gap = Counter()
        self._last_kind = kind
        if unit_id in self.prose:
            self.problems.append(f"source has two units with id {unit_id}")
        self.prose[unit_id] = []
        self.data[unit_id] = []
        self.tabled[unit_id] = []
        self.order.append(unit_id)

    def _walk(self, node, unit):
        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                self._run.append(str(child))
                continue
            name = child.name
            if name in _SKIP_TAGS:
                continue
            if name in _BLOCK:
                self._flush()
            classes = set(_classes(child))
            previous = self._sink
            inner = unit
            quoted = data = False
            excluded = next((_EXCLUDED_CLASSES[c] for c in classes if c in _EXCLUDED_CLASSES), None)

            if excluded:
                self._enter(("excluded", excluded))
            elif unit is None and name == "div" and _UNIT_RE.match(child.get("id") or ""):
                inner = child["id"]
                self._begin_unit(inner)
                self._sink = ("unit", inner)
            elif unit is not None:
                direct = node.get("id") == unit
                own_paragraph = (
                    direct and name == "div" and unit.startswith("art_")
                    and bool(_PARAGRAPH_ID_RE.match(child.get("id") or ""))
                    and child["id"].startswith(f"{int(unit[4:]):03d}." if unit[4:].isdigit() else "?")
                )
                if name == "img":
                    self.images += 1
                quoted = (
                    name == "div" and bool(child.get("id") or child.get("style"))
                    and not own_paragraph and "eli-title" not in classes
                )
                if own_paragraph or (unit.startswith("anx_") and direct and name == "div" and not classes and child.get("style")):
                    self._flush()
                    self._expect_number = True  # a numbered paragraph / annex item: its own "1." is the number
                if direct and name == "p" and (
                    classes & _ARTICLE_HEADING or "title-annex-1" in classes
                    or ("oj-doc-ti" in classes and not self.prose[unit] and not self.headings.get(unit)
                        and _ANNEX_LABEL_RE.match(_text(child)))
                ):
                    self._enter(("heading", unit))
                elif unit.startswith("anx_") and not self._data and name == "table" and not _is_point_table(child):
                    data = True
                    self._enter(("data", unit))
                elif unit.startswith("anx_") and not self._data and self._sink[0] == "unit" and (
                    name == "table" or (name == "div" and (classes & {"grid-list"} or (not classes and child.get("style"))))
                ):
                    self._enter(("tabled", unit))  # an item list: served as items, apart from the annex's loose prose
                elif (unit.startswith("anx_") and not self._data and name == "p" and _CAPTION in classes
                      and self._caption_of_data_table(child)
                      and not self._is_title_caption(child)):
                    self._enter(("excluded", "captions of annex data tables"))
                elif self._is_class_marker(child, classes, unit) or (
                    not self._quoted and not self._data and self._is_marker_cell(child)
                ):
                    self._enter(("marker", unit))
            elif name in ("p", "table"):
                key = (_classes(child)[0] if _classes(child) else "p") if name == "p" else "table"
                self._enter(("frame", key))
                if not _FRAME.match(key):
                    self.problems.append(f"text outside every unit in an undeclared '{key}' element: {_text(child)[:60]!r}")

            self._quoted += quoted
            self._data += data
            self._walk(child, inner)
            if name in _BLOCK:
                self._flush()
            self._quoted -= quoted
            self._data -= data
            if self._sink is not previous:
                self._flush()
                self._sink = previous

    @staticmethod
    def _is_title_caption(p):
        """A caption printed straight after the lone "ANNEX N" heading is the annex's title, which is served."""
        before = p.find_previous_sibling(True)
        return before is not None and "oj-doc-ti" in _classes(before) and before.find_previous_sibling(True) is None

    @staticmethod
    def _caption_of_data_table(p):
        sibling = p.find_next_sibling(True)
        while sibling is not None and sibling.name == "p" and _CAPTION in _classes(sibling):
            sibling = sibling.find_next_sibling(True)
        return sibling is not None and sibling.name == "table" and not _is_point_table(sibling)

    @staticmethod
    def _is_class_marker(el, classes, unit):
        """Consolidated texts: a list column or dash term is a point key; `no-parag` is a paragraph number only
        for the article's own paragraph (a quoted paragraph from another act keeps its number as text)."""
        if classes & {"grid-list-column-1", "dlist-term"}:
            return True
        if "no-parag" in classes:
            grand = el.parent.parent if el.parent is not None else None
            return grand is not None and grand.get("id") == unit and _text(el)[:1] not in _QUOTES
        return False

    @staticmethod
    def _is_marker_cell(el):
        """The key cell of a one-row point table: `<td>(a)</td><td>text</td>`, a dash or a number too."""
        if el.name != "td" or el.parent is None or el.parent.name != "tr":
            return False
        table = el.parent.parent
        while table is not None and table.name != "table":
            table = table.parent
        if table is None or not _is_point_table(table):
            return False
        rows, _ = _first_row_cells(table)
        if len(rows) != 1:
            return False
        cells = el.parent.find_all("td", recursive=False)
        key = cells[1] if len(cells) == 3 else cells[0]
        return el is key and bool(_MARKER_RE.match(_text(el)))


def _point_words(points, out):
    for p in points:
        out.append(p.get("text") or "")
        _point_words(p.get("sub_points") or [], out)
        out.append(p.get("trailing_text") or "")


def _words(parts):
    return _clean(" ".join(parts).split())


def _served_units(document):
    """(id, prose words, item words, data-table words) for every served recital, article and annex, in served order."""
    for r in document.get("recitals", []):
        yield r["id"], _words([r.get("text") or ""]), [], []
    for a in document.get("articles", []):
        parts = [a.get("title") or ""]
        for p in a.get("paragraphs", []):
            parts.append(p.get("text") or "")
            _point_words(p.get("points") or [], parts)
            parts.append(p.get("trailing_text") or "")
        parts.append(a.get("trailing_text") or "")
        yield a["id"], _words(parts), [], []
    for a in document.get("annexes", []):
        loose, items = [a.get("title") or ""], []
        for part in a.get("parts", []):
            loose.extend([part.get("title") or "", part.get("trailing_text") or ""])
            _point_words(part.get("items") or [], items)
        yield a["id"], _words(loose), _words(items), _words(c for row in a.get("data_table") or [] for c in row)


def _served_ids(document):
    def points(items):
        for p in items:
            yield p["id"]
            yield from points(p.get("sub_points") or [])

    for r in document.get("recitals", []):
        yield r["id"]
    for a in document.get("articles", []):
        yield a["id"]
        for p in a.get("paragraphs", []):
            yield p["id"]
            yield from points(p.get("points") or [])
    for a in document.get("annexes", []):
        yield a["id"]
        for part in a.get("parts", []):
            yield from points(part.get("items") or [])


def _describe(source, served):
    """Where two word lists part, in words a reader can search for."""
    shown = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, source, served, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        context = " ".join(source[max(0, i1 - 4):i1])
        if i2 > i1:
            shown.append(f"source '{' '.join(source[i1:i2])[:80]}' not served after '{context}'")
        if j2 > j1:
            shown.append(f"served '{' '.join(served[j1:j2])[:80]}' not in source after '{context}'")
        if len(shown) >= 3:
            break
    return "; ".join(shown) or "same words, different order"


def _expected_heading(unit_id, document):
    for key in ("articles", "annexes"):
        for u in document.get(key, []):
            if u["id"] == unit_id:
                if key == "articles":
                    return ["article", u["number"]]
                return ["annex", *([u["roman"]] if u.get("roman") else [])]
    return None


def check_eu_document(source_html, document, declared=None):
    """Problems found comparing a parsed EUR-Lex document with its source HTML; [] means it passes."""
    return eu_source_check(source_html, document, declared)[0]


def eu_source_check(source_html, document, declared=None):
    """(problems, report). `report` says how many words were compared and which declared exclusions the source
    held, with their word counts. `declared` names exclusions this document is expected to hold (default: the
    ones `DECLARED_EXCLUSIONS` gives its CELEX)."""
    soup = source_html if hasattr(source_html, "find_all") else BeautifulSoup(source_html, "html.parser")
    source = _Source().read(soup)
    problems = list(source.problems)

    served = {u: lanes for u, *lanes in _served_units(document)}
    if source.order != list(served):
        missing = [u for u in source.order if u not in served]
        extra = [u for u in served if u not in source.prose]
        if missing:
            problems.append(f"{len(missing)} unit(s) in the source are not served: {', '.join(missing[:8])}")
        if extra:
            problems.append(f"{len(extra)} served unit(s) are not in the source: {', '.join(extra[:8])}")
        if not missing and not extra:
            problems.append("units are served in a different order from the source")

    compared = 0
    for unit_id in source.order:
        if unit_id not in served:
            continue
        for lane, mine, theirs in (
            ("", source.prose[unit_id], served[unit_id][0]),
            (" (item lists)", source.tabled[unit_id], served[unit_id][1]),
            (" (data tables)", source.data[unit_id], served[unit_id][2]),
        ):
            compared += len(mine)
            if mine != theirs:
                problems.append(f"{unit_id}{lane}: {_describe(mine, theirs)}")
        heading = _expected_heading(unit_id, document)
        printed = [w.strip(".,;:").casefold() for w in source.headings.get(unit_id, [])]
        if heading is not None and printed != [w.casefold() for w in heading]:
            problems.append(
                f"{unit_id}: printed heading {' '.join(source.headings.get(unit_id, []))!r} does not match the served number"
            )

    for dup, n in Counter(_served_ids(document)).items():
        if n > 1:
            problems.append(f"id {dup} is used {n} times")
    for r in document.get("recitals", []):
        if not (r.get("text") or "").strip() and source.prose.get(r["id"]):
            problems.append(f"{r['id']}: empty text but the source has words")

    if declared is None:
        declared = DECLARED_EXCLUSIONS.get(document.get("celex"), ())
    if "images" in declared and not source.images:
        problems.append("declared exclusion 'images' (a formula printed as a picture) is not in the source")
    if source.images and "images" not in declared:
        problems.append(f"{source.images} image(s) inside a unit, an undeclared exclusion: their content is not served")
    for name in declared:
        if name != "images" and not source.excluded.get(name):
            problems.append(f"declared exclusion {name!r} is not in the source")

    report = {
        "words_compared": compared,
        "excluded_words": {k: v for k, v in sorted(source.excluded.items()) if v},
        "frame_words": sum(source.frame.values()),
        "images": source.images,
    }
    return problems, report
