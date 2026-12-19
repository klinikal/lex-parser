"""Output dataclasses for lex-parser's parsed JSON."""

import re
from dataclasses import dataclass, field

_WHITESPACE_RE = re.compile(r"\s+")

# Quoted replacement text (amendment articles quoting another document's
# provisions) carries leading/trailing quotation marks around the printed
# number/letter — stripped before matching a point key (points.py) or a
# paragraph's numbered lead text (core.py). Shared here because a second
# call site needed the identical character set.
QUOTE_CHARS = "‘’‛“”\"'"


def clean_text(tag):
    """Extract text from a tag, collapsing whitespace/nbsp without gluing words.

    get_text(strip=True) strips each individual text fragment before joining,
    so a text node that's only a space or \\xa0 (e.g. right before a footnote
    <a> tag) collapses to empty and the surrounding words run together
    (verified against the PDF: "Council (36) or" vs. the buggy "Council(36)or").
    Plain get_text() preserves those separating characters; we just need to
    collapse the resulting whitespace runs afterward.
    """
    return _WHITESPACE_RE.sub(" ", tag.get_text()).strip()


@dataclass
class TermUse:
    """A defined term (from the regulation's own Definitions article) found
    in a piece of body text — see sources/eu/definitions.py. One entry per
    distinct term per text-bearing node, not per occurrence — exact
    positions are recomputed at render time from this list, not stored
    here (offsets go stale, this doesn't).
    """

    term: str  # canonical term as printed in the glossary (Definition.term)
    citation_id: str  # where it's defined, e.g. "003.001.point_1"


@dataclass
class Amendment:
    """Provenance for a change made to a provision by later legislation.

    UK CLML marks amended text inline with <Addition>/<Substitution>/<Repeal>
    wrappers carrying a CommentaryRef, which resolves to prose in the
    document's <Commentaries> block. The body text stored on a node is always
    clean consolidated prose with those wrappers stripped — provenance lives
    here, never inline in the text.

    Always empty for EU documents: EUR-Lex publishes consolidated text with
    no equivalent markup.
    """

    type: str  # "addition" | "substitution" | "repeal" | "modification" (UK: applied with modifications) | "amendment" (NL: BWB `wijziging`, how it changed is not said)
    ref: str   # CommentaryRef, e.g. "key-7c643745fdaec35ac80955418bd87d9a"
    note: str  # resolved commentary prose, e.g. "Words in reg. 1(5) substituted..."


@dataclass
class Point:
    id: str
    key: str  # printed point key, e.g. "a" or "1" — never table position
    text: str
    # Deeper sub-clause nesting (e.g. a lettered point with its own
    # roman-numeral sub-points, or those with further dash-bulleted items) —
    # found via direct investigation (Art 3 point 16, Art 17/18/34/etc), not
    # assumed. Empty for points with no further nesting.
    sub_points: list["Point"] = field(default_factory=list)
    # Some points have a closing sentence AFTER their own sub_points table(s)
    # (e.g. DORA Art 20(1)(a): a lead clause, then (i)/(ii)/(iii), then "When
    # developing those draft regulatory technical standards, ..."). Found via
    # adversarial audit (2026-07-07) — `text` previously glued this straight
    # onto the lead, corrupting reading order. Empty when there's no such
    # trailing sentence.
    trailing_text: str = ""
    # Defined terms (from this regulation's own glossary) used in text/
    # trailing_text. Excludes a term's own defining point (no self-reference).
    terms_used: list[TermUse] = field(default_factory=list)
    # Set only when `id` was re-derived because the source id is wrong (UK:
    # a mis-nested point whose source id lacks its paragraph level, e.g.
    # regulation-40-c -> id regulation-40-2-c). Holds the original source id
    # so invariants can still find the source element. Empty otherwise.
    source_id: str = ""
    # The native citation string for this node: "regulation 5(1)(a)" for a UK
    # SI, "section 21(2)" for a UK Act, "Article 5(1)(a)" for EU.
    #
    # READ THIS FIELD WHEN CITING. The dataclass names (Article/Paragraph/
    # Point/Annex) are EUR-Lex-flavoured because this parser was EU-only
    # first, and renaming them would churn the whole codebase for no
    # functional gain. They are NOT the legally correct words for UK
    # material: what this codebase calls an Article is, in a UK statutory
    # instrument, a *regulation*, and in a UK Act a *section*. Citing UK
    # material as "Article 5" is wrong. `label` is populated for every
    # jurisdiction precisely so no consumer has to infer the right word from
    # the class name.
    label: str = ""
    # Provenance for text changed by later legislation — see Amendment.
    # Always empty for EU documents.
    amendments: list["Amendment"] = field(default_factory=list)


@dataclass
class Paragraph:
    id: str
    number: str  # printed form, verbatim: "5", "23A", "3ZA", "A1"
    text: str
    points: list[Point] = field(default_factory=list)
    # Same trailing-sentence-after-the-list case as Point.trailing_text, but
    # for a numbered paragraph whose own point table(s) are followed by a
    # closing sentence (e.g. MiCA Art 16(2)). Empty when there's none.
    trailing_text: str = ""
    terms_used: list[TermUse] = field(default_factory=list)
    # See Point.label for the full explanation.
    label: str = ""
    # Provenance for text changed by later legislation — see Amendment.
    # Always empty for EU documents.
    amendments: list["Amendment"] = field(default_factory=list)
    # 1-based position among siblings, for stable ordering only. NOT a parsed
    # number and carries no legal meaning — `number` is a string because UK
    # provisions inserted by amendment are numbered "23A", "3ZA", "A1", "1EB".
    ordinal: int = 0


@dataclass
class Article:
    type: str
    number: str  # printed form, verbatim: "5", "23A", "3ZA", "A1"
    id: str
    title: str
    paragraphs: list[Paragraph] = field(default_factory=list)
    # See Point.label for the full explanation.
    label: str = ""
    # Provenance for text changed by later legislation — see Amendment.
    # Always empty for EU documents.
    amendments: list["Amendment"] = field(default_factory=list)
    # 1-based position among siblings, for stable ordering only. NOT a parsed
    # number and carries no legal meaning — `number` is a string because UK
    # provisions inserted by amendment are numbered "23A", "3ZA", "A1", "1EB".
    ordinal: int = 0
    # Prose that sits outside any provision and has no article of its own, so
    # it is attached to the last article parsed. Same shape as
    # AnnexPart.trailing_text. EU: closing prose after numbered paragraphs.
    #
    # UK: a repealed Part's ". . ." placeholder sitting directly in Body.
    # Sweden: a stray table BETWEEN two provisions. Swedish content after the
    # LAST provision is deliberately NOT here — for FFFS that is the form
    # annex and it is ~35% of the text, so it becomes an Annex instead (see
    # sources/se/artifact.py::_close_tail). Putting it here mis-attributed it
    # to a § it does not belong to and hid it from the gateway's flat list.
    trailing_text: str = ""
    # Swedish consolidated text prints a provision TWICE when an amendment is
    # pending: the version in force now (carrying `ceases`) and the version
    # that replaces it (carrying `in_force_from`), both under the same printed
    # number. Both are kept — dropping either would answer "what does 2 § say"
    # with a date-dependent guess — so a consumer MUST check these before
    # quoting a provision as current. ISO dates, both empty when a provision
    # has no pending change, and always empty for EU/UK/FCA documents.
    in_force_from: str = ""
    ceases: str = ""


@dataclass
class Recital:
    type: str
    number: int
    id: str
    text: str
    terms_used: list[TermUse] = field(default_factory=list)


@dataclass
class AnnexPart:
    title: str | None  # None for annexes with no "Part A/B/C" sub-headers (e.g. V, VI)
    items: list[Point] = field(default_factory=list)
    # Prose <p class="oj-normal"> directly in the annex body that isn't a
    # part header or inside an item table — a lead-in sentence before the
    # part's own table(s), and/or a closing sentence after them (same shape
    # as Paragraph/Point.trailing_text). Found via 32025R0299 QA (2026-07-08):
    # a closing sentence after an annex's final item table was being
    # silently dropped. Empty when there's no such text.
    trailing_text: str = ""
    # See Point.label for the full explanation.
    label: str = ""
    # Provenance for text changed by later legislation — see Amendment.
    # Always empty for EU documents.
    amendments: list["Amendment"] = field(default_factory=list)


@dataclass
class Definition:
    """One entry in a regulation's own defined-terms glossary, extracted
    from its Definitions article — see sources/eu/definitions.py.
    """

    term: str  # canonical/first-listed term, e.g. "distributed ledger technology"
    aliases: list[str]  # additional quoted terms in the same entry, e.g. ["DLT"]
    text: str  # the full definition text
    citation_id: str  # e.g. "003.001.point_1"


@dataclass
class Annex:
    type: str
    # Printed roman numeral, e.g. "IV" — never assume <= a fixed count. None
    # for UK schedules, which are arabic-numbered ("Schedule 1"), not roman.
    roman: str | None
    # str(roman_to_int(roman)) for EU; the printed form, verbatim, for UK —
    # `number` is a string because UK schedules inserted by amendment are
    # numbered "1A", "12A", "A1" (see Paragraph.number/Article.number, same
    # reasoning: a letter suffix or prefix isn't an int and truncating it
    # to digits-only collides distinct schedules onto the same number).
    number: str
    id: str
    title: str
    parts: list[AnnexPart] = field(default_factory=list)
    # Annex IV is a literal data table (e.g. minimum capital by service
    # class), not a list of numbered items — kept as raw rows of cell text
    # rather than force-fit into parts/items. None for list-style annexes.
    data_table: list[list[str]] | None = None
    # See Point.label for the full explanation.
    label: str = ""
