"""Where each served unit lands on a second engine's reading of the same pages.

ADVISORY: what it finds is a warning (LandingWarning, `Landing.problems`), never a failure of the gate or the suite.

The fidelity gate (common/invariants.py) and the ordered word check (common/ordered.py) both pass a fault
this module exists to see: the RIGHT words under the WRONG unit. Move a unit's boundary by a few words and
the joined token stream does not change, so neither the multiset of words nor their order can tell. The fault
is real: FG24/6's consultation questions were served on the end of the paragraph before them, and the
same shape occurred in EBA and ESMA closing paragraphs, lettered lists and roman points.

What a poppler reading does know is where its printed lines begin (`*.poppler-sequence.txt` holds one poppler
line per file line; see scripts/diff_guidance_vs_poppler.py --relayout). A paragraph or a point starts a line;
a paragraph that ends mid-line is followed by something else on that line. So, with the served stream aligned
to the reference in order (difflib, as common/ordered.py does):

  start      the first words of each unit are found in the reference, and the first word of the unit
             stands at the start of a poppler line
  end        the last words are found, in order (poppler does not always break a line where a unit ends:
             ESMA's layout reading runs a paragraph number on after the line above it)
  gaps       (the -layout reading only) a unit is one printed block: poppler prints no blank line inside it
  order      every unit starts after the one before it, and ends after it starts
  interior   no marker that would be the NEXT of the markers units open with (`13.` after `12.`, `Q2:`
             after `Q1:`) begins a poppler line INSIDE a unit: it opens a unit the parse did not make
  lists      a run of three or more markers at line starts that count on (`a)` `b)` `c)`, `3.` `4.` `5.`) is
             declared as served units, every one. A list the scheme does not declare is text folded into the
             unit above it

WHAT A CLEAN RUN DOES NOT PROVE
  * Units are located by the alignment, so a unit none of whose first or last few words align (a table
    row read in another order, a declared artefact) is counted as unlocated, not checked. `Landing.unlocated`
    says how many; a test should pin it.
  * A boundary moved by WHOLE poppler lines (a paragraph that ends at a line end and a next one that
    starts at one) is not seen by start/end; only a marker at the head of the moved line is (interior,
    lists). A moved run of plain prose lines with no marker is invisible here, as it is to every check
    that reads the same words in the same order.
  * The reference is poppler's reading with the declared exclusions removed (headings, furniture,
    footnotes): a line start the removal changed is a line start by that reading.
"""

import difflib
import re
from dataclasses import dataclass, field

from common.ordered import _drawn_key_ids, _find, norm

WINDOW = 5

# A marker as printed at the head of a line: "12." "2.12" "a)" "(i)" "iv." "Q2:" "(3)".
_MARKER = re.compile(r"^(?:\((?P<p>[A-Za-z0-9]{1,4})\)|(?P<n>\d+(?:\.\d+)+)|(?P<d>[A-Za-z0-9]{1,4})(?P<t>[.):]))$")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


@dataclass(frozen=True)
class Unit:
    id: str
    first: int  # index of its first token in the served stream
    last: int   # index of its last token (inclusive)


@dataclass
class Reference:
    tokens: list[str]
    line_starts: set[int]  # indexes into tokens
    gap_starts: set[int] = field(default_factory=set)  # line starts that follow a blank line (a visual block break)

    def line_end(self, i: int) -> bool:
        """Is token i the last on its poppler line?"""
        return i + 1 >= len(self.tokens) or (i + 1) in self.line_starts


def poppler_lines(text: str, drop=()):
    """Yield words and same-page gaps. The ESMA running header is page furniture."""
    for page in text.split("\f"):
        first, blank = True, False
        for line in page.split("\n"):
            words = line.split()
            if not words:
                blank = True
                continue
            kept = [w for w in words if w not in drop]
            if not kept:
                continue
            yield kept, blank and not first
            if words != ["ESMA", "PUBLIC", "USE"]:
                first = False
            blank = False


def read_reference(text: str, drop=()) -> Reference:
    tokens: list[str] = []
    starts: set[int] = set()
    gaps: set[int] = set()
    for words, gap in poppler_lines(text, drop):
        starts.add(len(tokens))
        if gap:
            gaps.add(len(tokens))
        tokens.extend(words)
    return Reference(tokens, starts, gaps)


def served_stream(data: dict, bullet_digit_keys: bool = False, drop: tuple[str, ...] = ()) -> tuple[list[str], list[Unit]]:
    """The served words in reading order, as common.ordered.served_tokens reads them, and the units
    (paragraph, point, trailing text) with the span each occupies. `bullet_digit_keys`: a digit key is a
    bullet the PDF prints as "•" (ESMA). `drop`: separators that are ours, not the document's (" | ")."""
    toks: list[tuple[str, int]] = []  # (token, unit index)
    spans: list[list] = []  # [id, first, last] while building

    def emit(unit_id: str, *parts: str):
        words = [w for w in " ".join(parts).split() if w not in drop]
        if not words:
            return
        spans.append([unit_id, len(toks), len(toks) + len(words) - 1])
        toks.extend((w, len(spans) - 1) for w in words)

    drawn = _drawn_key_ids(data)  # points whose letter the extractor restored: the PDF draws it, the reference has no token

    def walk(node, head=""):
        key = "" if node.get("id") in drawn else node.get("key") or ""
        if bullet_digit_keys and key.isdigit():
            key = "•"
        emit(node.get("id"), head, key, node.get("text") or "")
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)
        if node.get("trailing_text"):
            emit(f"{node.get('id')}:trailing", node["trailing_text"])

    for art in data["articles"]:
        for p in art["paragraphs"]:
            walk(p, p.get("number") or "")
    # standalone punctuation belongs to the word before it, as in the reference
    merged: list[tuple[str, int]] = []
    for t, u in toks:
        if merged and re.fullmatch(r"[,.;:)]+", t):
            merged[-1] = (merged[-1][0] + t, merged[-1][1])
        else:
            merged.append((t, u))
    # re-index the spans onto the merged stream
    first: dict[int, int] = {}
    last: dict[int, int] = {}
    for i, (_, u) in enumerate(merged):
        first.setdefault(u, i)
        last[u] = i
    units = [Unit(spans[u][0], first[u], last[u]) for u in sorted(first)]
    return [t for t, _ in merged], units


def marker(token: str):
    """(family, value) for a marker-shaped token, else None. Value may be ambiguous between a letter and a
    roman numeral ("i)"), so it is a tuple of the values it can have."""
    m = _MARKER.match(token)
    if not m:
        return None
    if m["n"]:
        return ("dotted", (int(m["n"].split(".")[-1]),), m["n"].rsplit(".", 1)[0])
    body = m["p"] or m["d"]
    style = "(" if m["p"] else m["t"]
    if body.isdigit():
        return (f"num{style}", (int(body),), "")
    q = re.fullmatch(r"([A-Z])(\d+)", body)
    if q:
        return (f"{q.group(1)}{style}", (int(q.group(2)),), "")
    values = []
    if len(body) == 1 and body.isalpha():
        values.append(ord(body.lower()) - 96)
    if body.isalpha() and all(c in _ROMAN for c in body.lower()):
        total = 0
        for c, nxt in zip(body.lower(), body.lower()[1:] + " "):
            v = _ROMAN[c]
            total += -v if nxt in _ROMAN and _ROMAN[nxt] > v else v
        values.append(total)
    return (f"alpha{style}", tuple(values), "") if values else None


_BULLETS = ("•", "◦", "▪", "●", "–")


def _runs(ref: Reference, min_run: int, numeral_then_bullet: bool = False):
    """Maximal runs of markers at line starts that each count on from the one before, per family.
    `numeral_then_bullet`: a numeral printed beside a bullet ("1. • text") is the PDF's own list counter, not a marker."""
    by_family: dict[tuple, list[tuple[int, tuple]]] = {}
    for p in sorted(ref.line_starts):
        mk = marker(ref.tokens[p])
        if mk and numeral_then_bullet and ref.tokens[p + 1:p + 2] and ref.tokens[p + 1] in _BULLETS:
            continue
        if mk:
            by_family.setdefault((mk[0], mk[2]), []).append((p, mk[1]))
    for lines in by_family.values():
        run: list[int] = []
        prev: tuple = ()
        for p, vals in lines:
            if run and any(v == pv + 1 for v in vals for pv in prev):
                run.append(p)
            else:
                if len(run) >= min_run:
                    yield run
                run = [p]
            prev = vals
        if len(run) >= min_run:
            yield run


class LandingWarning(UserWarning):
    """Raised through warnings.warn only: the landing check is advisory. The bar for guidance is every word in order
    and the right top-level sections (common/sections.py); where a paragraph or point starts is best effort."""


@dataclass
class Landing:
    problems: list[str] = field(default_factory=list)
    units: int = 0
    starts_checked: int = 0
    ends_checked: int = 0
    unlocated: int = 0  # units none of whose first or last words is in the reference (also a problem)
    end_unaligned: int = 0  # units whose last words are not in the reference (a table, a number read elsewhere)
    in_tables: int = 0  # units that start inside a declared table block
    start_unaligned: int = 0  # units whose first word is not where the reference has it (a number poppler reads elsewhere)

    def __bool__(self):  # truthy when there are problems, as a list of problems is
        return bool(self.problems)


def _quoted(tokens: list[str]) -> list[bool]:
    """Which tokens sit inside a ‘quotation’ (an amending guideline quotes the text it inserts, lists and
    numbering included: those markers belong to the quoted document, not to this one)."""
    depth, out = 0, []
    for t in tokens:
        if t.startswith("‘"):
            depth += 1
        out.append(depth > 0)
        if depth and re.search(r"’[.,;:)]*$", t):
            depth -= 1
    return out


def _span(tokens: list[str], first: str, last: str):
    """[i, j) of the block that opens with the words `first` and closes with `last`, or None."""
    f, l = [norm(w) for w in first.split()], [norm(w) for w in last.split()]
    n = [norm(t) for t in tokens]
    i = _find(n, f)
    j = _find(n, l, max(i, 0)) if i >= 0 else -1
    return (i, j + len(l)) if i >= 0 and j >= 0 else None


def align(served: list[str], ref: Reference) -> dict[int, int]:
    """served index -> reference index, for every word that sits in a matching block of the in-order alignment
    (difflib on the normalised words, as common.ordered does)."""
    sm = difflib.SequenceMatcher(None, [norm(t) for t in ref.tokens], [norm(t) for t in served], autojunk=False)
    at: dict[int, int] = {}
    for r, s, n in sm.get_matching_blocks():
        for d in range(n):
            at[s + d] = r + d
    return at


def check_landing(served: list[str], units: list[Unit], ref: Reference, *, window: int = WINDOW,
                  tables=(), mid_line_starts: tuple[str, ...] = (), declared_lists: tuple[str, ...] = (),
                  declared_interior: tuple[str, ...] = (), line_prefix: tuple[str, ...] = (), numeral_then_bullet: bool = False, block_gaps: bool = False,
                  gap_units: tuple[str, ...] = (), min_run: int = 3, at: dict[int, int] | None = None) -> Landing:
    """Check where each unit lands on the reference. Every exemption is a unit id or a marker token the
    caller names, with the reason written beside it; none is a pattern.

    `at`: the alignment from `align(served, ref)`, if the caller already has it (it is the slow part).
    `tables`: (first words, last words[, ...]) of blocks poppler reads in another order, as common.ordered
    takes them. A unit that starts inside one is not located, and no marker inside one is read as a list.
    `mid_line_starts`: unit ids allowed to begin inside a poppler line.
    `declared_interior`: marker tokens ("4.") allowed to begin a line inside a unit (a cross-reference
    wrapped at a number).
    `declared_lists`: "<unit id>:<first marker>" of a run of markers that is not served as units on purpose
    (a list in a table cell, a form); the unit is the one that holds the first unserved marker.
    `numeral_then_bullet`: a marker followed on its line by a bullet glyph ("1. • text") is the PDF's own list
    counter set beside a bullet, not a numbered list (the FCA Financial Crime Guide).
    `line_prefix`: words a document prints before a unit's number on the same line ("FCG" before "1.1.1").
    `block_gaps`: the reference keeps poppler's blank lines (the -layout reading, where a blank line is a
    paragraph gap); no unit may then contain one. `gap_units`: unit ids that may (a table row whose cells
    are set apart, a heading-less list).
    """
    out = Landing(units=len(units))
    if at is None:
        at = align(served, ref)
    ref_blocks, served_blocks = [], []
    for first, last, *_ in tables:
        r_span, s_span = _span(ref.tokens, first, last), _span(served, first, last)
        if r_span and s_span:
            ref_blocks.append(r_span)
            served_blocks.append(s_span)
        else:
            out.problems.append(f"table block {first!r}..{last!r} not found on both sides")
    in_ref_table = lambda r: any(i <= r < j for i, j in ref_blocks)
    in_served_table = lambda s: any(i <= s < j for i, j in served_blocks)
    quoted = _quoted(ref.tokens)

    prev_start = -1
    unaligned_keys: set[str] = set()  # first words of units poppler prints somewhere else
    start_positions: dict[int, str] = {}  # reference index of a unit's first word -> unit id
    for u in units:
        if in_served_table(u.first):
            out.in_tables += 1
            continue
        head = next((i for i in range(u.first, min(u.first + window, u.last + 1)) if i in at), None)
        tail = next((i for i in range(u.last, max(u.last - window, u.first - 1), -1) if i in at), None)
        if head is None and tail is None:
            out.unlocated += 1
            out.problems.append(f"{u.id}: none of its first or last {window} words is in the reference")
            continue
        if tail is None:
            out.end_unaligned += 1
        if head is not None:
            r = at[head]
            if r <= prev_start:
                out.problems.append(f"{u.id}: starts at reference word {r}, not after the previous unit's start ({prev_start})")
            prev_start = r
            if head != u.first:
                out.start_unaligned += 1
                unaligned_keys.add(norm(served[u.first]))
            else:
                start_positions[r] = u.id
                out.starts_checked += 1
                k = r
                while k not in ref.line_starts and k > 0 and ref.tokens[k - 1] in line_prefix:
                    k -= 1
                if k not in ref.line_starts and u.id not in mid_line_starts:
                    ctx = " ".join(ref.tokens[max(0, r - 6):r]) + " <<" + " ".join(ref.tokens[r:r + 4]) + ">>"
                    out.problems.append(f"{u.id}: does not start at the start of a poppler line: ...{ctx}")
        if tail is not None:
            out.ends_checked += tail == u.last
            if head is not None and at[tail] < at[head]:
                out.problems.append(f"{u.id}: ends at reference word {at[tail]}, before it starts ({at[head]})")

    # the markers the document opens its units with, in order: a marker at a line start INSIDE a unit that is
    # the next one of such a sequence is a unit the parse did not open
    opened = sorted((r, marker(ref.tokens[r])) for r in start_positions if marker(ref.tokens[r]))
    interior = {}
    for u in units:
        for s in range(u.first + 1, u.last + 1):
            if s in at:
                interior[at[s]] = u.id
    for r in sorted(ref.line_starts):
        tok = ref.tokens[r]
        mk = marker(tok)
        if r not in interior or not mk or quoted[r] or in_ref_table(r) or tok in declared_interior:
            continue
        prior = [m for p, m in opened if p < r and (m[0], m[2]) == (mk[0], mk[2])]
        if prior and any(v + 1 == w for v in prior[-1][1] for w in mk[1]):
            out.problems.append(f"{interior[r]}: marker {tok!r}, the next after {ref.tokens[max(p for p, m in opened if p < r and (m[0], m[2]) == (mk[0], mk[2]))]!r}, "
                                f"begins a poppler line inside this unit (...{' '.join(ref.tokens[max(0, r - 4):r])} <<{' '.join(ref.tokens[r:r + 5])}>>)")
    # a unit made of two printed blocks: closing words after a list, a next paragraph with no number of its own
    if block_gaps:
        for u in units:
            if u.id in gap_units or in_served_table(u.first):
                continue
            for s_ in range(u.first + 1, u.last + 1):
                r = at.get(s_)
                if r in ref.gap_starts and not in_ref_table(r) and not quoted[r]:
                    out.problems.append(f"{u.id}: poppler prints a blank line before {' '.join(ref.tokens[r:r + 5])!r}, "
                                        f"inside this one unit (two blocks served as one): ...{' '.join(ref.tokens[max(0, r - 4):r])}")
    # a list of three or more that counts on, at line starts, is served as units or declared
    for run in _runs(ref, min_run, numeral_then_bullet):
        run = [p for p in run if not quoted[p] and not in_ref_table(p)]
        missing = [ref.tokens[p] for p in run if p not in start_positions and norm(ref.tokens[p]) not in unaligned_keys]
        if not (len(run) >= min_run and missing):
            continue
        first_missing = next(p for p in run if p not in start_positions and norm(ref.tokens[p]) not in unaligned_keys)
        holder = interior.get(first_missing, "no served unit")
        if f"{holder}:{ref.tokens[first_missing]}" not in declared_lists:
            where = sorted({interior.get(p, "no served unit") for p in run if p not in start_positions})
            out.problems.append(f"list of {len(run)} markers from {ref.tokens[run[0]]!r} at line starts is not served "
                                f"as units (not units: {missing}; all inside {where}; to declare it: "
                                f"{holder + ':' + ref.tokens[first_missing]!r}): "
                                f"{' '.join(ref.tokens[max(0, run[0] - 5):run[0] + 6])}")
    return out
