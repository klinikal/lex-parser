"""The top-level sections of a guidance document, read from the PDF by something that is not the parser.

BLOCKING (unlike common/landing.py, which is advisory). Guidance needs every word in order and the right
top-level sections; where a paragraph or point starts is best effort.

The parser derives its headings from typography and the scheme. This reads the same sections from the file's own
table of contents instead, and compares titles and order:

  1. the PDF outline (bookmarks), where present; else
  2. the printed contents page(s): lines that end in a page number, before the body; else
  3. nothing: the result says so (`source is None`) and the document is NOT proved by this check.

The rule, applied to the document's printed headings in reading order, `headings`, with the level of each:
  * every top-level heading the parse found is in the independent list, in order (an invented, renamed or
    reordered section fails);
  * every independent entry that lies between the first and last of those, at the outline's own top level (or
    any entry of a contents page), is among the parse's headings of any level, in order (a section the parse
    folded into the one before, or dropped, fails);
  * every independent entry that matches a parsed heading, AT ANY LEVEL, is carried by a unit of the output: a
    parent heading ("Title III", "4. Guidelines", "FCG 10 Safeguarding") that holds no paragraph of its own is
    served only if the scheme lists its level in `title_unit_levels`, and one that is not is found by the
    comparison and then served nowhere. This is the check that makes a PASS mean "the section can be looked up
    by its title", not only "the parse saw the heading".

WHAT A CLEAN RUN DOES NOT PROVE
  * A printed heading the outline has no entry for is declared by the publisher's `unlisted` list (JMLSG's hand-made
    bookmarks join and omit annexes); it is skipped by the check above, never compared.
  * Titles are compared exactly after dropping numbering, page numbers, case and punctuation: a section renumbered
    or given a different number is not seen. Order is. A one-word change, a plural, a truncation or an extension
    is a different title and fails; a contents page that words a title differently declares the pair (`variants`).
  * The served-unit rule above covers the entries the PDF's list names. A parent heading the list leaves out (a
    contents page that stops at the chapters) is not compared, so it is served or not by the scheme's declaration
    alone; the gate's `title_unit_levels` rule (common/invariants.py) holds every declared level to it.
  * A front or back matter section the parse DOES carry (a "Preface") is never reported missing: reaching one ends
    the walk outward from the parsed sections (see _BOUNDARY), so dropping it is not seen. Neither is a section
    the contents page leaves out, or an outline that files a top-level section below the top (EBA/GL/2024/01's
    standard opening sections; ESMA 1323's "3 Purpose").
  * Which independent entries are body sections is decided by the page each points at (its title's trailing
    page number, else its bookmark's page), within two pages of the document's body region; an entry with no
    page is in the body when it lies between the first and last entries the parse also has, so a document
    whose only evidence is page-less cannot see its first or last section dropped. Front and back matter are
    outside the body region by declaration.
  * An outline whose own levels are irregular (ESMA puts "4.1" at level 0 beside "4") is read as it is; the
    any-level rule above is what tolerates that.
"""

import difflib
import re
from dataclasses import dataclass, field

_NUM = re.compile(r"(?i)^\s*(?:(?:chapter|section|part)\s+\d+|\(?[A-Za-z]?\d+(?:\.\d+)*[.)]?|[IVXivx]+[.)])\s+")
_TAIL = re.compile(r"[\s.·…]*\s\d{1,3}\s*$")


def title_key(text: str) -> str:
    t = text.replace("\x07", " ").replace("\xa0", " ")
    t = _TAIL.sub("", t)
    t = _NUM.sub("", t.strip())
    t = _TAIL.sub("", t)
    return re.sub(r"[\W_]+", "", t.lower())


# Front and back matter a publisher puts around the body, by title (numbering, case and punctuation dropped). A
# section of the body is never one of these, so reaching one ends the walk outward from the parsed sections.
_BOUNDARY = {"contents", "tableofcontents", "cover", "preface", "foreword", "executivesummary", "background",
             "backgroundandrationale", "accompanyingdocuments", "guidelines", "references", "abbreviations"}
_BOUNDARY_START = ("annex", "appendix", "appendices")
_PAGE = re.compile(r"\s(\d{1,3})\s*$")


def _entry_pages(reader, entries, source, errors=None):
    """The page each entry points at: the number its title ends with (printed page), else, for an outline whose
    bookmarks open more than one page, the page its bookmark opens (1-based). None when it does not say."""
    pages = [int(m[1]) if (m := _PAGE.search(t.replace("\xa0", " "))) else None for _, t in entries]
    if source == "outline":
        dests: list[int | None] = []

        def one(it):
            try:
                return reader.get_destination_page_number(it) + 1
            except Exception:  # an attachment or a dead link opens no page
                return None

        def walk(items):
            for it in items:
                walk(it) if isinstance(it, list) else dests.append(one(it))

        try:
            walk(reader.outline)
        except Exception as e:
            dests = []
            if errors is not None:
                errors.append(f"outline bookmarks unreadable: {e!r}")
        if len(dests) == len(entries) and len({d for d in dests if d}) > 1:
            pages = [p if p is not None else d for p, d in zip(pages, dests)]
    return pages


def _is_boundary(key: str) -> bool:
    return key in _BOUNDARY or key.startswith(_BOUNDARY_START)


def indep_key(text: str) -> str:
    return title_key(text)


@dataclass
class Sections:
    source: str | None = None  # "outline", "contents" or None
    compared: int = 0  # independent entries compared
    problems: list[str] = field(default_factory=list)
    # reasons a source could not be read (an outline or contents page that raised): a `source` of None with this
    # set is "could not check", not "nothing to check"
    unreadable: list[str] = field(default_factory=list)


def _outline(reader, errors=None) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []

    def walk(items, depth):
        for it in items:
            if isinstance(it, list):
                walk(it, depth + 1)
            else:
                out.append((depth, it.title or ""))

    try:
        walk(reader.outline, 0)
    except Exception as e:  # a malformed outline is "no outline", not a crash
        if errors is not None:
            errors.append(f"outline unreadable: {e!r}")
        return []
    return out


_FURNITURE = re.compile(r"\bPage \d{1,3} of \d{1,3}$")
_LINE = re.compile(r"^(?P<t>\S.{3,}?)[\s.·…]*\s(?P<p>\d{1,3})$")


def _contents(reader, first_page: int, errors=None) -> list[tuple[int, str]]:
    """Lines ending in a page number on the pages before the body (or the first ten)."""
    out = []
    for i in range(0, max(1, min(first_page, 10))):
        try:
            text = reader.pages[i].extract_text() or ""
        except Exception as e:
            if errors is not None:
                errors.append(f"contents page {i + 1} unreadable: {e!r}")
            continue
        pending = ""
        for line in text.splitlines():
            line = line.strip()
            # running page furniture ("Financial Conduct Authority  Page 2 of 27") ends in a number too: it is not an entry
            if _FURNITURE.search(line):
                continue
            m = _LINE.match(line)
            if m and re.search(r"[A-Za-z]{3}", m["t"]) and "www." not in m["t"] and len(m["t"]) < 160:
                # a title wrapped over two lines: the second starts in lower case and carries the page number
                out.append((0, f"{pending} {m['t']} {m['p']}" if pending and m["t"][:1].islower() else f"{m['t']} {m['p']}"))
                pending = ""
            else:
                pending = line
    return out


def check_sections(pdf_path, headings: list[str], levels: list[int], first_page: int, last_page: int | None = None, variants: dict[str, str] | None = None, unlisted: tuple = (), declared: tuple[str, ...] = (), served: set[int] | None = None) -> Sections:
    import pypdf

    res = Sections()
    reader = pypdf.PdfReader(str(pdf_path))
    if declared:
        # the document declares its printed headings (its PDF has no outline or contents page for the body, only
        # one for the report around it): they are the independent list
        entries, res.source = [(0, t) for t in declared], "declared sections"
    else:
        entries = _outline(reader, res.unreadable)
        if len([1 for d, _ in entries if d == 0]) >= 3:
            res.source = "outline"
        else:
            entries = _contents(reader, first_page, res.unreadable)
            res.source = "contents" if len(entries) >= 3 else None
    if res.source is None:
        return res
    if not headings:
        res.problems.append("the parse found no headings at all")
        return res
    top = min(levels)
    tops = [h for h, l in zip(headings, levels) if l == top]
    parse_all = [title_key(h) for h in headings]
    indep_all = [title_key(t) for _, t in entries]
    # Titles are compared EXACTLY (after dropping numbering, case and punctuation). A document whose contents page
    # words a title differently from its printed heading ("... Regime" / "... Regime and our response") declares
    # that pair in `variants` (independent title -> printed title), with the reason beside it: a near match is
    # never accepted, because a one-word change ("suitability" / "stability") is a different section.
    var = {title_key(a): title_key(b) for a, b in (variants or {}).items()}
    indep_all = [var.get(k, k) for k in indep_all]
    if res.source == "outline":
        # a hierarchical outline names the top level: each parsed top-level heading must be in it, in order
        pos = 0
        for h in tops:
            if h in unlisted:  # declared: the outline has no entry for this printed heading
                continue
            try:
                at = indep_all.index(next((k for k in parse_all if k == title_key(h)), title_key(h)), pos)
            except ValueError:
                res.problems.append(f"parsed top-level section {h!r} is not in the PDF's outline (or is out of order)")
                continue
            pos = at + 1
    # (a contents page lists what its author chose, and the EBA's amending guidelines leave out the standard sections
    # their text opens with, so it cannot say a parsed section is invented; it can only say one is missing)
    # every independent top-level entry from the first to the last that the parse also has, is a parsed heading, in
    # order: the longest in-order match, so a title that recurs (a "Guidelines on x" chapter and its title) cannot
    # pull the window off
    pages = _entry_pages(reader, entries, res.source, res.unreadable)
    # a printed page number is a page off the PDF's page index; a bookmark's page is exact
    slack = [0 if (res.source == "outline" and not _PAGE.search(t.replace('\xa0', ' '))) else 1 for _, t in entries]

    def _elsewhere(i):
        """An entry that points outside this document's body region: another document's section, when one
        contents page serves several (two guidelines published in one Final Report share it)."""
        return last_page is not None and pages[i] is not None and not first_page - slack[i] <= pages[i] <= last_page + slack[i]

    # an entry another document's section (a shared contents page) cannot match this document's heading
    indep_all = [f"\0{i}" if _elsewhere(i) else k for i, k in enumerate(indep_all)]
    matched: set[int] = set()
    unserved: list[str] = []
    for i, j, n in difflib.SequenceMatcher(None, indep_all, parse_all, autojunk=False).get_matching_blocks():
        matched.update(range(i, i + n))
        # `served` is the set of heading indexes some unit carries. A heading the PDF's own list names that no unit
        # carries is found by the comparison above (it is in `headings`) and then served nowhere: an agent cannot
        # look the section up by its title. Compared at every level, not only the top one.
        if served is not None:
            unserved += [f"the PDF's {res.source} lists {entries[i + k][1].strip()!r}; the parse has that heading but "
                         f"no unit carries it (add its level to the scheme's title_unit_levels)"
                         for k in range(n) if j + k not in served]
    res.problems += unserved
    if matched:
        first_at, last_at = min(matched), max(matched)
        for i, (d, t) in enumerate(entries):
            if first_at <= i <= last_at and d == 0 and not _elsewhere(i):
                res.compared += 1
                if i not in matched:
                    res.problems.append(f"the PDF's {res.source} lists section {t.strip()!r} that the parse has no heading for")
        # the window above starts and ends at the first and last section the parse HAS, so a dropped first or last
        # section would sit just outside it. Walk outward from each end: entries are body sections, so missing,
        # until one is front or back matter (it points at a page outside the body region, or its title is one a
        # publisher gives such matter: _BOUNDARY), after which nothing is compared.
        for sign, start in ((-1, first_at), (1, last_at)):
            i = start + sign
            while 0 <= i < len(entries):
                d, t = entries[i]
                if d == 0:
                    if _elsewhere(i) or _is_boundary(indep_key(entries[i][1])):
                        break
                    if indep_all[i] in parse_all:  # the title recurs in the parse (a part and its first chapter): not missing
                        i += sign
                        continue
                    res.compared += 1
                    res.problems.append(f"the PDF's {res.source} lists section {t.strip()!r} "
                                        f"{'before the first' if sign < 0 else 'after the last'} section the parse has")
                i += sign
    return res


def check_document_sections(pdf_path, body, scheme, first_page: int, last_page: int | None = None, variants: dict[str, str] | None = None, unlisted: tuple = (), declared: tuple[str, ...] = ()) -> Sections:
    """check_sections for a parsed document: the headings are the ones the splitter read from `body`."""
    from common.narrative import split

    narrative = split(body, scheme)
    return check_sections(pdf_path, narrative.headings, narrative.heading_levels, first_page, last_page, variants, unlisted, declared,
                          served=set(narrative.article_heading.values()))
