"""Body text of a narrative PDF (regulator guidelines, consultation papers).

Narrative documents have no machine-readable structure: EBA Guidelines are a
PDF whose "structure" is typography. This module does the first half of the
job and nothing else: pull the text of a declared body region out of the PDF,
with the page furniture removed by *declared* patterns and every removal
counted. Splitting that text into paragraphs and points is
`common/narrative.py`; the fidelity check is
`common/invariants.py::check_guidance_document`.

WHY pypdf's default mode, not layout mode. Layout mode was tried first and is
worse for this job: it pads lines with runs of 100+ spaces and scrambles
words that straddle a gap ("credit a          nd financial", "policies
controls ... credit a nd financial"), so a paragraph of EBA/GL/2022/15 reads
differently from the PDF. The default mode returns clean sentences. What
layout mode adds (indentation) is not needed: nesting is decided by the
printed markers, not by how far they are indented.

THREE THINGS THIS CLEANS, ALL COUNTED IN `NarrativeBody.exclusions`:

  * page furniture   running header, page-number line, footnote text block
  * footnote markers superscripts come out of pypdf as bare numbers glued to
                     or floating next to the word ("Directive19", "2015/849
                     10 to onboard"); each is removed and the run FAILS if a
                     page's footnote number is not found exactly once
  * split words      the PDF's kerning leaves "a r emote", "intern al",
                     "staf f". A pair of fragments is rejoined only when the
                     joined word is one the document itself uses elsewhere
                     and at least one fragment is not a word on its own.
                     Every repair is recorded (`word_repairs`) so a wrong
                     join is visible, not silent.

TWO WAYS TO READ A PAGE. The default reads the text pypdf returns and removes
furniture and footnote markers by the SHAPE of the line (EBA's PDFs). A layout
that sets `positional_footnotes` reads each text operand with its effective
size and position instead (`common/pdf_ops.py`): the body size, footnote size
and line pitch are derived from the document, the page number comes from the
PDF's own page-number artifact, a footnote marker is a number smaller than the
footnote text paired with its footnote by position, and `tables="tagged"` takes
table rows from the PDF's structure tree. The first path's output is
byte-identical to what it was before the second existed.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from common.pdf_ops import read_page, render
from common.pdf_tags import tagged_tables


# Short words that are real words, so a fragment equal to one of these is
# never treated as a stray fragment. Overridable per layout.
COMMON_SHORT_WORDS = frozenset(
    "a an as at be by do if in is it me my no of on or so to up us we "
    "am he i".split()
)

_WS = re.compile(r"\s+")
# A footnote line is its number, then the text: usually after a space, but
# EBA/GL/2019/02's footnote 48 is printed "48See also ..." with none.
_FOOTNOTE_GAP = r"(?:\s+|(?=[A-Z]))"
_TOKEN_CORE = re.compile(r"^[^\w]*(.*?)[^\w]*$")


@dataclass(frozen=True)
class PdfLayout:
    """Everything publisher-specific about reading a PDF's body, declared."""

    first_page: int  # 1-based, inclusive
    last_page: int
    header_patterns: tuple[str, ...]  # full-line regexes, removed on every page
    page_number_pattern: str = r"\d+"  # the line right after the header
    # Read each page by position instead of by line shape (see
    # `_positional_page`). Opt-in: the default is the text rule EBA's PDFs use,
    # and its output is byte-identical to before this option existed.
    positional_footnotes: bool = False
    # The printed page number is the PDF page number plus this (positional
    # layouts read it from the PDF's own page-number artifact and check it).
    page_number_offset: int = 0
    # "tagged": table rows come from the PDF's structure tree, one row per
    # TR with its cells joined by " | ", and fail if the PDF has no tree.
    # "geometry": for a tree that tags a table by column, not by row: the tree
    # says which cell a piece of text is in, text positions say where the rows are.
    tables: str | None = None
    # How many lines of tagged furniture other than the page number the region has
    # (a running header or footer line), read off the PDF; the gate compares it with
    # what the extraction removed, as it compares header patterns for text layouts.
    furniture_lines: int = 0
    # Footnote references set in the body's own type (a plain "5" after a word) rather than as
    # superscripts: a footer number with no small body-side partner takes, as its partner, the
    # one operand on the page that is exactly that number in the middle of a line. None or
    # several still fail.
    inline_footnote_markers: bool = False
    # How many rows each table of the region has, read off the PDF by eye, in table order. A
    # row merged with, or split from, its neighbour changes a count and fails the extraction:
    # spacing alone cannot tell two rows set one line apart from one row of two lines.
    table_row_counts: tuple[int, ...] = ()
    # Rows (as "cell | cell") that are a table's column headings, not content: dropped and
    # counted as `table_header_rows`, never served.
    table_headers: tuple[str, ...] = ()
    # How many header rows the extraction must find and drop. Declared, so a header that goes
    # missing (or a content row that matches a declared header) changes a count and fails.
    table_header_row_count: int = 0
    # Opt in, for a "geometry" table whose rows can carry on in the description column alone: a
    # row with text in no first column continues the row above it (a second paragraph of the
    # cell, or the row running over a page into the next tree table). Without it only a row at
    # the top of a table's page continues; anywhere else it is reported as not a row.
    empty_first_column_continues: bool = False
    # Keep same-page gaps in a two-column table's description as separate blocks.
    # A page break alone is not evidence of a paragraph break. Pin the number of extra blocks.
    table_continuation_blocks: int | None = None
    # A gap of more than this many lines of the table's type starts a new row ("geometry" tables).
    # A layout field so a test can loosen it and show the declared row counts fail.
    row_gap_lines: float = 1.5
    # Opt in, for a "geometry" table whose rows are set with no space between them: the tree's own
    # row also starts a new row, at a baseline that has first-column text. Off, rows come from
    # spacing alone, so a loosened gap merges rows and the declared counts say so.
    rows_split_by_tree: bool = False
    # Words within which a paragraph number that poppler prints in another place must reappear
    # (common.moved_numbers). The default covers a short bullet list; a document whose lists run
    # longer declares its own, measured, so the leniency is never wider than the document needs.
    moved_number_window: int = 100
    # Footnote numbers set on a HEADING (raised, smaller than the heading but larger than a body
    # footnote number), declared by number: only these are read as markers by the positional rule
    # for headings, and each must be found (the gate checks it).
    heading_footnote_markers: tuple[int, ...] = ()
    # Footnotes the body cites more than once on the page ("... 2024 3 , ESMA published ... Member States3."): declared, so that
    # one footnote with two markers is read and any other mismatch still fails.
    repeated_footnote_markers: tuple[int, ...] = ()
    # Footnotes whose marker is in the body but whose text the PDF does not print (ESMA75-453128700-1263's footnote 12): the
    # marker is removed, the footnote is served with no text, and any other missing footnote still fails.
    unprinted_footnotes: tuple[int, ...] = ()
    # Bullets the PDF sets as a letter ("o"): poppler reads them before or after the line they stand on, so the
    # comparison with poppler leaves them out of both sides (they are still served).
    glyph_bullets: tuple[str, ...] = ()
    # Record where a block of text starts back at the paragraph's own indent after a deeper list line
    # (a closing paragraph after a list of points, an introduction that refers back to an earlier
    # point). The splitter's `closing_blocks` reads the record; positions are read from the page.
    block_starts: bool = False
    # A whole list and the closing prose at its original indent are set in bold.
    bold_list_closings: bool = False
    # With `block_starts`: ALSO record a line set apart from the one above by more than a line of space
    # (a blank line) that is not a list item, a paragraph number or a heading, wherever it sits. For
    # documents whose unnumbered passages hold several paragraphs (chapters 1-3 of a guideline).
    # A document without numbered paragraphs uses the gaps alone (no paragraph indent to measure).
    blank_line_blocks: bool = False
    # With `block_starts`: line-initial glyphs followed by a space that start their own unnumbered
    # block, even without extra leading. Keep the glyph in the text, unlike a numbered point.
    block_markers: tuple[str, ...] = ()
    # With `block_starts`: how far in (points) a list item's text hangs from its marker. 24 reads the lists of the
    # documents so far; a document whose "(a)" items hang less (18) declares it. Lower reads more lines as list
    # items, including a cross-reference wrapped to a line start ("(c) of Article 2(7)"), so it is declared, not default.
    marker_hang: float = 24.0
    # poppler may read SEVERAL consecutive paragraph numbers away from where they sit ("19 20" ahead of
    # a long bullet list); off by default, so a run of numbers in the comparison is a difference.
    moved_number_runs: bool = False
    # Printed headings that poppler reads out of order (a heading set in two columns of the PDF's
    # layout), which the independent comparison may take out as a bag of words. Exact headings,
    # declared; any other bag use, or a declared one that is not used, fails the comparison.
    poppler_bagged_headings: tuple[str, ...] = ()
    # Rows of a tagged table that are set line after line with no extra space between them (a
    # list of abbreviations, a short glossary). Text positions then cannot count the rows (a
    # wrapped line and a new row are the same distance apart), so the tree's rows are checked
    # for what positions CAN show: each begins with all its cells on one baseline, and the
    # rows and cells run in page order. A merged or split row is noticed only through the
    # layout's declared `table_row_counts`.
    table_rows_gapless: tuple[int, ...] = ()  # the tables (by ordinal, 0-based) set that way; each is declared
    # "untagged" tables: the PDF has no table tags at all. Each entry is the printed heading
    # that opens a table ("2.1 Legislative references"); the table is the text under it up to
    # the next heading (continuing over a page), read as two columns (term | text) split at the
    # second column's left edge, one row per line that starts in the first column. A wrapped
    # first-column line would be read as a new row: declared two-column glossary-style tables only.
    untagged_tables: tuple[str, ...] = ()
    footnote_first: int | None = None  # number of the first footnote in region
    # How many footnotes the region has, read off the PDF. A footnote whose
    # number line is not recognised is not stripped, so its text would stay
    # in the body and agree with itself in the gate; the count catches that.
    footnote_count: int | None = None
    # (footnote number, the glued word that carries its marker) where a page is ambiguous
    footnote_hints: tuple[tuple[int, str], ...] = ()
    # (page, lines): a footnote that runs over onto the next page. Its last `lines` lines before that
    # page's first numbered footnote (or its end) are the continuation. A footnote whose text is left
    # with an unclosed bracket and no declared continuation fails the run: its tail would otherwise
    # sit in the next page's body.
    footnote_continuations: tuple[tuple[int, int], ...] = ()
    # A running header is printed on every page (the default). When it is not (EBA/GL/2021/02 has
    # one on its first two pages only), the page number is the first line of each page instead.
    header_every_page: bool = True
    # header lines printed on every page (a two-line running header is two lines per page)
    header_lines_per_page: int = 1
    # With header_every_page False the number of header lines the region must have: asserted exactly,
    # so a header that leaks onto page 4 (or a page that lost its own) fails instead of passing unseen.
    header_lines: int | None = None
    # An official consolidation marks the text an amending act changed: a line "A1" before it and a
    # line "O" (the original text) after it. (start pattern, end pattern, amending reference). The marker
    # lines are removed from the text, counted as an exclusion, and kept as provenance: the units
    # between them carry an Amendment naming the act.
    amendment_regions: tuple[tuple[str, str, str], ...] = ()
    # end marks printed before any start inside the region (their span opens on a page the region excludes,
    # e.g. the cover); declared as a count so any other unmatched end still fails the gate
    amendment_orphan_ends: int = 0
    # How many marker lines the region has (read off the PDF), asserted exactly; and whether the last
    # marked span may run to the end of the region with no closing "O" (an Annex that is wholly new).
    amendment_marker_count: int | None = None
    amendment_open_at_end: bool = False
    # Split-word repairs are PROPOSED by a vocabulary heuristic and APPLIED
    # only if reviewed. A pair in `word_repairs` ("r emote") is joined; a pair
    # in `not_splits` ("to day" -> "today") is a reviewed false positive and
    # left alone; any other candidate is left alone AND reported in
    # `NarrativeBody.unreviewed_repairs`, which the invariant fails on. Why:
    # the heuristic cannot tell "due to day shifts" from "to day" being a
    # split "today" without a dictionary, and a silent false join is an
    # invented word. A new publisher costs one review of a short list.
    word_repairs: frozenset = frozenset()
    # (words that end one printed line, words that start the next) where the PDF prints two lines with no break between
    # them (a heading's last words run straight into the next heading: "...2023/1113Risk-based procedures"). The body line
    # that opens with both is cut between them. Each must match exactly once, or the extraction fails; not usable with
    # amendment regions (their marks are line indexes).
    line_splits: tuple[tuple[str, str], ...] = ()
    not_splits: frozenset = frozenset()
    short_words: frozenset = COMMON_SHORT_WORDS
    # The PDF breaks words at the end of a line with a hyphen ("cus-" / "tomer",
    # justified text). A hyphen there is a compound's own ("crypto-" / "assets")
    # or only the break; neither engine can tell, so it is decided by the
    # document's own spelling elsewhere in a line and, where that is silent,
    # by a reviewed `word_repairs` entry ("cus-~tomer" drops it, "crypto- assets" keeps it).
    wrapped_hyphens: bool = False
    # List markers the PDF DRAWS as shapes carry no text: the extractor sees only the space that followed
    # them, so the item's line opens with a space and the item is glued onto the text before it. That is
    # declared, not guessed: `drawn_marker_lines` pins how many such lines the region has (a change in
    # either direction is a review), and `drawn_lists` names the lettered lists to restore, as
    # (the line that opens the paragraph, how many drawn lines the list has): the n-th gets the n-th
    # letter and is read as an "a)" point. A drawn line that ends a roman sub-list and is not in a
    # declared list fails the extraction (it would land in the wrong unit).
    drawn_marker_lines: int | None = None
    drawn_lists: tuple[tuple[str, int], ...] = ()
    # A list with several drawn levels needs the exact path of each drawn marker in print order.
    # A printed child amongst them has no entry: it is still checked against poppler.
    drawn_paths: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass
class NarrativeBody:
    lines: list[str]
    exclusions: dict[str, int]
    word_repairs: list[tuple[str, str]]
    footnotes: dict[int, str] = field(default_factory=dict)
    unreviewed_repairs: list[str] = field(default_factory=list)
    # (number, page, y) of each footnote marker removed from the body, by
    # position (layouts with `positional_footnotes`); empty otherwise.
    positional_markers: list[tuple[int, int, float]] = field(default_factory=list)
    table_rows: list = field(default_factory=list)  # TableRow, in reading order
    furniture_text: list[str] = field(default_factory=list)  # tagged furniture other than page numbers, as lines
    carried_on: list[int] = field(default_factory=list)  # pages whose first footnote text continues the page before's
    # Disagreements between the structure tree's rows and the rows the text
    # positions give; check_guidance_document fails on any.
    table_problems: list[str] = field(default_factory=list)
    # Body lines printed entirely in a bold or italic face: what a PDF marks
    # as a heading without saying so. check_guidance_document requires each to be
    # a heading the splitter recognised, so a heading missing from the scheme
    # cannot be silently glued onto the paragraph above it.
    emphasis_lines: list[str] = field(default_factory=list)
    # [pair, result, "dropped" | "kept"] for every wrapped hyphen the document's own spelling decided;
    # None when the layout does not declare wrapped hyphens
    wrapped_hyphens: list[list[str]] | None = None
    # {"lines": glyph-less marker lines seen, "lists": [[anchor, n], ...] restored}; empty when not declared
    drawn: dict = field(default_factory=dict)
    # Indexes into `lines` of the lines that start a block back at the paragraph indent after deeper
    # (list) lines; recorded only when the layout asks (`block_starts`).
    block_starts: list[int] = field(default_factory=list)
    # (index into `lines` where it applies, amending reference; "" = the region ends there)
    amendment_marks: list[tuple[int, str]] = field(default_factory=list)
    footnote_tails: dict[int, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return " ".join(self.lines)


def tidy(text: str, hyphen_rules: bool = False) -> str:
    """Space-around-punctuation fixes. Pure character rules; applied to the
    assembled text of every unit AND compared whitespace-free by the
    invariant, so it can never hide a loss."""
    text = _WS.sub(" ", text.replace(" ", " ")).strip()
    text = re.sub(r"(?<!•)\s+([.,;:)])", r"\1", text)  # (not after a bullet: "• . A correspondent" is an item that opens with a stray stop)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"(?<=[A-Za-z]) (\(s\))", r"\1", text)  # "picture (s)": one word, optional plural
    text = re.sub(r"(?<=[A-Za-z]) -(?= (?:and|or)\b)", "-", text)  # "on - and off-balance-sheet": a suspended hyphen
    text = re.sub(r"(?<=[A-Za-z])’ s\b", "’s", text)  # "institution’ s"
    text = re.sub(r"‘\s+", "‘", text)
    text = re.sub(r"\s+(’s\b)", r"\1", text)
    text = re.sub(r"\s+(”)", r"\1", text)  # "securities ”," : no space before a closing quote
    text = re.sub(r"(?<=\)) -(?=\()", "-", text)  # "points (4) -(10)": a range of parenthesised numbers
    text = re.sub(r"(?<=[A-Za-z]) ’(?=\s|[.,;:)]|$)", "’", text)
    text = re.sub(r"(?<=[A-Za-z]) -(?=[A-Za-z])", "-", text)
    # "sub -\ncontractors" / "sub-\ncontractors" wrapped at the hyphen. Not before
    # "and"/"or": "short- and long-term" is a suspended hyphen and keeps its space.
    text = re.sub(r"(?<=[a-z]) - (?=(?!and\b|or\b)[a-z])", "-", text)
    text = re.sub(r"(?<=\b[A-Z]) - (?=[a-z])", "-", text)  # "E - money": a capital letter, then the hyphen
    text = re.sub(r"(?<=[A-Za-z])- (?=(?!and\b|or\b)[a-z])", "-", text)
    if hyphen_rules:
        text = re.sub(r"(?<=[A-Za-z]) - (?=(?:and|or)\b)", "- ", text)  # "regional - or country": a suspended hyphen
        text = re.sub(r"(?<=[a-z])- (?=[A-Z])", "-", text)  # "non- EU": wrapped at the hyphen
    return text


def _core(token: str) -> str:
    return _TOKEN_CORE.match(token).group(1).lower()


def _is_plain(token: str) -> bool:
    """A token with no punctuation at all — the only kind a fragment can be.
    ("a)" and "14." are markers, never fragments.)"""
    return bool(token) and all(c.isalnum() or c == "/" for c in token)


def _vocabularies(lines: list[str], short_words) -> tuple[set[str], set[str]]:
    """(words, seen): `words` are tokens used at least 3 times (or real short
    words) — what counts as "a word on its own"; `seen` is every token
    occurring at all, which is what a rejoined word must appear in."""
    counts: dict[str, int] = {}
    for line in lines:
        for tok in line.split():
            c = _core(tok)
            if c:
                counts[c] = counts.get(c, 0) + 1
    words = {w for w, n in counts.items() if (len(w) >= 3 and n >= 3) or w in short_words}
    return words, set(counts)


def _near_word(joined: str, seen: set[str]) -> bool:
    """`informed` is the document's own word if it uses `information`: same
    stem, differing only in the ending. Only consulted when one fragment is a
    one- or two-letter stray, so it cannot join two real words."""
    return len(joined) >= 6 and any(
        w[: len(joined) - 2] == joined[: len(joined) - 2] and 0 <= len(w) - len(joined) <= 3 for w in seen
    )


# between two fragments of a repair; a "+" that ends the entry is text ("40 0k+" is "400k+")
_REPAIR_SEP = re.compile(r"([ ~]|\+(?!$))")


def _parse_repair(entry: str) -> tuple[tuple[str, ...], tuple[bool, ...]]:
    """A reviewed repair as (fragments, join-after-each). "r emote" joins its
    two fragments. When fragments of two words meet ("the se rvice" is "the
    service", while "the se guidelines" is "these guidelines"), the entry
    marks only the real join with "+": "the se+rvice". "~" joins AND drops the
    hyphen that ended the left fragment: "cus-~tomer" is "customer" (a word
    broken at the line end), where "sub- contractors" stays "sub-contractors"."""
    parts = re.split(_REPAIR_SEP, entry)
    fragments = tuple(parts[0::2])
    seps = parts[1::2]
    if "+" in seps or "~" in seps:
        return fragments, tuple(sep in "+~" for sep in seps)
    return fragments, tuple(True for _ in seps)


def dehyphenate(lines: list[str], approved):
    """Returns (lines, unresolved, applied, auto): `applied` the reviewed pairs, `auto` the pairs the
    document's own spelling decided, each as [pair, result, "dropped" | "kept"], so that no join
    is silent."""
    return _dehyphenate(lines, approved)


def _dehyphenate(lines: list[str], approved) -> tuple[list[str], list[str], list[tuple[str, str]], list[list[str]]]:
    """Join words broken at a line end with a hyphen. Returns (lines, unresolved).

    A pair is decided by the document's own vocabulary: words seen inside a
    line. If only the joined spelling occurs ("customer") the hyphen was the
    break and is dropped; if only the hyphenated one ("crypto-assets") it is
    kept; if neither or both, the pair is unresolved and is reported for a
    reviewed `word_repairs` entry. Pairs already in `approved` are left to
    the repair pass."""
    interior: set[str] = set()
    for line in lines:
        toks = line.split()
        for t in toks[1:-1]:
            interior.add(re.sub(r"^[^\w]+|[^\w]+$", "", t).lower())
    # a reviewed pair spans two lines, which the per-line repair pass cannot see: apply it here
    approved_pairs = {" ".join(re.split(r"[ +~]", e)): ("~" in e) for e in approved
                      if re.fullmatch(r"\S+-[ ~]\S+", e)}
    out = list(lines)
    unresolved: list[str] = []
    applied: list[tuple[str, str]] = []
    auto: list[list[str]] = []
    for i in range(len(out) - 1):
        toks, nxt = out[i].split(), out[i + 1].split()
        if not toks or not nxt:
            continue
        last = toks[-1]
        mu = re.fullmatch(r"([a-z][\w’'/()]*?)([,.;:)’”]*)", nxt[0])  # "dertaking(s)", "ness/knowledge"
        if not re.fullmatch(r"\(?[A-Za-z][A-Za-z’'-]*-", last) or not mu:  # "(whitelist-" opens with a bracket
            continue
        stem, word, tail = last[:-1], mu.group(1), mu.group(2)
        joined, hyph = (stem + word).lower(), (stem + "-" + word).lower()
        if f"{last} {nxt[0]}" in approved_pairs:
            glue = stem + word if approved_pairs[f"{last} {nxt[0]}"] else stem + "-" + word
            applied.append((f"{last} {nxt[0]}", glue + tail))
        elif joined in interior and hyph not in interior:
            glue = stem + word
            auto.append([f"{last} {nxt[0]}", glue + tail, "dropped"])
        elif hyph in interior and joined not in interior:
            glue = stem + "-" + word
            auto.append([f"{last} {nxt[0]}", glue + tail, "kept"])
        else:
            unresolved.append(f"{last} {nxt[0]}")
            continue
        if len(nxt) > 1 and re.fullmatch(r"\d+\.", nxt[1]):
            # "para-" / "graph 37. Without ...": joining on the first line would leave "37." opening the
            # next one, where it reads as a paragraph marker. The joined word opens that line instead.
            out[i] = " ".join(toks[:-1])
            out[i + 1] = " ".join([glue + tail] + nxt[1:])
        else:
            out[i] = " ".join(toks[:-1] + [glue + tail])
            out[i + 1] = " ".join(nxt[1:])
    return [ln for ln in out if ln.strip()], unresolved, applied, auto


def repair_split_words(lines, short_words, approved=frozenset(), rejected=frozenset()):
    words, seen = _vocabularies(lines, short_words)
    repairs: list[tuple[str, str]] = []
    unreviewed: list[str] = []
    out = []
    # longest pattern first, so "the se+rvice" wins over "the se"
    patterns = sorted((_parse_repair(e) + (e,) for e in approved), key=lambda p: -len(p[0]))
    for line in lines:
        toks = line.split()
        res: list[str] = []
        i = 0
        while i < len(toks):
            hit = next(
                (p for p in patterns if tuple(toks[i:i + len(p[0])]) == p[0]), None
            )
            if hit:
                # reviewed against the PDF read by a second engine, so applied
                # even where the vocabulary heuristic would not have proposed
                # it (a split in a word the document uses only once, "acti ons")
                fragments, joins, entry = hit
                text = fragments[0]
                for frag, join, sep in zip(fragments[1:], joins, _REPAIR_SEP.findall(entry)):
                    if join and sep == "~" and text.endswith("-"):
                        text = text[:-1]  # "cus-~tomer": a word broken at the line end, not a compound
                    text += (frag if join else " " + frag)
                repairs.append((" ".join(fragments), text))
                res.extend(text.split(" "))
                i += len(fragments)
                continue
            if i + 1 < len(toks) and _is_plain(toks[i]) and _is_plain(toks[i + 1]):
                a, b = toks[i], toks[i + 1]
                joined = (a + b).lower()
                both_words = a.lower() in words and b.lower() in words
                if a.isdigit() != b.isdigit() and (a.isalpha() or b.isalpha()):
                    res.append(toks[i])  # "Article 16" is two words, not a split one
                    i += 1
                    continue
                short = min(a, b, key=len)
                stray = len(short) <= 2 and max(len(a), len(b)) >= 4 and short.lower() not in words
                if not both_words and (joined in seen or (stray and _near_word(joined, seen))):
                    pair = f"{a} {b}"
                    if pair not in rejected and pair not in unreviewed:
                        unreviewed.append(pair)
            res.append(toks[i])
            i += 1
        out.append(" ".join(res))
    return out, repairs, unreviewed


def _strip_footnote_markers(lines: list[str], n: int, hint: str | None = None) -> tuple[list[str], int]:
    """Remove footnote number `n`'s superscript marker from the page's body
    lines, and return how many were removed (the caller fails the run unless
    that is exactly one).

    pypdf prints a superscript as a bare number in one of several shapes. The
    shapes are tried most specific first; the FIRST shape found anywhere on
    the page decides, and it must be found exactly once, otherwise nothing is
    removed and the count is returned for the caller to fail on. A looser
    shape is never tried because a stricter one matched twice: a page with
    footnote 30 also has "from 30 September", and an ambiguous page is
    reported, never guessed.

    `hint` is the one escape, for a page where two glued digits are equally plausible
    ("1093/20101." is footnote 1; "07.09.2021." is a date): a reviewed word, from the
    layout, that ends in the marker. It must be found exactly once.
    """
    if hint is not None and " " in hint:
        # a marker printed as its own word, beside text that has the same digit ("Article 3,"): the
        # hint is the words before it plus the marker, and must be found exactly once on the page
        tail = f" {n}"
        hits = [i for i, line in enumerate(lines) if hint in line]
        if not hint.endswith(tail) or len(hits) != 1 or lines[hits[0]].count(hint) != 1:
            return lines, len(hits) or 0
        out = list(lines)
        out[hits[0]] = lines[hits[0]].replace(hint, hint[: -len(tail)], 1)
        return out, 1
    if hint is not None:
        base = re.sub(r"[,.;:)]+$", "", hint)
        hits = [i for i, line in enumerate(lines) if hint in line.split()]
        if len(hits) != 1 or not base.endswith(str(n)) or len(base) == len(str(n)):
            return lines, len(hits) or 0
        i = hits[0]
        out = list(lines)
        out[i] = " ".join(hint[:len(base) - len(str(n))] + hint[len(base):] if w == hint else w
                          for w in lines[i].split())
        return out, 1
    # a consolidation's own mark ("\uf0daA1": "A", then 1) is not body text: never a footnote marker
    marks = {i for i, line in enumerate(lines) if line.startswith("\uf0da")}
    if marks:
        masked = ["" if i in marks else line for i, line in enumerate(lines)]
        out, removed = _strip_footnote_markers(masked, n, hint)
        return [lines[i] if i in marks else line for i, line in enumerate(out)], removed
    shapes = (
        re.compile(rf"(?<=[A-Za-z)])({n})(?=[.,;:)]|\s|$)"),  # "Directive19", "2013/36/EU20,"
        re.compile(rf"(?<=\S\s)({n})(?=\s*[.,;:)]|\s+[a-z(]|$)"),  # "2013 24, to", "EC 22 by"
        re.compile(rf"(?<=[.,;:])({n})(?=\s|$)"),  # "1093/2010.19 In"
        re.compile(rf"(?<=[.;:]\s)({n})(?=\s|$)"),  # "2016/778. 37 Functions"
        re.compile(rf"^({n})(?=[,;:]\s)"),  # "23, including" opening a line
        re.compile(rf"^({n})(?=\s+[a-z])"),  # "27 have the same meaning"
        re.compile(rf"(?<=\d)({n})(?=[.,;:)]|\s|$)"),  # "2015/236621," (also hits "25/04/20219")
    )
    lone = re.compile(rf"^{n}([.,;:]?)$")  # the marker alone on its line
    alone = [i for i, line in enumerate(lines) if lone.match(line.strip())]
    if alone:
        if len(alone) != 1:
            return lines, len(alone)
        out = list(lines)
        out[alone[0]] = lone.match(lines[alone[0]].strip()).group(1)
        return out, 1
    # a paragraph's own marker ("25. Guideline 9.16 ...") must not be taken for footnote 5
    # glued to the digit before it: the last shape looks past a leading marker
    lead = re.compile(r"^\s*\d+[.)]\s")

    def view(line, last):
        m = lead.match(line) if last else None
        return (line[:m.end()], line[m.end():]) if m else ("", line)

    for k, rx in enumerate(shapes):
        last = k == len(shapes) - 1
        found = [(i, view(line, last)) for i, line in enumerate(lines)]
        total = sum(len(rx.findall(body)) for _, (_, body) in found)
        if total == 1:
            return [head + rx.sub("", body, count=1) for head, body in (v for _, v in found)], 1
        if total:
            return lines, total
    return lines, 0


_SIZE_TOL = 0.05  # two effective sizes are "the same size" within 5%
_ROW_GAP_LINES = 1.5  # a gap of more than this many lines of the table's type starts a new row


@dataclass
class TableRow:
    """One row of a tagged table, as extracted. `line` indexes
    `NarrativeBody.lines`, where the row sits as `" | ".join(cells)`."""

    line: int
    table: int  # index of the tagged table, in document order
    row: int  # index of the row within that table
    cells: list[str]
    kinds: list[str]  # "TH" | "TD", parallel to cells
    pages: list[int]  # 1-based pages the row's text is on
    continuations: int = 0  # following body lines that are further blocks of the description


@dataclass
class _RowAcc:
    table: int
    row: int
    kinds: list[str]
    fragments: dict[int, list[str]] = field(default_factory=dict)  # cell index -> text per page
    pages: list[int] = field(default_factory=list)
    last_page: int = 0  # the last page a "geometry" row has text on
    continuations: list[str] = field(default_factory=list)


@dataclass
class _PageResult:
    items: list  # str (a body line) | _RowAcc (a table row starts here), in reading order
    footnotes: dict[int, str]
    markers: list[tuple[int, int, float]]
    footnote_lines: int
    furniture_lines: int  # running header / footer text other than the page number
    table_problems: list[str]
    carry: list[str]  # footnote text continued from the previous page
    emphasis_lines: list[str] = field(default_factory=list)
    block_starts: list[int] = field(default_factory=list)  # indexes into `items`
    furniture_text: list[str] = field(default_factory=list)  # the furniture, as lines


def _typography(shows_by_page, cell_of=None) -> tuple[float, float | None, float | None]:
    """(body size, footnote-text size or None, line pitch or None), read off the
    document's own text rather than declared: the commonest effective size by
    characters, the commonest size below it, and the commonest baseline step
    between consecutive body lines. Document-wide, not per page: a page that
    is mostly footnote has more characters at the footnote size than at the
    body size (ESMA35-43-3448 page 12 is within 1% of it). Text in a tagged
    table cell is left out of all three: a table set smaller than the body
    (ESMA75453128700-1323's tables are 9pt against 11pt body and 8pt
    footnotes) must not be read as the footnote size."""
    weight: dict[float, int] = {}
    cell_of = cell_of or {}

    def counted(pno, s):
        return s.artifact is None and not s.blank and s.mcid not in cell_of.get(pno, ())

    for pno, shows in shows_by_page.items():
        for s in shows:
            if counted(pno, s):
                weight[round(s.size, 2)] = weight.get(round(s.size, 2), 0) + len(s.text.strip())
    if not weight:
        raise ValueError("no text on the declared pages")
    body = max(weight, key=lambda z: (weight[z], z))
    below = {z: w for z, w in weight.items() if z < body * (1 - _SIZE_TOL)}
    foot = max(below, key=lambda z: (below[z], z)) if below else None
    steps: dict[float, int] = {}
    for pno, shows in shows_by_page.items():
        ys = sorted({round(s.y, 1) for s in shows
                     if counted(pno, s) and abs(s.size - body) <= body * _SIZE_TOL}, reverse=True)
        for a, b in zip(ys, ys[1:]):
            steps[round(a - b, 1)] = steps.get(round(a - b, 1), 0) + 1
    pitch = max(steps, key=lambda z: (steps[z], -z)) if steps else None
    return body, foot, pitch


def _lines(raw: str) -> list[str]:
    out = [_WS.sub(" ", ln.replace("\u00a0", " ")).strip() for ln in raw.split("\n")]
    return [ln for ln in out if ln]


def _join_wrapped(lines: list[str]) -> str:
    """Lines of one cell joined by spaces, except a word wrapped at its hyphen: "crypto -" over
    "asset." is "crypto-asset.", which is also what lets a spaced dash inside a line ("not - to")
    be told from a wrap."""
    out = ""
    for ln in lines:
        if out and re.search(r"\w\s?-$", out) and ln[:1].islower():
            out = re.sub(r"\s?-$", "-", out) + ln
        else:
            out = f"{out} {ln}" if out else ln
    return out


def _inline_marker(live, n, eps) -> list:
    """A footnote reference set in the body's own type ("MEV 5 strategies"): the one operand that
    is exactly the number, in the middle of a line (text before it on its baseline). A number that
    opens a line is a paragraph number, and is never taken."""
    found = []
    for i, s in enumerate(live):
        if s.number != n or i == 0:
            continue
        before = live[i - 1]
        if before.number is None and abs(before.y - s.y) <= eps and before.x < s.x:
            found.append(s)
    return found


def _positional_page(page, pno, layout, typography, shows, cell_of, accs, geo, row_order) -> _PageResult:
    """One page, read by position instead of by line shape.

    Every text operand is classified from its effective size and place:

      furniture      inside a tagged /Artifact (running header, page number)
      footnote text  smaller than the body AND below the page's last body line
      marker         a number smaller than the footnote text: it is a body
                     superscript if it sits on or above the last body line,
                     a footnote's own number if below it
      table cell     marked content belonging to a cell of a tagged table
      body           everything else

    No absolute size is written in this file: body size, footnote size and
    line pitch are read off the document (`_typography`); the only constants
    are relative (a size within 5% is the same size, a row break is a gap of
    1.5 body lines).
    Every marker must pair with exactly one footnote number on the same page,
    footnotes must run 1..N in order, and the page must carry exactly one
    page number equal to the printed one; each failure raises rather than
    guesses.
    """
    body_size, foot_size, _ = typography
    problems: list[str] = []
    eps = (foot_size or body_size) * 0.125  # baseline jitter: an eighth of the footnote type size

    furniture = [s for s in shows if s.artifact is not None and not s.blank]
    printed = str(pno + layout.page_number_offset)
    # The page number is the furniture operand that is nothing but the printed number.
    # Other furniture (a running header, an address line with digits in it) is counted
    # as furniture text. A page whose furniture has the number twice is refused.
    numbers = [s for s in furniture if s.text.strip() == printed]
    if len(numbers) > 1:
        # a running header can hold the same digit (a date "1" 7 January): the page number is the lowest on the page
        numbers.sort(key=lambda s: s.y)
        if numbers[1].y - numbers[0].y > body_size * 3:
            numbers = numbers[:1]
    if len(numbers) != 1:
        raise ValueError(
            f"page {pno}: expected exactly one tagged page-number artifact {printed!r}, "
            f"found {[s.text.strip() for s in furniture if s.number is not None]} "
            f"(untagged PDF, or the page-number offset is wrong?)"
        )
    furniture_text = [s for s in furniture if s is not numbers[0]]
    furniture_rendered = _lines(render(page, {s.ordinal for s in furniture_text})) if furniture_text else []
    furniture_lines = len(furniture_rendered)

    live = [s for s in shows if s.artifact is None and not s.blank]
    # Text in a tagged table cell is main text however small it is set, unless it is
    # smaller than the footnote text (a footnote marker standing in a cell).
    foot_cut = foot_size * (1 - _SIZE_TOL) if foot_size is not None else 0.0
    cell_text = {s.ordinal for s in live if layout.tables in ("tagged", "geometry") and s.mcid in cell_of and s.size >= foot_cut}
    body_ys = [s.y for s in live if s.size >= body_size * (1 - _SIZE_TOL) or s.ordinal in cell_text]
    if not body_ys:
        raise ValueError(f"page {pno}: no body-size text")
    last_body_y = min(body_ys)
    small = [s for s in live if s.size < body_size * (1 - _SIZE_TOL) and s.ordinal not in cell_text]

    marker_limit = foot_size * (1 - _SIZE_TOL) if foot_size is not None else None
    cands = [s for s in small if s.number is not None and marker_limit is not None and s.size < marker_limit]
    # A footnote number on a heading is set smaller than the heading but larger than a body
    # footnote number (a 10.5pt superscript on 16pt type): it is a number that stands raised
    # beside, and clearly smaller than, the text right before it. Only the numbers the layout
    # declares (`heading_footnote_markers`) are read that way; any other raised number is not
    # a marker, and its footnote then fails the one-of-each check below.
    chosen = {s.ordinal for s in cands}
    for i, s in enumerate(live):
        if s.ordinal in chosen or s.number is None or i == 0 or marker_limit is None:
            continue
        before = next((p for p in reversed(live[:i]) if p.number is None), None)
        if (s.number in layout.heading_footnote_markers and before is not None and s.size <= before.size * 0.8
                and s.y > before.y and s.size >= marker_limit):
            cands.append(s)

    by_number: dict[int, list] = {}
    for s in cands:
        by_number.setdefault(s.number, []).append(s)
    body_markers, foot_markers = [], []
    for n, group in sorted(by_number.items()):
        below = [s for s in group if s.y < last_body_y]
        above = [s for s in group if s.y >= last_body_y]
        if len(below) == 1 and not above and layout.inline_footnote_markers:
            above = _inline_marker(live, n, eps)
        if not below and len(above) == 1 and n in layout.unprinted_footnotes:
            body_markers.append(above[0])  # the body cites it, the PDF never prints its text (declared by the layout)
            continue
        if len(below) == 1 and len(above) > 1 and n in layout.repeated_footnote_markers:
            body_markers.extend(above)  # one footnote cited twice in the body, declared by the layout
            foot_markers.append(below[0])
            continue
        if len(below) != 1 or len(above) != 1:
            raise ValueError(
                f"page {pno}: footnote {n} has {len(above)} body-side and {len(below)} footnote-side "
                f"small numeric operands, expected exactly one of each"
            )
        body_markers.append(above[0])
        foot_markers.append(below[0])
    foot_markers.sort(key=lambda s: -s.y)
    numbers_down = [s.number for s in foot_markers]
    if numbers_down and numbers_down != list(range(numbers_down[0], numbers_down[0] + len(numbers_down))):
        raise ValueError(f"page {pno}: footnote numbers read down the page as {numbers_down}, not an unbroken ascending run")

    marker_ords = {s.ordinal for s in body_markers} | {s.ordinal for s in foot_markers}
    foot_text = [s for s in small if s.ordinal not in marker_ords and s.y < last_body_y]
    # A blank operand (a lone space) is often the ONLY thing between two words
    # ("compatible" ' ' "with,"): drop it and the words glue. It travels with
    # the operand before it, or the one after it at the start of the page.
    blanks = [s for s in shows if s.artifact is None and s.blank]
    foot_ids = {s.ordinal for s in foot_text} | {s.ordinal for s in foot_markers}
    spaces = []
    for b in blanks:
        before = [s for s in live if s.ordinal < b.ordinal]
        anchor = before[-1] if before else next((s for s in live if s.ordinal > b.ordinal), None)
        if anchor is not None and anchor.ordinal in foot_ids:
            foot_text.append(b)
        else:
            spaces.append(b)
    # Footnote text above the page's first footnote marker (or with no marker
    # at all) is the tail of the previous page's last footnote, which the
    # publisher let run over. It is attached to that footnote by the caller.
    top = foot_markers[0].y + eps if foot_markers else float("inf")
    carried = [s for s in foot_text if s.y > top] if foot_markers else list(foot_text)
    carry_lines = _lines(render(page, {s.ordinal for s in carried})) if carried else []
    foot_text = [s for s in foot_text if s not in carried]

    footnotes: dict[int, str] = {}
    footnote_lines = len(carry_lines)
    for k, marker in enumerate(foot_markers):
        mine = [s for s in foot_text
                if s.y <= marker.y + eps and (k + 1 == len(foot_markers) or s.y > foot_markers[k + 1].y + eps)]
        ls = _lines(render(page, {s.ordinal for s in mine}))
        if not ls:
            raise ValueError(f"page {pno}: footnote {marker.number} has no text")
        footnotes[marker.number] = " ".join(ls)
        footnote_lines += len(ls)
    claimed = {s.ordinal for s in foot_text} | {s.ordinal for s in carried}
    markers = [(s.number, pno, s.y) for s in sorted(body_markers, key=lambda s: -s.y)]
    markers.sort(key=lambda m: m[0])

    # --- tables ------------------------------------------------------------
    rest = [s for s in live if s.ordinal not in marker_ords and s.ordinal not in claimed] + spaces
    in_cell: dict[tuple[int, int, int], list] = {}
    if layout.tables in ("tagged", "geometry"):
        for s in rest:
            if s.mcid is not None and s.mcid in cell_of:
                in_cell.setdefault(cell_of[s.mcid], []).append(s)
    if layout.untagged_tables:
        in_cell = _untagged_regions(rest, layout, typography, geo)
    table_ords = {s.ordinal for group in in_cell.values() for s in group}
    acc_of = accs
    if layout.tables == "geometry" or layout.untagged_tables:
        in_cell, acc_of, geo_problems = _rows_from_positions(pno, in_cell, marker_ords, typography, accs, geo)
        problems += geo_problems
    else:
        problems += _table_geometry_problems(pno, in_cell, marker_ords, typography, row_order, layout.table_rows_gapless)

    # Where a row sits among the body lines is read from the page, not from the stream: a Word
    # export can write a table's operands after the text that follows it on the page
    # (ESMA75-223375936-6132: the definitions table comes after "3 Purpose" in the stream).
    body_shows = [s for s in rest if s.ordinal not in table_ords]
    rows: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for (ti, ri, ci), group in in_cell.items():
        rows.setdefault((ti, ri), []).append((ci, min(s.ordinal for s in group)))
    span = {key: (max(s.y for ci, _ in cells for s in in_cell[(key[0], key[1], ci)]),
                  min(s.y for ci, _ in cells for s in in_cell[(key[0], key[1], ci)]))
            for key, cells in rows.items()}
    starts = sorted(rows, key=lambda key: -span[key][0])
    items: list = []
    placed_here: list = []
    cursor_y = float("inf")
    for key in starts:
        top, bottom = span[key]
        before = {s.ordinal for s in body_shows if top < s.y < cursor_y}
        items += _lines(render(page, before))
        cursor_y = min(cursor_y, bottom)
        acc = acc_of[key]
        for ci in sorted(ci for ci, _ in rows[key]):
            text = _join_wrapped(_lines(render(page, {s.ordinal for s in in_cell[(key[0], key[1], ci)]})))
            if layout.table_continuation_blocks is not None and pno in acc.pages:
                if len(acc.kinds) != 2 or ci != 1:
                    raise ValueError(f"page {pno}: a table continuation must be in the description column alone")
                acc.continuations.append(text)
            else:
                acc.fragments.setdefault(ci, []).append(text)
        if pno not in acc.pages:
            acc.pages.append(pno)
        if len(acc.pages) == 1 and acc not in placed_here:
            items.append(acc)
            placed_here.append(acc)
    items += _lines(render(page, {s.ordinal for s in body_shows if s.y < cursor_y}))
    block_start_idx = _block_starts(page, pno, layout, typography, geo,
                                    [s for s in body_shows if not s.blank], items, eps, problems) if layout.block_starts else []
    return _PageResult(items, footnotes, markers, footnote_lines, furniture_lines, problems, carry_lines,
                       _emphasis_lines(page, [s for s in rest if s.ordinal not in table_ords and not s.blank], eps, typography[0]),
                       block_start_idx, furniture_rendered)


def _is_marker_group(group, min_hang: float = 24.0) -> bool:
    """A line that opens a numbered paragraph or a list item: a short marker (a number, a letter or roman
    numeral with its full stop, a bullet glyph; the full stop may be an operand of its own) followed by
    text hung further in."""
    first = group[0]
    if re.match(r"(\([a-z]\)|\([ivx]+\)|[a-z]\)|\d+\.|[a-z]\.)\s+\S", first.text):
        return True  # the marker and the first word of the item are one operand: "(i) investment"
    glyph = re.fullmatch(r"[^\w\s]{1,3}", first.text.strip()) or (len(first.text.strip()) <= 3 and ("\x00" in first.text or "\x01" in first.text))
    if len(group) > 1 and glyph and group[1].x - first.x > 5:
        return True  # a bullet glyph (a symbol-font code, "\x00x"): it hangs less than a letter or number does
    hang = next((k for k, s in enumerate(group[1:], 1) if s.x - first.x >= min_hang), None)  # list text hangs ~28pt in (`PdfLayout.marker_hang`)
    if hang is None:
        return False
    mark = "".join(s.text for s in group[:hang]).strip()
    return bool(re.fullmatch(r"(\d+\.?|[a-z]\.?|[ivx]+\.?|\([ivx]+\)|\([a-z]\)|\d+\)|[a-z]\)|[^\w\s]{1,3})", mark))


def _paragraph_indent(shows_by_page, pages) -> float | None:
    """Where a numbered paragraph's text starts: the x of the operand after a lone "19." (the commonest)."""
    seen: dict[float, int] = {}
    for pno in pages:
        by_y: list[list] = []
        for s in sorted((s for s in shows_by_page[pno] if s.artifact is None and not s.blank), key=lambda s: (-s.y, s.x)):
            if by_y and by_y[-1][0].y - s.y <= 2.0:
                by_y[-1].append(s)
            else:
                by_y.append([s])
        for group in by_y:
            group.sort(key=lambda s: s.x)
            if len(group) > 1 and re.fullmatch(r"\d+\.", group[0].text.strip()):
                seen[round(group[1].x, 1)] = seen.get(round(group[1].x, 1), 0) + 1
    return max(seen, key=seen.get) if seen else None


def _block_starts(page, pno, layout, typography, geo, shows, items, eps, problems) -> list[int]:
    """Indexes into `items` of the lines that start a block of text back at the paragraph's indent
    after a list of points: a closing paragraph, or an introduction that refers back to an earlier
    point and has its own list. A block start is a line that is not a list item or a paragraph number,
    begins at the paragraph indent, comes while a list is open (a list item at that indent was seen
    since the last numbered paragraph or heading), and either follows a list line directly or is set
    apart by more than a line of space. The first line of a page follows the last of the page before."""
    # a page that sets its own numbered paragraphs reads its own indent (an indented section such as "Who?"
    # sits further in than the rest of the document); any other page reads the document's
    indent = geo.get("page_indent", {}).get(pno, geo.get("indent"))
    if indent is None and not layout.blank_line_blocks:
        problems.append(f"page {pno}: block starts asked for but the document has no numbered paragraph to read the indent from")
        return []
    pitch = typography[2] or 0.0
    groups: list[list] = []
    tol = min(eps, pitch * 0.35) if pitch else eps  # one baseline: well under a line of leading
    for s in sorted(shows, key=lambda s: (-s.y, s.x)):
        if groups and groups[-1][0].y - s.y <= tol:
            groups[-1].append(s)
        else:
            groups.append([s])
    found: list[int] = []
    cursor = 0
    prev = geo.get("prev_group")  # (first x, y, was a marker line) of the line above, possibly on the last page
    after_list = geo.get("after_list", False)
    for group in groups:
        group.sort(key=lambda s: s.x)
        first = group[0]
        marker = _is_marker_group(group, layout.marker_hang)
        at_indent = indent is not None and abs(first.x - indent) <= 2.0
        opens_item = bool(re.match(r"^(\d+\.|[a-z]\.|[a-z]\)|[ivx]+[.)]|[•●◦▪])\s", " ".join(sh.text for sh in group).strip() + " ") or (len(group) > 1 and len(group[0].text.strip()) <= 3 and ("\x00" in group[0].text or "\x01" in group[0].text)))
        plain = not marker and not opens_item and not first.emphasised and first.size <= typography[0] * 1.05
        blank_above = prev is not None and prev[1] is not None and prev[1] - first.y > 1.3 * pitch
        if layout.blank_line_blocks and plain and blank_above:
            text = " ".join((_lines(render(page, {s.ordinal for s in group})) or [""])[0].split())  # its first rendered line
            at = next((i for i in range(cursor, len(items)) if isinstance(items[i], str) and " ".join(items[i].split()) == text), None)
            if at is None:
                problems.append(f"page {pno}: a block start {text[:120]!r} is not among the page's lines")
            else:
                found.append(at)
                cursor = at + 1
            if indent is not None and first.x < indent - 5:
                after_list = False
        elif indent is not None and first.x < indent - 5:
            after_list = False  # a numbered paragraph or a heading
        elif marker and at_indent:
            after_list = True
        elif not marker and at_indent and after_list and (not first.emphasised or layout.bold_list_closings):
            follows_list_line = prev is not None and (prev[2] or prev[0] > indent + 4.0)
            gap = prev is not None and prev[1] is not None and prev[1] - first.y > 1.3 * pitch
            if follows_list_line or gap:
                text = " ".join((_lines(render(page, {s.ordinal for s in group})) or [""])[0].split())  # its first rendered line
                at = next((i for i in range(cursor, len(items)) if isinstance(items[i], str) and " ".join(items[i].split()) == text), None)
                if at is None:
                    problems.append(f"page {pno}: a block start {text[:120]!r} is not among the page's lines")
                else:
                    found.append(at)
                    cursor = at + 1
        prev = (first.x, first.y, marker)
    geo["prev_group"] = (prev[0], None, prev[2]) if prev else None  # a new page: no vertical gap to measure
    geo["after_list"] = after_list
    if layout.block_markers:
        prefixes = tuple(g + " " for g in layout.block_markers)
        return sorted(set(found).union(i for i, line in enumerate(items) if isinstance(line, str) and line.startswith(prefixes)))
    return found


def _emphasis_lines(page, shows, tolerance, body_size=None) -> list[str]:
    """The lines of `shows` (one baseline each, top to bottom) in which every
    operand is bold or italic, or set clearly larger than the body (a heading whose bold face the PDF
    lost: ESMA65-294529287-4737's "2.3 Definitions" is set in the regular face at 14pt)."""
    by_y: list[list] = []
    for s in sorted(shows, key=lambda s: (-s.y, s.x)):
        if by_y and by_y[-1][0].y - s.y <= tolerance:
            by_y[-1].append(s)
        else:
            by_y.append([s])
    out = []
    for group in by_y:
        if all(s.emphasised or (body_size and s.size > body_size * 1.1) for s in group):
            out += _lines(render(page, {s.ordinal for s in group}))
    return out


def _untagged_regions(rest, layout, typography, geo):
    """Table cells for a PDF with no table tags: the text between a declared table heading and
    the next heading, as (table, row, column) groups. See `PdfLayout.untagged_tables`."""
    body_size = typography[0]
    live = [s for s in rest if not s.blank]
    by_line: list[list] = []
    for s in sorted(live, key=lambda s: (-s.y, s.x)):
        if by_line and by_line[-1][0].y - s.y <= body_size * 0.3:
            by_line[-1].append(s)
        else:
            by_line.append([s])
    state = geo.setdefault("untagged", {"open": None, "count": 0})
    out: dict[tuple[int, int, int], list] = {}
    region: list[list] = []
    for line in by_line:
        text = "".join(s.text for s in sorted(line, key=lambda s: s.x)).strip()
        text_spaced = " ".join(" ".join(s.text for s in sorted(line, key=lambda s: s.x)).split())
        opening = next((i for i, h in enumerate(layout.untagged_tables) if text_spaced.startswith(h)), None)
        is_heading = all(s.emphasised or s.size > body_size * 1.05 for s in line)
        if opening is not None:
            state["open"] = opening
            region.append(("heading", opening, line))
        elif state["open"] is not None and is_heading:
            state["open"] = None
        elif state["open"] is not None:
            region.append(("row", state["open"], line))
    # per table: split columns at the second left edge, number rows at first-column lines
    for table in sorted({t for kind, t, _ in region if kind == "row"}):
        lines = [l for kind, t, l in region if kind == "row" and t == table]
        xs = sorted({round(s.x, 0) for l in lines for s in l})
        left = xs[0]
        right = next((x for x in xs if x > left + body_size * 3), None)
        if right is None:
            continue
        ri = -1
        for l in lines:
            if any(s.x < right - body_size * 0.1 for s in l if not s.blank):
                ri += 1
            ri = max(ri, 0)
            for s in l:
                ci = 0 if s.x < right - body_size * 0.1 else 1
                out.setdefault((table, ri, ci), []).append(s)
        geo["ncols"][table] = 2
        geo["kinds"][table] = ["TD", "TD"]
    # a blank operand (a lone space) travels with the operand before it
    home = {s.ordinal: key for key, g in out.items() for s in g}
    placed = sorted((s for g in out.values() for s in g), key=lambda s: s.ordinal)
    for s in (x for x in rest if x.blank):
        before = [p for p in placed if p.ordinal < s.ordinal]
        if before and before[-1].ordinal in home and s.y >= min(p.y for p in out[home[before[-1].ordinal]]) - body_size:
            out[home[before[-1].ordinal]].append(s)
    return out


def _rows_from_positions(pno, in_cell, marker_ords, typography, accs, geo):
    """Rows for a PDF whose structure tree tags a table by COLUMN (one cell holding every
    term, another every definition) instead of by row: the tree still says which cell a
    piece of text is in, the text positions say where the rows are. A row is a run of
    baselines no further apart than 1.5 body lines; a run that has text in no first column
    at the top of a page continues the previous row. Each row must start its columns on
    the same baseline, which is the independent evidence that the rows are rows.

    Returns (in_cell keyed by (table, row, cell), accumulator per (table, row), problems)."""
    body_size, _, body_pitch = typography
    problems: list[str] = []
    out: dict[tuple[int, int, int], list] = {}
    acc_of: dict[tuple[int, int], _RowAcc] = {}
    per_table: dict[int, dict[int, list]] = {}
    for (ti, _ri, ci), group in in_cell.items():
        per_table.setdefault(ti, {}).setdefault(ci, []).extend(group)
    # Which column a piece of text is in is read from where it starts on the page, not from
    # the tree's cell index, which this kind of PDF gets wrong at page breaks (a row's second
    # paragraph tagged as its first cell). The columns' left edges are learned from the cells
    # of any page that shows them all, and kept for the pages that do not.
    for ti, cells in list(per_table.items()):
        ncols = geo["ncols"][ti]
        left = {ci: min(s.x for s in g if not s.blank and s.ordinal not in marker_ords)
                for ci, g in cells.items() if any(not s.blank and s.ordinal not in marker_ords for s in g)}
        known = geo.setdefault("xstarts", {})
        if len(left) == ncols and all(b - a > body_size for a, b in zip(sorted(left.values()), sorted(left.values())[1:])):
            known[ti] = [left[ci] for ci in sorted(left)]
        elif ti not in known:
            # a page of this table that shows too few columns to learn from: it takes the edges of
            # the table it carries on from (the same table, split by the PDF per page), never those
            # of an unrelated table that happens to have as many columns
            prev = geo.get("prev")
            if prev is not None and prev.last_page == pno - 1 and prev.table in known and len(prev.kinds) == ncols:
                known[ti] = known[prev.table]
        starts = known.get(ti)
        if starts:
            edges = [b - body_size * 0.1 for b in starts[1:]]  # a column's text starts at its left edge
            regrouped: dict[int, list] = {}
            for g in cells.values():
                for s in g:
                    regrouped.setdefault(sum(s.x >= e for e in edges), []).append(s)
            per_table[ti] = regrouped
    for ti, cells in sorted(per_table.items()):
        if body_pitch is None:
            problems.append(f"page {pno} table {ti}: the document has no body line pitch to measure rows with")
            continue
        text = [(ci, s) for ci, group in cells.items() for s in group if s.ordinal not in marker_ords and not s.blank]
        # a line of this table's own type size: the document's leading-to-size ratio times it
        sizes = sorted(s.size for _, s in text)
        pitch = body_pitch / body_size * sizes[len(sizes) // 2]
        ys = sorted({round(s.y, 1) for _, s in text}, reverse=True)
        # Rows are set apart by space; where they are not (a list of abbreviations set line after
        # line) the tree's own row marks a boundary too, but only at a baseline that has text in
        # the first column: a row the tree starts with no first-column text is a continuation.
        tree_row = {s.ordinal: ri for (t2, ri, _c), g in in_cell.items() if t2 == ti for s in g}
        first_col_ris: dict[float, set[int]] = {}
        for ci, s in text:
            if ci == 0 and s.ordinal in tree_row:
                first_col_ris.setdefault(round(s.y, 1), set()).add(tree_row[s.ordinal])
        starts: list[float] = []
        seen_ris: set[int] = set()
        for y in ys:
            new_by_tree = geo.get("tree_starts") and bool(first_col_ris.get(y)) and not (first_col_ris[y] & seen_ris)
            if starts and last - y <= pitch * geo.get("gap", _ROW_GAP_LINES) and not (new_by_tree and seen_ris):
                last = y
                seen_ris |= first_col_ris.get(y, set())
                continue
            starts.append(y)
            last = y
            seen_ris = set(first_col_ris.get(y, set()))

        def cluster_of(y):
            inside = [j for j in range(len(starts)) if y <= starts[j] + pitch * 0.5]
            return max(inside) if inside else 0

        by_row: dict[int, dict[int, list]] = {}
        for ci, group in cells.items():
            for s in group:
                by_row.setdefault(cluster_of(s.y), {}).setdefault(ci, []).append(s)
        ncols = geo["ncols"][ti]
        for j in sorted(by_row):
            row_cells = by_row[j]
            first_col_text = [s for s in row_cells.get(0, []) if not s.blank and s.ordinal not in marker_ords]
            # Without the opt-in only the row at the top of a table's page can continue the row
            # above; with it, any row that has no first column does.
            before = geo["last"].get(ti) if (j == 0 or geo.get("continues")) else None
            if before is None and geo.get("continues"):
                before = next((a for a in [geo.get("prev")] if a is not None and a.last_page == pno - 1
                               and len(a.kinds) == ncols), None)
            if not first_col_text and before is not None:
                # no first column: the description carries on (a second paragraph of the cell, or
                # the row runs over a page, possibly into the next tree table of the same
                # table the PDF split per page). Still one row.
                acc = before
            else:
                k = geo["count"].get(ti, 0)
                geo["count"][ti] = k + 1
                acc = _RowAcc(ti, k, list(geo["kinds"][ti]))
                accs[(ti, k)] = acc
                geo["last"][ti] = acc
                tops = {ci: max(s.y for s in group if not s.blank and s.ordinal not in marker_ords)
                        for ci, group in row_cells.items() if any(not s.blank and s.ordinal not in marker_ords for s in group)}
                if len(tops) != ncols or max(tops.values()) - min(tops.values()) > pitch * 0.5:
                    problems.append(
                        f"page {pno} table {ti} row {k}: its {ncols} columns do not all start on one baseline "
                        f"({sorted(tops)}), so it is not a row"
                    )
            acc_of[(ti, j)] = acc
            acc.last_page = pno
            geo["prev"] = acc
            for ci, group in row_cells.items():
                out.setdefault((ti, j, ci), []).extend(group)
    return out, acc_of, problems


def _table_geometry_problems(pno, in_cell, marker_ords, typography, row_order, gapless=()) -> list[str]:
    """The tagged rows, re-derived from position alone. The structure tree
    says which cell a piece of text is in; this says where the rows are on the
    page: a row is a run of baselines no further apart than a line of body
    text, and a bigger gap starts the next row. The two must agree, row for
    row, or a row has been merged with its neighbour or split in two."""
    _, _, pitch = typography
    problems: list[str] = []
    per_table: dict[int, dict[int, set[float]]] = {}
    for (ti, ri, _ci), group in in_cell.items():
        ys = {round(s.y, 1) for s in group if s.ordinal not in marker_ords and not s.blank}
        per_table.setdefault(ti, {}).setdefault(ri, set()).update(ys)
    for ti, rows in per_table.items():
        baselines = sorted({y for ys in rows.values() for y in ys}, reverse=True)
        if pitch is None:
            problems.append(f"page {pno} table {ti}: the document has no body line pitch to measure rows with")
            continue
        clusters: list[list[float]] = []
        for y in baselines:
            if clusters and clusters[-1][-1] - y <= pitch * _ROW_GAP_LINES:
                clusters[-1].append(y)
            else:
                clusters.append([y])
        tagged = [sorted(ys, reverse=True) for _, ys in sorted(rows.items()) if ys]  # a row with no text here has no place
        tagged.sort(key=lambda ys: -ys[0])
        if ti in gapless:
            # every tree row must START with its cells level: the first baseline of each cell
            starts: dict[int, list[float]] = {}
            for (t2, ri, _ci), group in in_cell.items():
                if t2 == ti:
                    ys2 = [s.y for s in group if s.ordinal not in marker_ords and not s.blank]
                    if ys2:
                        starts.setdefault(ri, []).append(max(ys2))
            for ri, tops_ in sorted(starts.items()):
                if max(tops_) - min(tops_) > pitch * 0.5:
                    problems.append(
                        f"page {pno} table {ti} row {ri}: its cells do not start on one baseline, so the tree's "
                        f"row is not a row of the page"
                    )
        elif [list(c) for c in clusters] != [list(t) for t in tagged]:
            problems.append(
                f"page {pno} table {ti}: the structure tree has {len(tagged)} rows here but text positions "
                f"give {len(clusters)} (a row merged with, or split from, its neighbour)"
            )
        tops = {ri: max(ys) for ri, ys in rows.items()}
        if sorted(tops, key=lambda r: -tops[r]) != sorted(tops):
            problems.append(
                f"page {pno} table {ti}: the structure tree lists its rows in a different order from the page (rows swapped)"
            )
        # Across pages too: a table's rows, in the tree's order, must run down the page and then
        # on to the next page. A swap of the last row of one page with the first of the next is
        # invisible to a within-page comparison. Each row is placed where it first appears.
        seen = row_order.setdefault(ti, {})
        for ri, top in tops.items():
            seen.setdefault(ri, (pno, -top))
        placed = [seen[r] for r in sorted(seen)]
        if placed != sorted(placed):
            problems.append(
                f"page {pno} table {ti}: the structure tree lists its rows in a different order from the pages "
                f"(rows swapped across a page break)"
            )
    left: dict[tuple[int, int], dict[int, float]] = {}
    for (ti, ri, ci), group in in_cell.items():
        xs = [s.x for s in group if s.ordinal not in marker_ords and not s.blank]
        if xs:
            left.setdefault((ti, ri), {})[ci] = min(xs)
    for (ti, ri), cells in sorted(left.items()):
        if sorted(cells, key=lambda c: cells[c]) != sorted(cells):
            problems.append(
                f"page {pno} table {ti} row {ri}: the structure tree lists its cells in a different order from "
                f"the page, left to right (cells swapped)"
            )
    return problems


def _extract_positional(reader, pdf_path, layout: PdfLayout) -> NarrativeBody:
    pages = range(layout.first_page, layout.last_page + 1)
    shows_by_page = {pno: read_page(reader.pages[pno - 1]) for pno in pages}

    accs: dict[tuple[int, int], _RowAcc] = {}
    row_order: dict[int, dict[int, tuple[int, float]]] = {}
    geo: dict = {"ncols": {}, "kinds": {}, "count": {}, "last": {},
                 "continues": layout.empty_first_column_continues, "gap": layout.row_gap_lines,
                 "tree_starts": layout.rows_split_by_tree}
    cell_of: dict[int, dict[int, tuple[int, int, int]]] = {pno: {} for pno in pages}
    if layout.untagged_tables:
        pass  # no tree: regions are found by their printed headings, page by page
    elif layout.tables == "tagged":
        tables = tagged_tables(reader)
        if not tables:
            raise ValueError(f"{pdf_path}: the layout declares tagged tables but the PDF has no structure tree")
        ti = -1
        for table in tables:
            inside = [layout.first_page <= p + 1 <= layout.last_page for p in table.pages]
            if not any(inside):
                continue
            if not all(inside):
                raise ValueError(f"{pdf_path}: a table straddles the declared page range {table.pages}")
            ti += 1
            for ri, row in enumerate(table.rows):
                accs[(ti, ri)] = _RowAcc(ti, ri, [c.kind for c in row.cells])
                for ci, cell in enumerate(row.cells):
                    for page_index, mcid in cell.refs:
                        cell_of[page_index + 1][mcid] = (ti, ri, ci)
    elif layout.untagged_tables:
        pass  # no tree: regions are found by their printed headings, page by page
    elif layout.tables == "geometry":
        tables = tagged_tables(reader)
        if not tables:
            raise ValueError(f"{pdf_path}: the layout declares tables but the PDF has no structure tree")
        ti = -1
        for table in tables:
            inside = [layout.first_page <= p + 1 <= layout.last_page for p in table.pages]
            if not any(inside):
                continue
            ti += 1
            first = table.rows[0]
            geo["ncols"][ti] = len(first.cells)
            geo["kinds"][ti] = [c.kind for c in first.cells]
            for ri, row in enumerate(table.rows):
                for ci, cell in enumerate(row.cells):
                    for page_index, mcid in cell.refs:
                        cell_of[page_index + 1][mcid] = (ti, ri, ci)
    elif layout.tables is not None:
        raise ValueError(f"unknown table mode {layout.tables!r}")

    typography = _typography(shows_by_page, cell_of)
    if layout.block_starts:
        geo["indent"] = _paragraph_indent(shows_by_page, pages)
        geo["page_indent"] = {pno: x for pno in pages if (x := _paragraph_indent(shows_by_page, [pno])) is not None}

    ex = {"header_lines": 0, "page_number_lines": 0, "footnote_lines": 0, "footnote_markers": 0}
    footnotes: dict[int, str] = {}
    markers: list[tuple[int, int, float]] = []
    entries: list = []
    problems: list[str] = []
    emphasis: list[str] = []
    start_entries: set[int] = set()  # entries (see `block_starts`)
    furniture_text: list[str] = []
    carried_on: list[int] = []
    expected = layout.footnote_first
    for pno in pages:
        res = _positional_page(reader.pages[pno - 1], pno, layout, typography, shows_by_page[pno], cell_of[pno], accs, geo, row_order)
        start_entries.update(len(entries) + i for i in res.block_starts)
        entries += res.items
        emphasis += res.emphasis_lines
        problems += res.table_problems
        if res.carry:
            carried_on.append(pno)
            if not footnotes:
                raise ValueError(f"page {pno}: footnote text with no footnote to continue")
            footnotes[expected - 1] += " " + " ".join(res.carry)
        ex["header_lines"] += res.furniture_lines
        furniture_text.extend(res.furniture_text)
        ex["page_number_lines"] += 1
        ex["footnote_lines"] += res.footnote_lines
        for n in sorted(res.footnotes):
            while expected in layout.unprinted_footnotes and n != expected:
                footnotes[expected] = ""
                expected += 1
            if expected is None or n != expected:
                raise ValueError(f"page {pno}: footnote {n} found where {expected} is next")
            footnotes[n] = res.footnotes[n]
            expected += 1
        markers += res.markers
        ex["footnote_markers"] += len(res.markers)
    marker_numbers = [n for k, (n, _, _) in enumerate(markers) if not (n in layout.repeated_footnote_markers and k and markers[k - 1][0] == n)]
    if marker_numbers != sorted(footnotes) or sorted(marker_numbers) != list(sorted(footnotes)):
        raise ValueError("footnote markers and footnote text do not reconcile in order")
    if layout.footnote_count is not None and len(footnotes) != layout.footnote_count:
        raise ValueError(f"{pdf_path}: {len(footnotes)} footnotes found, the layout declares {layout.footnote_count}")

    lines: list[str] = []
    placed: list[tuple[int, _RowAcc]] = []
    block_start_lines: list[int] = []
    for entry_no, item in enumerate(entries):
        if entry_no in start_entries and not isinstance(item, _RowAcc) and item.strip():
            block_start_lines.append(len(lines))
        if isinstance(item, _RowAcc):
            cells = [" ".join(" ".join(item.fragments.get(ci, [])).split()) for ci in range(len(item.kinds))]
            placed.append((len(lines), item))
            lines.append(" | ".join(cells))
            lines.extend(item.continuations)
        elif item.strip():
            lines.append(item)
    unplaced = [k for k in accs if accs[k] not in [a for _, a in placed]]
    if unplaced:
        raise ValueError(f"{pdf_path}: tagged rows {unplaced[:5]} have no text on the declared pages")
    lines, repairs, unreviewed = repair_split_words(lines, layout.short_words, layout.word_repairs, layout.not_splits)
    ex["word_repairs"] = len(repairs)
    rows = []
    headers = [index for index, _ in placed if lines[index] in layout.table_headers]
    if headers:
        ex["table_header_rows"] = len(headers)
        lines = [ln for i, ln in enumerate(lines) if i not in set(headers)]
        placed = [(index - sum(h < index for h in headers), acc) for index, acc in placed if index not in headers]
        block_start_lines = [i - sum(h < i for h in headers) for i in block_start_lines if i not in headers]
    if layout.block_starts:
        ex["closing_blocks"] = len(block_start_lines)  # how many blocks the page positions gave
    for index, acc in placed:
        cells = lines[index].split(" | ")
        if len(cells) != len(acc.kinds):
            raise ValueError(f"table {acc.table} row {acc.row}: a cell contains the cell separator or a repair split it: {lines[index][:200]!r}")
        rows.append(TableRow(index, acc.table, acc.row, cells, list(acc.kinds), sorted(acc.pages), len(acc.continuations)))
    if layout.table_continuation_blocks is not None:
        count = sum(row.continuations for row in rows)
        if count != layout.table_continuation_blocks:
            problems.append(f"{count} table continuation blocks found, the layout declares {layout.table_continuation_blocks}")
    # the emphasis lines are cross-checked against the (repaired) headings, so
    # they get the same reviewed repairs
    emphasis, _, _ = repair_split_words(emphasis, layout.short_words, layout.word_repairs, layout.not_splits)
    if len(headers) != layout.table_header_row_count:
        problems.append(
            f"{len(headers)} table header rows found and dropped, the layout declares {layout.table_header_row_count}"
        )
    if layout.table_rows_gapless and not layout.table_row_counts:
        problems.append("table_rows_gapless gives up counting rows by position, so the layout must declare table_row_counts")
    if layout.tables == "geometry" and not layout.table_row_counts:
        problems.append("tables='geometry' derives rows from spacing alone, so the layout must declare table_row_counts")
    if layout.table_row_counts:
        per_table: dict[int, int] = {}
        for r in rows:
            per_table[r.table] = per_table.get(r.table, 0) + 1
        got = tuple(per_table[t] for t in sorted(per_table))
        if got != layout.table_row_counts:
            problems.append(
                f"rows per table are {got}, the layout declares {layout.table_row_counts} "
                f"(a row merged with, or split from, its neighbour)"
            )
    return NarrativeBody(lines=lines, exclusions=ex, word_repairs=repairs, footnotes=footnotes,
                         unreviewed_repairs=unreviewed, positional_markers=markers, block_starts=block_start_lines,
                         table_rows=rows, table_problems=problems, emphasis_lines=emphasis,
                         carried_on=carried_on, furniture_text=furniture_text)



_ROMAN_ITEM = re.compile(r"^(?:i{1,3}|iv|v|vi{0,3}|ix|x{1,2}|xi{0,3})\.\s")
_PARA_OPEN = re.compile(r"^\d+(?:\.\d+)*\.\s")


def _restore_drawn(layout, pno, cleaned, headers, page_no, st):
    """One page of (text, opens-with-a-space) lines: count the glyph-less marker lines, give the declared
    lists their letters, and refuse a drawn line that closes a roman sub-list without being declared."""
    out = []
    for text, lead in cleaned:
        if any(h.fullmatch(text) for h in headers) or page_no.fullmatch(text):
            out.append(text)
            continue
        active = st["active"]
        if lead:
            st["lines"] += 1
            if active:
                paths = layout.drawn_paths.get(active[0])
                path = paths[active[2]] if paths else chr(ord("a") + active[2])
                marker = path.rsplit(".", 1)[-1] + ("." if "." in path else ")")
                text = f"{marker} {text}"
                active[1] -= 1
                active[2] += 1
                if active[1] == 0:
                    st["done"].append((active[0], active[2]))
                    st["active"] = None
                    st["after"] = active[0]
            elif st.get("after"):
                raise ValueError(
                    f"page {pno}: another marker is drawn after the declared list {st['after']!r} is complete and "
                    f"before the next numbered paragraph: the list has more items than layout.drawn_lists says "
                    f"({text[:60]!r})")
            elif st["last"] == "roman":
                raise ValueError(
                    f"page {pno}: a marker drawn without text follows a roman list and is not in a declared "
                    f"layout.drawn_lists entry, so it would land in the wrong unit: {text[:70]!r}")
            st["last"] = "lead"
        else:
            done = [d[0] for d in st["done"]]
            anchor = next((a for a, n in layout.drawn_lists if text.startswith(a) and a not in done), None)
            if anchor and not active:
                st["active"] = [anchor, dict(layout.drawn_lists)[anchor], 0]
                st["after"] = None
            elif active and _PARA_OPEN.match(text):
                raise ValueError(f"page {pno}: drawn list {active[0]!r} has {active[1]} items fewer than declared "
                                 f"before the next paragraph")
            if not st["active"] and (_PARA_OPEN.match(text) or _ROMAN_ITEM.match(text)):
                st["after"] = None
            st["last"] = ("roman" if _ROMAN_ITEM.match(text) else
                          "marker" if _PARA_OPEN.match(text) or re.match(r"^[a-z]\)\s", text) else st["last"])
        out.append(text)
    return out


def extract_body(pdf_path, layout: PdfLayout) -> NarrativeBody:
    from pypdf import PdfReader

    reader = PdfReader(str(Path(pdf_path)))
    if layout.last_page > len(reader.pages):
        raise ValueError(f"{pdf_path}: layout wants page {layout.last_page}, PDF has {len(reader.pages)}")
    if layout.positional_footnotes:
        return _extract_positional(reader, pdf_path, layout)
    headers = [re.compile(p) for p in layout.header_patterns]
    page_no = re.compile(layout.page_number_pattern)
    ex = {"header_lines": 0, "page_number_lines": 0, "footnote_lines": 0, "footnote_markers": 0}
    footnotes: dict[int, str] = {}
    tails: dict[int, str] = {}  # footnote number -> the part of its text that ran over onto the next page
    expected = layout.footnote_first
    body: list[str] = []
    drawn_on = layout.drawn_marker_lines is not None or bool(layout.drawn_lists)
    for anchor, paths in layout.drawn_paths.items():
        if len(set(paths)) != len(paths) or len(paths) != dict(layout.drawn_lists).get(anchor):
            raise ValueError(f"drawn paths for {anchor} must be unique and match the declared drawn lists")
    drawn_state = {"lines": 0, "last": None, "active": None, "done": []}

    for pno in range(layout.first_page, layout.last_page + 1):
        lines_raw = reader.pages[pno - 1].extract_text().split("\n")
        cleaned = [(_WS.sub(" ", ln.replace(" ", " ")).strip(), ln[:1] == " ") for ln in lines_raw]
        cleaned = [(t, lead) for t, lead in cleaned if t]
        raw = [t for t, _ in cleaned]
        if drawn_on:
            raw = _restore_drawn(layout, pno, cleaned, headers, page_no, drawn_state)
        page: list[str] = []
        after_header = not layout.header_every_page  # no header: the page number is the first line
        for ln in raw:
            if any(h.fullmatch(ln) for h in headers):
                ex["header_lines"] += 1
                after_header = True
                continue
            if after_header and page_no.fullmatch(ln):
                ex["page_number_lines"] += 1
                after_header = False
                continue
            after_header = False
            page.append(ln)

        cont = dict(layout.footnote_continuations).get(pno)
        if cont and footnotes:
            first = next((i for i, ln in enumerate(page) if re.match(rf"{expected}{_FOOTNOTE_GAP}\S", ln)), len(page))
            tail = page[first - cont:first]
            if len(tail) != cont or first - cont < 0:
                raise ValueError(f"page {pno}: {cont} lines of footnote continuation declared, found {len(tail)}")
            footnotes[max(footnotes)] += " " + " ".join(tail)
            tails[max(footnotes)] = " ".join(tail)
            ex["footnote_lines"] += cont
            page = page[:first - cont] + page[first:]
        if expected is not None:
            start = next((i for i, ln in enumerate(page) if re.match(rf"{expected}{_FOOTNOTE_GAP}\S", ln)), None)
            if start is not None:
                block, page = page[start:], page[:start]
                ex["footnote_lines"] += len(block)
                current = None
                for ln in block:
                    m = re.match(rf"{expected}{_FOOTNOTE_GAP}(\S.*)", ln)
                    if m:
                        current = expected
                        footnotes[current] = m.group(1)
                        page, removed = _strip_footnote_markers(page, current, dict(layout.footnote_hints).get(current))
                        if removed != 1:
                            raise ValueError(
                                f"page {pno}: footnote {current} marker found {removed} times in body, expected exactly 1"
                            )
                        ex["footnote_markers"] += removed
                        expected += 1
                    elif current is not None:
                        footnotes[current] += " " + ln
        body.extend(page)

    for k, text in sorted(footnotes.items()):
        if text.count("(") > text.count(")"):
            raise ValueError(f"footnote {k} ends with an unclosed bracket ({text[-40:]!r}): it runs over onto the next "
                             f"page; declare it in layout.footnote_continuations")
    if layout.footnote_count is not None and len(footnotes) != layout.footnote_count:
        raise ValueError(
            f"{pdf_path}: {len(footnotes)} footnotes found ({sorted(footnotes)[:1]}..{sorted(footnotes)[-1:]}), "
            f"the layout declares {layout.footnote_count}"
        )
    body = [ln for ln in body if ln.strip()]
    marks: list[tuple[int, str]] = []
    if layout.amendment_regions:
        kept: list[str] = []
        regions = [(re.compile(a), re.compile(b), ref) for a, b, ref in layout.amendment_regions]
        for ln in body:
            start = next((ref for rx_start, _, ref in regions if rx_start.fullmatch(ln)), None)
            if start is not None:
                marks.append((len(kept), start))
            elif any(rx_end.fullmatch(ln) for _, rx_end, _ in regions):
                marks.append((len(kept), ""))
            else:
                kept.append(ln)
                continue
            ex["amendment_markers"] = ex.get("amendment_markers", 0) + 1
        body = kept
    unresolved: list[str] = []
    joined_pairs: list[tuple[str, str]] = []
    auto_hyphens: list[list[str]] = []
    if layout.wrapped_hyphens:
        body, unresolved, joined_pairs, auto_hyphens = dehyphenate(body, layout.word_repairs)
    body, repairs, unreviewed = repair_split_words(body, layout.short_words, layout.word_repairs, layout.not_splits)
    repairs = joined_pairs + repairs
    unreviewed = unreviewed + [f"{u} (hyphen at a line end)" for u in unresolved if f"{u} (hyphen at a line end)" not in unreviewed]
    ex["word_repairs"] = len(repairs)
    drawn = {}
    if drawn_on:
        if drawn_state["active"]:
            raise ValueError(f"drawn list {drawn_state['active'][0]!r} ends the region with items still to come")
        done = [d[0] for d in drawn_state["done"]]
        missing = [a for a, _ in layout.drawn_lists if a not in done]
        if missing:
            raise ValueError(f"declared drawn lists not found in the body: {missing}")
        drawn = {"lines": drawn_state["lines"], "lists": [list(d) for d in drawn_state["done"]]}
        if layout.drawn_paths:
            drawn["paths"] = {a: list(paths) for a, paths in layout.drawn_paths.items()}
    if layout.line_splits:
        if marks:
            raise ValueError("line_splits cannot be combined with amendment regions: their marks are line indexes")
        for first, second in layout.line_splits:
            hits = [k for k, ln in enumerate(body) if ln.startswith(first + second)]
            if len(hits) != 1:
                raise ValueError(f"line split {first!r} + {second!r} matched {len(hits)} lines, expected exactly 1")
            body[hits[0]:hits[0] + 1] = [first, body[hits[0]][len(first):]]
        ex["line_splits"] = len(layout.line_splits)
    return NarrativeBody(lines=body, exclusions=ex, word_repairs=repairs, footnotes=footnotes,
                         unreviewed_repairs=unreviewed, amendment_marks=marks, footnote_tails=tails,
                         wrapped_hyphens=auto_hyphens if layout.wrapped_hyphens else None, drawn=drawn)
