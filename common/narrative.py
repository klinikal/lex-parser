"""Split a narrative document's body lines into the shared schema.

A narrative document (EBA Guidelines, FCA consultation papers) is numbered
paragraphs under headings, with lettered/roman points inside paragraphs. What
differs between publishers is only HOW those are printed, so that is all a
`NumberingScheme` declares — regexes and sequence names, no code. A new
publisher or a per-chapter numbering such as a consultation paper's "3.10"
is a new scheme, not a change here.

MAPPING (no new node fields; see common/schema.py):

    lowest heading     -> Article   (type "section"; an ancestor is a node only if its level is in
                                     `title_unit_levels`, then as an Article with no paragraphs)
    numbered paragraph -> Paragraph (number = printed, e.g. "14" or "3.10")
    a) / a. / i.       -> Point     (nested; key = "a", label "paragraph 14(a)")

`label` is what to cite. ids are `p14`, `p14.a`, `p18.c.a`.

THE SPLITTING RULES, because each one exists to avoid a real mis-parse:

  * A paragraph marker is accepted only if it is the NEXT number in its
    scope (global, or per-chapter for "3.10"-style schemes) AND a heading is
    already open. Continuity is what stops "4.32 to 4.37 of those Guidelines" at the
    start of a wrapped line from being read as anything; "a heading must
    be open" is what makes "1. Compliance and reporting" a chapter heading
    rather than paragraph 1.
  * A point marker is accepted only if it is the first of its kind or the
    successor of the previous sibling of its kind. Kind-by-kind sequences are
    what tell `i.` (roman, first item under paragraph 20) from `i.` (the
    ninth letter of an `a.` list), and what nest `a.` under `c)`.
  * A line that is none of these continues whatever is open. Text with
    nothing open to continue RAISES; it is never dropped.
"""

import re
from dataclasses import dataclass, field

from common.narrative_pdf import NarrativeBody, tidy
from common.schema import Amendment, Article, Paragraph, Point

_ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
          "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx"]


def sequence(name: str, count: int = 26) -> list[str]:
    if name == "alpha":
        return [chr(ord("a") + i) for i in range(26)][:count]
    if name == "roman":
        return _ROMAN[:count]
    if name in ("arabic", "bullet"):
        # a bullet has no printed key; it is numbered by its place in its list
        return [str(i) for i in range(1, count + 1)]
    raise ValueError(f"unknown sequence {name!r}")


def point_label(scheme, key: str) -> str:
    """How one point key reads in a citation: "(a)" for a printed key, " bullet 2"
    for a bullet, which prints no key and is numbered by position. A scheme with
    both bullets and printed arabic keys would be ambiguous here; it must not."""
    has = lambda name: any(r.sequence == name for r in scheme.points)
    return f" bullet {key}" if has("bullet") and not has("arabic") and key.isdigit() else f"({key})"


def next_suffix(last: str) -> str:
    """The letter that follows an insertion suffix: "" -> "A" (7.1.5A after 7.1.5), "A" -> "B"."""
    return "A" if not last else chr(ord(last) + 1)


def successor(name: str, key: str) -> str | None:
    seq = sequence(name, 99)
    return seq[seq.index(key) + 1] if key in seq and seq.index(key) + 1 < len(seq) else None


@dataclass(frozen=True)
class HeadingRule:
    level: int  # 1 = outermost
    pattern: str  # matches the whole line; named groups `number` and `title`
    # What the heading is called when it is the lowest one and becomes an
    # Article ("Title V"); None = the scheme's section_noun.
    noun: str | None = None
    # Accept the line only if it is the NEXT number in its scope: the pattern
    # then also names `n` (int) and optionally `scope`. Headings printed as a
    # bare "12 Pre-outsourcing analysis" are otherwise indistinguishable from
    # a wrapped line that starts with a date ("24 November 2010 ...").
    sequential: bool = False
    # Numbering restarts under this heading (an Annex whose items are "1.",
    # "2." again). Its articles, paragraphs and points are then identified and
    # labelled through it ("annex-I.p1", "Annex I, paragraph 1(a)"), so they
    # cannot collide with the guidelines' own paragraph 1. Needs `noun`, and
    # must be the LOWEST heading: a heading nested under it is refused.
    restart: bool = False
    # Identify the article through its noun ("sguideline-9", not "s9"), so that two kinds of heading
    # numbered alike (a chapter 3 and a Guideline 3) cannot collide. Implied by `restart`.
    qualify: bool = False
    # The printed heading occupies exactly this many lines. Without it a
    # heading keeps absorbing lines until a paragraph starts, which swallows an
    # unnumbered sentence that follows it ("In line with Title III, ...").
    lines: int | None = None
    # How many headings the document prints that this rule reads, declared. It is recorded in the output
    # (`extraction.declared_headings`) and asserted by the gate, so a heading that stops matching (a label no
    # longer read, the sequential count broken by one missed) fails the run instead of quietly turning into text.
    expected: int | None = None


@dataclass(frozen=True)
class PointRule:
    kind: str
    pattern: str  # the marker only, e.g. r"(?P<key>[a-z])\)"
    # "alpha" | "roman" | "arabic", or "bullet": a marker that prints no key
    # (the pattern still names a `key` group, matching the bullet itself); the
    # key served is the bullet's position in its list, "1", "2", ...
    sequence: str
    # Printed only at the start of a line, and the same token turns up inline in running
    # text ("(i) ... (ii) ..."). The gate's "marker-shaped token inside a unit" scan cannot
    # tell that from a merge, so it skips such a rule: a marker at a line start that was NOT
    # accepted is still caught (an unaccepted marker line fails).
    line_start_only: bool = False
    # A list printed in the SAME marker style as the list it sits in ("a." items under "a."): this rule
    # may only START a list while the innermost open point is of kind `nested_in`, and continues it
    # by its own sequence. List it before the rule it nests under.
    nested_in: str | None = None


@dataclass(frozen=True)
class NumberingScheme:
    noun: str  # "paragraph" — used in labels
    headings: tuple[HeadingRule, ...]
    literal_headings: dict[str, int] = field(default_factory=dict)  # exact line -> level
    # The marker only: named groups `number` (printed form), `n` (int to
    # continue) and optional `scope` (what numbering restarts under).
    paragraph: str = r"(?P<number>(?P<n>\d+))\."
    points: tuple[PointRule, ...] = ()
    first_number: int = 1
    # Lines (exact prefixes) that open like a marker but are running prose,
    # declared after a person read them: an undeclared one fails the gate.
    prose_line_starts: tuple[str, ...] = ()
    # Text between an opening ‘ at a line start and a closing ’ after sentence punctuation is
    # QUOTED from another document (an amending guideline quotes the text it inserts, lists and
    # numbering included): it is carried as text of the node that quotes it, and nothing inside
    # it is read as this document's structure. An unclosed quote raises.
    quotes: bool = False
    # A paragraph marker may be printed with no space after it ("10.Competent authorities ...").
    paragraph_gap_optional: bool = False
    # The second lines of headings that wrap (exact text), for a heading rule with `lines=1`: a title that
    # wraps is declared, and a heading is otherwise exactly its first line, so the intro paragraphs that
    # follow it are not read as more of it.
    heading_continuations: tuple[str, ...] = ()
    # When set, the gate fails a heading printed over more lines than this: text glued onto a heading
    # (a paragraph with no number to start it) is the failure this catches. Declared per scheme because
    # some documents print a four-line title.
    max_heading_lines: int | None = None
    # Declared gaps in the printed paragraph numbers, (last number, next number): a consolidation
    # keeps the numbers of the paragraphs it retains and prints "[deleted]" for the rest
    # (EBA/GL/2019/04 goes from 9 to 92). Any other jump is refused.
    jumps: tuple[tuple[int, int], ...] = ()
    # Headings printed INSIDE a paragraph's list ("Governance and exertion of control" between
    # items c) and d) of one numbered paragraph). They are printed headings (recorded, and not
    # counted as lost text) but start no article: the list goes on across them. Their words are
    # not served by any unit, the same standing as an ancestor heading.
    inline_headings: tuple[str, ...] = ()
    # An UNNUMBERED heading under a numbered one ("Risk factors" under each Guideline) is
    # identified through its parent ("sguideline-9.risk-factors"); otherwise the same heading
    # repeated under many parents would collide.
    qualify_unnumbered: bool = False
    # Numbered headings ("4.1", "4.1.1") printed inside a chapter whose paragraph numbering restarts at 1
    # (EBA/GL/2024/14: chapters 1-3 run 1-8, chapter 4 starts again at 1). Their paragraphs take the
    # restart heading's namespace, as unnumbered ones already do.
    numbered_under_restart: bool = False
    # Unnumbered headings printed under a restart heading (an appendix's sub-headings), with positional ids ("s-<n>")
    # rather than the slugs `qualify_unnumbered` makes, which collide when a title repeats. Their paragraphs take the
    # restart heading's namespace. Off by default.
    unnumbered_under_restart: bool = False
    # The source's last quotation is printed without its closing mark (EBA/GL/2024/01, paragraph 35).
    quote_may_run_to_end: bool = False
    section_noun: str = "section"
    # What each tagged table is, by the number of the section that holds it
    # ("2.3" -> "definition"). Only "definition" tables feed a glossary.
    tables: dict[str, str] = field(default_factory=dict)
    # The document's own title, printed as the first line(s) of the body, in this
    # order, before any heading ("Guidelines"). Not a heading and not served: it
    # would otherwise open a heading that makes "1. Scope" read as paragraph 1. It
    # is excused only at those positions, never wherever the same words recur.
    title_lines: tuple[str, ...] = ()
    # A hyphen with a space either side INSIDE a printed line ("regulated or not - to display")
    # is the author's dash, not a wrap artefact: the tidy rule that joins "sub - contractors"
    # cannot tell the two apart. Each one kept is DECLARED here, exactly as printed ("not - to"),
    # and the gate requires the body's spaced dashes to be exactly this list. Empty by default,
    # which is what EBA's pinned outputs need.
    keep_spaced_dashes: tuple[str, ...] = ()
    # A compound whose hyphen ends a line ("MiFID-" / "compliance"), which the extraction reads as "MiFID -":
    # declared as the extraction's "MiFID - compliance", served as "MiFID-compliance". Counted by the gate like a dash.
    wrapped_compounds: tuple[str, ...] = ()
    # Two further tidy rules for documents that set a suspended hyphen before "or"/"and" with a
    # stray space ("regional - or country-specific") or wrap a compound at its hyphen before a
    # capital ("non- EU"). Off by default so every other publisher's output stays as it was.
    wrapped_hyphen_rules: bool = False
    # Lines the PDF sets entirely in italics or bold that are running prose, not headings
    # ("Relevant legislation: Article 81(1) of MiCA."), exact lines, declared after a person
    # read them. They are served as text; the heading cross-check against the typography
    # leaves them out.
    emphasised_prose: tuple[str, ...] = ()
    # A block of text that starts back at the paragraph's own indent after a list of points (recorded
    # by the layout's `block_starts`) is a closing paragraph of the PARAGRAPH, not more text of the last
    # point: it goes to the paragraph's `trailing_text`, with any bullets it carries kept in the text
    # as "•". An introduction that refers back to an earlier point and has its own bullets is the
    # same case. Needs a layout with `block_starts`.
    closing_blocks: bool = False

    # Give an unnumbered heading's article the id `s-<ordinal>` instead of
    # `s-<slug of its title>`. Typographic headings repeat ("Introduction",
    # "Exclusions" under every chapter), and a repeated slug is a duplicate id.
    positional_heading_ids: bool = False
    # Positions that once held a unit which was not one (a table's label read as a heading), so its number is not used again
    # and every later id stays as it was: (n of the retired `s-<n>`, words printed where it stood), and the same for the k of
    # a retired `<article>.u<k>`. The gate looks for the words between the live ids on both sides of the number.
    retired_positions: tuple[tuple[int, str], ...] = ()
    retired_unnumbered: tuple[tuple[int, str], ...] = ()
    # Marker-shaped tokens the gate's in-text scan must let through, as
    # (regex, reason): the matched span is blanked before the scan, so only
    # that exact token in that exact context is excused, and every entry says
    # why. For prose that cites "section 4.1" or inlines "(a) ... (b) ...".
    # The scan itself stays on for every unit, points and trailing_text included.
    scan_ignore: tuple = ()
    # (line prefix, reason): inert lines that ARE the next marker and are
    # declared to be table or figure text after a person read them. An
    # undeclared one fails the gate (`Narrative.inert_markers`).
    inert_marker_ok: tuple = ()
    # Printed paragraph numbers the source does NOT print (a Handbook
    # provision deleted without a placeholder: FCG 7.1.3). Continuity passes
    # over exactly these; any other gap is still a failure.
    skipped_numbers: tuple = ()
    # Printed numbers that come BEFORE a scope's first number and sit outside
    # the count (the Handbook's "7.2.-1"): accepted once, at the start of their
    # scope, without moving the count.
    leading_numbers: tuple = ()
    # Heading levels whose headings are ALWAYS served as an article (a title unit), even when the
    # heading is followed at once by a deeper one and holds no paragraph of its own ("Chapter 2
    # Proposed changes" opening with its first sub-heading). Without this such a heading survives only
    # in the headings list and its words are served nowhere. The gate fails a declared level whose
    # heading has no article. Empty by default (an ancestor is then in `headings` and in no unit); every EBA, ESMA and FCA
    # scheme whose PDF lists such parents declares its levels, and the sections check (common/sections.py) fails a
    # heading the PDF's contents names that no unit carries.
    title_unit_levels: tuple = ()
    # Of those, the levels whose title units take their own id space ("h-<n>" for an unnumbered heading in a positional scheme, and
    # they leave the positional numbering of body units alone): the levels added after ids were published. A level left out keeps
    # the numbering it always had, so no existing id moves.
    title_unit_h_levels: tuple = ()

@dataclass
class NarrativeRow:
    """A table row served as one unnumbered paragraph."""

    paragraph_id: str
    article_id: str
    table: int
    cells: list[str]


@dataclass
class Narrative:
    articles: list[Article]
    headings: list[str]  # every heading as printed (number + title), in order
    unnumbered_paragraphs: int
    # Id of every article, paragraph and point in the order the source prints
    # its marker. The invariant compares this with what is served.
    trace: list[str] = field(default_factory=list)
    # Where each printed heading sits in the body: (first line, last line),
    # indexes into `NarrativeBody.lines`, parallel to `headings`; and which
    # heading each article is the lowest of (article id -> index into
    # `headings`). The fidelity check uses these instead of searching the body
    # for heading text, which finds "Subject matter" inside the chapter heading
    # "2. Subject matter, scope and definitions".
    heading_spans: list[tuple[int, int]] = field(default_factory=list)
    article_heading: dict[str, int] = field(default_factory=dict)
    # Every heading's printed number and (tidied) title, parallel to `headings`.
    heading_parts: list[tuple[str, str]] = field(default_factory=list)
    # The level of every printed heading, parallel to `headings`.
    heading_levels: list[int] = field(default_factory=list)
    # Lines that START with something shaped like a paragraph or point marker
    # but were not accepted as one (a numbering jump, a misread marker, a
    # cross-reference wrapped to a line start): (line index, the line). The
    # fidelity check fails on each unless the scheme declares it as prose.
    unaccepted_markers: list[tuple[int, str]] = field(default_factory=list)
    # Lines inside an open list that look like a heading printed between two items: an unmarked line that
    # starts a capital after a finished sentence, ends without punctuation, and is followed by a marker line
    # (line index, the line). The fidelity check fails on each unless the scheme declares it in
    # `inline_headings`: otherwise the heading is glued onto the end of the item before it.
    heading_like_in_list: list[tuple[int, str]] = field(default_factory=list)
    rows: list[NarrativeRow] = field(default_factory=list)
    # point id -> the kind of the PointRule that read its marker (a scheme may print "(a)" in one list and "a)" in another)
    point_kinds: dict[str, str] = field(default_factory=dict)
    title_lines: list[str] = field(default_factory=list)
    # node id -> the QUOTED lines of that node (tidied, joined): another document's text, which the
    # in-text boundary scan must not judge. The rest of the node (its lead-in) is still scanned.
    quoted: dict[str, str] = field(default_factory=dict)
    # the source's last quotation was never closed (allowed only inside the final paragraph)
    unclosed_quote: bool = False
    # Lines the extractor declared inert (table cells, figure labels) that are
    # exactly the marker the splitter would have accepted there. An inert line
    # may look like a marker; it may not BE the next one, or declaring it
    # inert would hide a real paragraph or point. The gate fails on each.
    inert_markers: list[tuple[int, str]] = field(default_factory=list)
    # How many headings each of the scheme's HeadingRules read, parallel to `scheme.headings`.
    rule_hits: list[int] = field(default_factory=list)
    # article id -> (noun, number) of the restart heading it sits under, where there is one
    article_restart: dict[str, tuple[str, str]] = field(default_factory=dict)
    # node id -> the amending reference whose marked span (A1 ... O) the node's text lies in
    amended_ids: dict[str, str] = field(default_factory=dict)


class UnmappedText(ValueError):
    pass


_QUOTE_OPEN = re.compile(r"^(?:\([ivx]+\)\s+)?‘")
_QUOTE_CLOSE = re.compile(r"[.;:?)]’[.]?$")  # sentence punctuation, then the closing quote
_QUOTE_END = re.compile(r"’[.]?$")  # any line ending in a quote mark: closes it only before a new unit


def restart_ns(noun: str, number: str) -> str:
    """The numbering namespace (and id prefix) under a restart heading: "annex-I", "annex"."""
    return f"{noun.lower()}-{number}" if number else noun.lower()


def restart_prefix(noun: str, number: str) -> str:
    """How labels under a restart heading start: "Annex I, " / "Annex, "."""
    return f"{noun} {number}, " if number else f"{noun}, "


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@dataclass
class _Heading:
    level: int
    number: str
    title: str
    continuing: bool
    noun: str | None = None
    index: int = -1  # position in the printed headings
    restart: bool = False
    lines: int | None = None
    qualify: bool = False


SPACED_DASH = re.compile(r"\w+ - (?!(?:and|or)\b)\w+")


def live_position(n: int, retired: tuple[tuple[int, str], ...]) -> int:
    """The n-th position when the `retired` ones are skipped."""
    for r, _ in sorted(retired):
        n += n >= r
    return n


def _unnumbered_here(article) -> int:
    """How many unnumbered paragraphs (not table rows) the article already has: the per-article ordinal that
    makes the labels of a `closing_blocks` document unique ("section 5.2 (unnumbered paragraph 3)")."""
    return sum(1 for p in article.paragraphs if not p.number and not re.search(r"\.r\d+$", p.id))


def _disambiguate_unnumbered(articles, scheme) -> None:
    """An article label that repeats (an unnumbered heading set under every guideline) leaves its unnumbered
    paragraphs with labels that collide across articles: each says which numbered paragraph it follows
    ("Supporting guidelines (unnumbered paragraph 2 after paragraph 26)"). The gate derives the same."""
    from collections import Counter

    counts = Counter(a.label for a in articles if a.paragraphs)
    for art in articles:
        if counts[art.label] < 2:
            continue
        last = ""
        for p in art.paragraphs:
            if p.number:
                last = p.number
            elif last and not re.search(r"\.r\d+$", p.id):
                old = p.label
                new = (old[:-1] + " " if old.endswith(")") else old + " (") + f"after {scheme.noun} {last})"
                p.label = new
                _relabel(p.points, old, new)


def _relabel(points, old, new) -> None:
    for pt in points:
        pt.label = new + pt.label[len(old):]
        _relabel(pt.sub_points, old, new)


def join_pieces(scheme: NumberingScheme, pieces) -> str:
    """Body lines joined and tidied the way the splitter joins a unit's lines: with the
    author's declared spaced dashes kept. Shared with the gate, which checks a served unit's
    spacing against exactly this."""
    if scheme.wrapped_hyphen_rules:
        # a line that ends at a hyphen (set "non -" or "non-") before a capital is one word: "non-MiCA"
        joined: list[str] = []
        for piece in pieces:
            if joined and re.search(r"[a-z] ?-$", joined[-1]) and piece[:1].isupper():
                joined[-1] = re.sub(r" ?-$", "-", joined[-1]) + piece
            else:
                joined.append(piece)
        pieces = joined
    text = " ".join(pieces)
    for phrase in set(scheme.wrapped_compounds):
        text = text.replace(phrase, phrase.replace(" - ", "-"))
    for phrase in set(scheme.keep_spaced_dashes):
        text = text.replace(phrase, phrase.replace(" - ", "\x00"))
    return tidy(text, scheme.wrapped_hyphen_rules).replace("\x00", " - ")


_TERMINAL = re.compile(r"[.?!;:)]$")


def _heading_like(prev: str, line: str, nxt: str, classify_point, para_rx) -> bool:
    """A line printed between two list items that is a heading: the item before it is finished, it starts a
    capital and ends without punctuation, and the next line opens an item or a paragraph."""
    if not (_TERMINAL.search(prev) and line[:1].isupper() and not _TERMINAL.search(line) and not line.endswith(",")):
        return False
    if len(line.split()) > 20 or classify_point(line) or para_rx.match(line):
        return False
    return bool(classify_point(nxt) or para_rx.match(nxt))


def split(body: NarrativeBody, scheme: NumberingScheme) -> Narrative:
    heading_rules = [(r, re.compile(r.pattern)) for r in scheme.headings]
    heading_last: dict[tuple[int, str], int] = {}
    para_rx = re.compile(scheme.paragraph)
    point_rules = [(r, re.compile(r.pattern)) for r in scheme.points]

    stack: list[_Heading] = []  # open headings, outermost first
    articles: list[Article] = []
    printed_headings: list[str] = []
    article: Article | None = None
    para: Paragraph | None = None
    point_stack: list[tuple[str, str, Point]] = []  # (kind, key, node)
    closing_parent = None  # the numbered paragraph whose closing blocks are being read
    closing_last = None  # the closing paragraph most recently opened
    block_starts = set(body.block_starts) if scheme.closing_blocks else set()
    last_n: dict[str, int] = {}
    last_sfx: dict[str, str] = {}  # scope -> the insertion suffix last accepted ("" for a plain number)
    buffers: dict[int, list[str]] = {}  # id(node) -> text pieces
    unnumbered = 0
    open_heading: _Heading | None = None
    order: list = []
    heads: dict[str, _Heading] = {}
    trace: list[str] = []
    spans: list[list[int]] = []
    article_heading: dict[str, int] = {}
    all_headings: list = []
    point_kinds: dict[str, str] = {}
    unaccepted: list[tuple[int, str]] = []
    # a PDF that sets headings in bold or italic says which lines can be a heading's wrapped
    # continuation: only those. (Without it, unnumbered text after a heading is swallowed.)
    emphasised = set(body.emphasis_lines)
    heading_like: list[tuple[int, str]] = []
    rows_by_line = {r.line: r for r in body.table_rows}
    narrative_rows: list[NarrativeRow] = []
    row_count: dict[str, int] = {}
    rule_hits = [0] * len(scheme.headings)
    multi_headings = {tuple(k.split("\n")): v for k, v in scheme.literal_headings.items() if "\n" in k}
    skip = 0
    titles: list[str] = []
    quoted_lines: dict[str, list[str]] = {}
    quote_para = None
    article_restart: dict[str, tuple[str, str]] = {}
    in_quote = False
    inert_hits: list[tuple[int, str]] = []
    marks = dict(body.amendment_marks)  # line index -> amending reference ("" ends the region)
    amended: dict[int, tuple[object, str]] = {}  # id(node) -> (node, reference)
    active_ref = ""

    def tidy_pieces(pieces) -> str:
        return join_pieces(scheme, pieces)

    def text_of(node) -> str:
        return tidy_pieces(buffers[id(node)])

    def append(node, line):
        buffers.setdefault(id(node), []).append(line)
        order.append(node)
        if active_ref:
            amended[id(node)] = (node, active_ref)

    title_units = [0]  # title units made so far, of any id form; the positional number of a body unit leaves them out

    def push_heading(level, number, title, continuing, noun=None, index=-1, rule=None, lines=None):
        nonlocal article, para, point_stack, open_heading
        if stack and article is None and open_heading is stack[-1] and stack[-1].level in scheme.title_unit_levels:
            ensure_article(True)  # a title unit: this heading is being replaced before any paragraph opened under it
        while stack and stack[-1].level >= level:
            stack.pop()
        if any(x.restart for x in stack) and not ((scheme.qualify_unnumbered and not number)
                                                  or (scheme.unnumbered_under_restart and not number)
                                                  or (scheme.numbered_under_restart and number)):
            raise UnmappedText(f"heading {title[:50]!r} sits under a numbering-restart heading; not supported")
        h = _Heading(level, number, title, continuing, noun, index,
                     bool(rule and rule.restart), rule.lines if rule else lines,
                     bool(rule and (rule.qualify or rule.restart)))
        all_headings.append(h)
        stack.append(h)
        open_heading = h
        article = None
        para = None
        point_stack = []

    def own_id(h):
        """The article id a heading would give: qualified by its noun, or plain."""
        if h.qualify:
            return f"s{(h.noun or '').lower()}-{h.number}" if h.number else f"s{(h.noun or '').lower()}"
        return f"s{h.number}" if h.number else f"s-{_slug(h.title)}"

    def ensure_article(title_unit=False):
        nonlocal article
        if article is None:
            h = stack[-1]
            title_unit = title_unit and h.level in scheme.title_unit_h_levels
            if title_unit:
                title_units[0] += 1
            ordinal = len(articles) + 1
            number = h.number
            aid = own_id(h)
            if not number and not h.qualify and scheme.positional_heading_ids:
                # a title unit (an ancestor heading served with no paragraph) counts in its own id space ("h-<n>"), so it
                # never moves the position a body unit's id is made of: ids are citations and must not change when
                # a heading is added
                if title_unit:
                    aid = f"h-{title_units[0]}"
                else:
                    aid = f"s-{live_position(ordinal - title_units[0], scheme.retired_positions)}"
            if scheme.qualify_unnumbered and not number:
                parent = next((x for x in reversed(stack[:-1]) if x.noun), None)
                if parent is not None:
                    aid = f"{own_id(parent)}.{_slug(h.title)}"
            restart_h = next((x for x in reversed(stack) if x.restart), None)
            if restart_h is not None:
                article_restart[aid] = (restart_h.noun or "", restart_h.number)
            noun = h.noun or scheme.section_noun
            article = Article(
                type=noun.lower(), number=number, id=aid, title="", ordinal=ordinal,
                label=f"{noun} {number}" if number else (h.noun or h.title),
            )
            articles.append(article)
            trace.append(article.id)
            heads[article.id] = h  # title is final only once continuation lines are in
            article_heading[article.id] = h.index
        return article

    def classify_point(line):
        for rule, rx in point_rules:
            m = rx.match(line)
            if not m:
                continue
            rest = line[m.end():]
            if rest and not rest[0].isspace():
                continue
            key = m.group("key")
            in_stack = next((i for i, (k, _, _) in enumerate(point_stack) if k == rule.kind), None)
            if rule.nested_in and in_stack is None and not (point_stack and point_stack[-1][0] == rule.nested_in):
                continue
            if rule.sequence == "bullet":
                key = str(int(point_stack[in_stack][1]) + 1) if in_stack is not None else "1"
                return rule, key, rest.strip(), in_stack
            if in_stack is not None:
                ok = key == successor(rule.sequence, point_stack[in_stack][1])
            else:
                ok = key == sequence(rule.sequence)[0]
            if ok:
                return rule, key, rest.strip(), in_stack
        return None

    def open_point(cls):
        rule, key, rest, idx = cls
        if idx is not None:
            del point_stack[idx:]
        parent = point_stack[-1][2] if point_stack else None
        chain = [p[1] for p in point_stack] + [key]
        pid = f"{para.id}." + ".".join(chain)
        label = para.label + "".join(point_label(scheme, k) for k in chain)
        node = Point(id=pid, key=key, text="", label=label)
        (parent.sub_points if parent else para.points).append(node)
        point_stack.append((rule.kind, key, node))
        point_kinds[pid] = rule.kind
        trace.append(node.id)
        append(node, rest)

    def starts_unit(text):
        first = text.split(" ", 1)[0]
        return bool(para_rx.fullmatch(first) or text in scheme.literal_headings
                    or any(rx.fullmatch(text) for _, rx in heading_rules))
    # Headings a publisher prints only typographically (a bold run-in line at
    # paragraph indent, which is text to a regex) are classified by the
    # extractor, which can see the font, and handed over as line -> level.
    typed = getattr(body, "heading_levels", None) or {}

    def _opens_paragraph(text):
        """The line starts with a paragraph marker (the whole marker, then a
        space or the end). Not "its first token IS the marker": a marker
        printed with a prefix ("FCG 7.1.4") is two tokens."""
        pm = para_rx.match(text)
        return bool(pm) and (len(text) == pm.end() or text[pm.end()].isspace())

    def _skip(scope, n, number, m):
        """Move `n` forward over numbers the scheme declares as not printed."""
        if not scheme.skipped_numbers:
            return n
        prefix = number[: m.start("n") - m.start("number")]
        while f"{prefix}{n}" in scheme.skipped_numbers:
            n += 1
        return n
    # Lines in table cells or figures (set by the extractor from position):
    # text, never a marker, whatever they start with.
    inert = getattr(body, "no_marker_lines", None) or frozenset()

    for line_no, line in enumerate(body.lines):
        if skip:
            skip -= 1
            continue
        line = line.strip()
        if line_no in marks:
            active_ref = marks[line_no]

        if not stack and line_no < len(scheme.title_lines) and line == scheme.title_lines[line_no]:
            titles.append(line)
            continue

        # 0. typographic heading: numbered if a rule of its level reads it,
        # otherwise an unnumbered heading of that level
        if line_no in typed:
            level = typed[line_no]
            number, title, noun = "", line, None
            hit_rule = None
            for idx, (rule, rx) in enumerate(heading_rules):
                hm = rx.fullmatch(line) if rule.level == level else None
                if not hm:
                    continue
                if rule.sequential:
                    key = (idx, hm.groupdict().get("scope") or "")
                    if int(hm.group("n")) != heading_last.get(key, 0) + 1:
                        continue
                    heading_last[key] = int(hm.group("n"))
                rule_hits[idx] += 1
                number, title, noun = hm.group("number"), hm.group("title"), rule.noun
                # only a rule that restarts numbering or qualifies ids is handed on: a typographic heading with any other
                # rule is pushed as it always was
                hit_rule = rule if (rule.restart or rule.qualify) else None
                break
            push_heading(level, number, title, False, noun, len(printed_headings), hit_rule)
            printed_headings.append(line)
            spans.append([line_no, line_no])
            continue

        # 0b. A row retains its id even if its description has further paragraphs or lists.
        row = rows_by_line.get(line_no)
        if row is not None:
            if not stack:
                raise UnmappedText(f"table row before any heading: {line[:60]!r}")
            art = ensure_article()
            k = row_count[art.id] = row_count.get(art.id, 0) + 1
            cells = [tidy_pieces([c]) for c in row.cells]
            para = Paragraph(id=f"{art.id}.r{k}", number="", text=" | ".join(cells),
                             label=f"{art.label}, row {k}", ordinal=len(art.paragraphs) + 1)
            art.paragraphs.append(para)
            trace.append(para.id)
            narrative_rows.append(NarrativeRow(para.id, art.id, row.table, cells))
            point_stack = []
            first = para
            paragraph_no = 1
            for offset in range(1, row.continuations + 1):
                block = body.lines[line_no + offset]
                cls = classify_point(block)
                if cls:
                    open_point(cls)
                    continue
                if any(rx.fullmatch(block.split()[0]) for _, rx in point_rules):
                    unaccepted.append((line_no + offset, block))
                paragraph_no += 1
                para = Paragraph(id=f"{first.id}.u{paragraph_no}", number="", text=tidy_pieces([block]),
                                 label=f"{first.label}, paragraph {paragraph_no}", ordinal=len(art.paragraphs) + 1)
                art.paragraphs.append(para)
                trace.append(para.id)
                point_stack = []
            skip = row.continuations
            point_stack = []
            para = None
            continue

        # 0a. the heading of an inserted text opens with its quotation mark ("(xii) ‘Guideline 21: ..."): the text under it
        # is that quotation, carried by one unnumbered paragraph of the heading's own article, not numbered text
        if (scheme.quotes and not in_quote and para is None and article is None and stack and open_heading is stack[-1]
                and open_heading.title.startswith("‘")
                and not (open_heading.continuing and line not in scheme.emphasised_prose
                         and (not emphasised or line in emphasised)
                         and (open_heading.lines is None or spans[-1][1] - spans[-1][0] + 1 < open_heading.lines
                              or line in scheme.heading_continuations))):
            art = ensure_article()
            unnumbered += 1
            para = Paragraph(id=f"{art.id}.u{live_position(unnumbered, scheme.retired_unnumbered)}", number="", text="",
                             label=(f"{art.label} (unnumbered paragraph {_unnumbered_here(art) + 1})"
                                    if scheme.closing_blocks else f"{art.label} (unnumbered paragraph)"),
                             ordinal=len(art.paragraphs) + 1)
            art.paragraphs.append(para)
            trace.append(para.id)
            point_stack = []
            in_quote = True

        # 0b. quoted text of another document
        # a line a heading rule reads is a heading even when it opens with a quote mark ("(xii) ‘Guideline 21: ...", the
        # heading of an inserted guideline): unless a quotation is already open, it is not the start of one
        if scheme.quotes and (in_quote or (para is not None and _QUOTE_OPEN.match(line)
                                           and not any(rx.fullmatch(line) for _, rx in heading_rules))):
            node = point_stack[-1][2] if point_stack else para
            if node is None:
                raise UnmappedText(f"quote with nothing open to carry it: {line[:60]!r}")
            append(node, line)
            quoted_lines.setdefault(node.id, []).append(line)
            quote_para = para
            nxt = body.lines[line_no + 1].strip() if line_no + 1 < len(body.lines) else ""
            closed = bool(_QUOTE_CLOSE.search(line)) or (
                bool(_QUOTE_END.search(line)) and (not nxt or starts_unit(nxt)))
            in_quote = not closed
            continue

        # 1a. a heading inside a paragraph's list
        if line in scheme.inline_headings and para is not None:
            h = _Heading(0, "", line, False, None, len(printed_headings))
            all_headings.append(h)
            printed_headings.append(line)
            spans.append([line_no, line_no])
            continue


        # 1. literal heading (printed on one line, or wrapped over several)
        wrapped = next((p for p in multi_headings
                        if tuple(x.strip() for x in body.lines[line_no:line_no + len(p)]) == p), None)
        if wrapped is not None:
            text = " ".join(wrapped)
            push_heading(multi_headings[wrapped], "", text, False, None, len(printed_headings))
            printed_headings.append(text)
            spans.append([line_no, line_no + len(wrapped) - 1])
            skip = len(wrapped) - 1
            continue
        if line in scheme.literal_headings:
            lit = scheme.literal_headings[line]
            level, nlines = lit if isinstance(lit, tuple) else (lit, None)
            push_heading(level, "", line, nlines is not None, None, len(printed_headings), lines=nlines)
            printed_headings.append(line)
            spans.append([line_no, line_no])
            continue

        # 2. paragraph marker (continuity + an open article decide it)
        m = None if line_no in inert else para_rx.match(line)
        if line_no in inert:
            im = para_rx.match(line)
            r_h = next((x for x in reversed(stack) if x.restart), None)
            r_ns = restart_ns(r_h.noun or "", r_h.number) if r_h else ""
            if (im and (len(line) == im.end() or line[im.end()].isspace()) and stack
                    and int(im.group("n")) == last_n.get(r_ns + "|" + (im.groupdict().get("scope") or ""),
                                                          scheme.first_number - 1) + 1):
                inert_hits.append((line_no, line))
            elif para is not None and classify_point(line):
                inert_hits.append((line_no, line))
        if m and (len(line) == m.end() or line[m.end()].isspace()
                  or (scheme.paragraph_gap_optional and line[m.end()].isupper())) and stack:
            scope = m.groupdict().get("scope") or ""
            n = int(m.group("n"))
            restart_h = next((x for x in reversed(stack) if x.restart), None)
            ns = restart_ns(restart_h.noun or "", restart_h.number) if restart_h else ""
            scope = ns + "|" + scope
            expected = _skip(scope, last_n.get(scope, scheme.first_number - 1) + 1, m.group("number"), m)
            # A number with an insertion suffix (the Handbook's "7.1.5A") repeats the
            # number it follows and carries the next letter; it does not advance the count.
            sfx = m.groupdict().get("sfx") or ""
            leading = m.group("number") in scheme.leading_numbers and scope not in last_n
            jumped = (last_n.get(scope, scheme.first_number - 1), n) in scheme.jumps
            accepted = leading or jumped or ((n == last_n.get(scope) and sfx == next_suffix(last_sfx.get(scope, ""))) if sfx else n == expected)
            if accepted:
                art = ensure_article()
                if not leading:
                    last_n[scope] = n
                    last_sfx[scope] = sfx
                number = m.group("number")
                para = Paragraph(
                    id=f"{ns}.p{number}" if ns else f"p{number}", number=number, text="",
                    label=(restart_prefix(restart_h.noun or "", restart_h.number) if ns else "") + f"{scheme.noun} {number}",
                    ordinal=len(art.paragraphs) + 1)
                art.paragraphs.append(para)
                trace.append(para.id)
                point_stack = []
                append(para, line[m.end():].strip())
                continue

        # 3. numbered heading
        hit = None
        for idx, (rule, rx) in enumerate(heading_rules):
            hm = rx.fullmatch(line)
            if not hm:
                continue
            if rule.sequential:
                key = (idx, hm.groupdict().get("scope") or "")
                if int(hm.group("n")) != heading_last.get(key, 0) + 1:
                    continue
                heading_last[key] = int(hm.group("n"))
            rule_hits[idx] += 1
            hit = (rule.level, hm.groupdict().get("number") or "", hm.group("title"), rule.noun, rule)
            break
        if hit:
            level, number, title, noun, rule = hit
            push_heading(level, number, title, True, noun, len(printed_headings), rule)
            printed_headings.append(line)
            spans.append([line_no, line_no])
            continue

        # 3b. a closing block of the paragraph (after its list of points): its own unit, so each served
        # unit is one source block. It is an unnumbered paragraph of the article (id `<article>.u<k>`),
        # and its bullets are its own points.
        if scheme.closing_blocks and para is not None and article is not None and line_no in block_starts:
            parent = closing_parent if closing_parent is not None and para is closing_last else para
            if not re.search(r"\.r\d+$", parent.id):  # not a table row; any other paragraph with a second block
                unnumbered += 1
                para = Paragraph(id=f"{article.id}.u{live_position(unnumbered, scheme.retired_unnumbered)}", number="", text="",
                                 label=f"{article.label} (unnumbered paragraph {_unnumbered_here(article) + 1})",
                                 ordinal=len(article.paragraphs) + 1)
                article.paragraphs.append(para)
                closing_parent = parent
                closing_last = para
                trace.append(para.id)
                point_stack = []
                append(para, line)
                continue

        # 4. point marker
        if para is not None and line_no not in inert:
            cls = classify_point(line)
            if cls:
                open_point(cls)
                continue

        # 5. continuation. A line that opens like a marker but was not accepted
        # as one is recorded: the gate refuses it unless the scheme declares it prose.
        first = line.split(" ", 1)[0]
        if line_no in inert:
            pass
        elif (_opens_paragraph(line) or any(rx.fullmatch(first) for _, rx in point_rules)) and line != first:
            unaccepted.append((line_no, line))
        elif _opens_paragraph(line) or any(rx.fullmatch(line) for _, rx in point_rules):
            unaccepted.append((line_no, line))
        if (open_heading is not None and open_heading.continuing and para is None and article is None
                and line not in scheme.emphasised_prose
                and (not emphasised or line in emphasised)
                and (open_heading.lines is None or spans[-1][1] - spans[-1][0] + 1 < open_heading.lines
                     or line in scheme.heading_continuations)):
            open_heading.title = (open_heading.title + " " + line).strip()
            printed_headings[-1] = printed_headings[-1] + " " + line
            spans[-1][1] = line_no
            continue
        if para is None:
            if not stack:
                raise UnmappedText(f"text before any heading: {line[:60]!r}")
            art = ensure_article()
            unnumbered += 1
            para = Paragraph(id=f"{art.id}.u{live_position(unnumbered, scheme.retired_unnumbered)}", number="", text="",
                             label=(f"{art.label} (unnumbered paragraph {_unnumbered_here(art) + 1})"
                                    if scheme.closing_blocks else f"{art.label} (unnumbered paragraph)"),
                             ordinal=len(art.paragraphs) + 1)
            art.paragraphs.append(para)
            trace.append(para.id)
            point_stack = []
            append(para, line)
            continue
        if point_stack and 0 < line_no < len(body.lines) - 1 and _heading_like(
                body.lines[line_no - 1], line, body.lines[line_no + 1], classify_point, para_rx):
            heading_like.append((line_no, line))
        append(point_stack[-1][2] if point_stack else para, line)

    amended_ids = {node.id: ref for node, ref in amended.values()}
    for node, ref in amended.values():
        node.amendments.append(Amendment(
            type="amendment", ref=ref,
            note=f"Text marked as amended by {ref} in the publisher's consolidated version"))
    if in_quote:
        last = articles[-1].paragraphs[-1] if articles and articles[-1].paragraphs else None
        if not scheme.quote_may_run_to_end:
            raise UnmappedText("a quotation opened with ‘ was never closed")
        if quote_para is None or quote_para is not last:
            raise UnmappedText("an unclosed quotation is allowed only inside the final paragraph")
    if stack and article is None and open_heading is stack[-1] and stack[-1].level in scheme.title_unit_levels:
        ensure_article(True)  # the last heading of the document held no body
    seen: set[int] = set()
    for node in order:
        if id(node) in seen:
            continue
        seen.add(id(node))
        node.text = text_of(node)
    if scheme.closing_blocks:
        _disambiguate_unnumbered(articles, scheme)
    for art in articles:
        art.title = tidy(heads[art.id].title, scheme.wrapped_hyphen_rules)
    printed = [tidy(h, scheme.wrapped_hyphen_rules) for h in printed_headings]
    return Narrative(articles=articles, headings=printed, unnumbered_paragraphs=unnumbered, trace=trace,
                     heading_spans=[(a, b) for a, b in spans], article_heading=article_heading,
                     heading_parts=[(h.number, tidy(h.title, scheme.wrapped_hyphen_rules)) for h in all_headings],
                     heading_levels=[h.level for h in all_headings], unaccepted_markers=unaccepted, heading_like_in_list=heading_like, rule_hits=rule_hits,
                     rows=narrative_rows, point_kinds=point_kinds, title_lines=titles,
                     quoted={k: tidy(" ".join(v), scheme.wrapped_hyphen_rules) for k, v in quoted_lines.items()},
                     unclosed_quote=in_quote, inert_markers=inert_hits, article_restart=article_restart, amended_ids=amended_ids)
