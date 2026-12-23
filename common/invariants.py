"""Mechanical completeness checks shared by every source, and the gate for
narrative guidance PDFs (`check_guidance_document`).

Each legislation source keeps its own gate in `sources/<name>/invariants.py`
(`check_uk_document`, `check_se_document`, `check_ca_document`,
`check_nl_document`, `check_ie_document`, `check_au_document`); read the
module docstring there, and the source README, for what that gate does and
does not prove. This module imports nothing from `sources/`.

Returns a list of human-readable problems rather than raising, so a caller
can report every failure at once instead of one per run.
"""

import re
from bisect import bisect_right
from collections import Counter

from common.narrative_pdf import tidy
from common.narrative import (
    SPACED_DASH, _slug, join_pieces, live_position, next_suffix, point_label, restart_ns, restart_prefix, sequence, split, successor,
)


_WHITESPACE_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def label_duplicates(units, *, allow_split_containers=True):
    """Served labels that more than one unit carries, minus the cases where sharing is the design.

    `units`: dicts with `id`, `label`, `parent` (id or None), `numbered` (the unit has its own printed number)
    and `has_text`. A label is a citation, so two units answering to one is a unit a reader cannot name. Allowed,
    by category (each only where stated):

    - ``own_words``: a container and its ONE unnumbered child, which is the container's own words ("section 5"
      and its lead paragraph, a schedule and its single unnamed part, a quoted block and the block inside it).
      A second unnumbered child of the same container is not allowed: it is a duplicate.
    - ``split_container`` (when allowed): text-less containers that repeat one label because the source splits one provision's
      children between two blocks (Bank Act, quoted amendments of section 316): every child carries its own label.

    Returns [(label, [ids of the units that cannot be told apart])], in served order, empty if every label is
    unique or allowed.
    """
    units = list(units)
    by_label = {}
    for unit in units:
        by_label.setdefault(unit["label"], []).append(unit)
    children = {}
    for unit in units:
        children.setdefault(unit["parent"], []).append(unit)
    out = []
    for label, group in by_label.items():
        if len(group) < 2 or not label:
            continue
        ids = {u["id"] for u in group}
        allowed, claimed = set(), set()
        for unit in group:
            parent = unit["parent"]
            if parent in ids and not unit["numbered"] and parent not in claimed:
                claimed.add(parent)  # the parent's own words: one per parent
                allowed.add(unit["id"])
        rest = [u for u in group if u["id"] not in allowed]
        if allow_split_containers and len(rest) > 1 and all(not u["has_text"] and children.get(u["id"]) for u in rest):
            child_labels = [c["label"] for u in rest for c in children[u["id"]]]
            if len(child_labels) == len(set(child_labels)):
                continue  # split_container
        if len(rest) > 1:
            out.append((label, [u["id"] for u in rest]))
    return out


# --- Guidance (narrative PDFs) ----------------------------------------------
#
# EBA Guidelines and (later) consultation papers have no structure in the
# source: the "tree" is typography, derived by common/narrative.py. There is
# no declared total to reconcile against (UK's NumberOfProvisions) and no
# third party's artifact to diff against (Sweden's lagen.nu). So this is
# built from the two things that CAN be checked mechanically, and it ships
# with the parser because a parser without its gate would let that loss through.

GUIDANCE_EXCLUSION_KINDS = frozenset(
    {"header_lines", "page_number_lines", "footnote_lines", "footnote_markers", "word_repairs", "decoration_lines",
     "table_header_rows", "closing_blocks", "amendment_markers",
     "margin_note_lines", "page_note_lines", "footnote_rules", "heading_overprints", "line_splits", "figure_lines",
     "repeated_box_headers"}
)


def _canon(text: str) -> str:
    """Whitespace-free form. Whitespace is the one thing the extraction
    legitimately normalises (line wraps, " ," -> ","), so it is the one thing
    the comparison ignores — which also means a lost or added SPACE is
    invisible here."""
    return re.sub(r"\s+", "", text)


def _alnum(text: str) -> str:
    return re.sub(r"[\W_]+", "", text)


def _walk_nodes(node):
    yield node
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        yield from _walk_nodes(child)


def _guidance_units(articles):
    """Every served text chunk, in reading order: (where, text)."""
    for a in articles:
        heading = f"{a.get('number') or ''} {a.get('title') or ''}".strip()
        yield f"article {a.get('id')} heading", heading
        for p in a.get("paragraphs") or []:
            yield f"paragraph {p.get('id')}", p.get("text") or ""
            yield from _guidance_points(p.get("points") or [])
            if p.get("trailing_text"):
                yield f"paragraph {p.get('id')} trailing_text", p["trailing_text"]


def _guidance_points(points):
    for pt in points:
        yield f"point {pt.get('id')}", pt.get("text") or ""
        yield from _guidance_points(pt.get("sub_points") or [])
        if pt.get("trailing_text"):
            yield f"point {pt.get('id')} trailing_text", pt["trailing_text"]


def _heading_nouns(scheme) -> dict[str, str]:
    """Article `type` -> the noun its label uses, as the scheme declares them
    ("section", and "Title" for a rule that names one)."""
    nouns = {scheme.section_noun.lower(): scheme.section_noun}
    nouns.update({r.noun.lower(): r.noun for r in scheme.headings if r.noun})
    return nouns


def _restart_types(scheme) -> set[str]:
    """Article types whose heading restarts numbering (an Annex)."""
    return {r.noun.lower() for r in scheme.headings if r.restart and r.noun}


def _guidance_positions(articles, scheme, narrative, row_ids=frozenset()):
    """(node, id, label) for every article, paragraph and point, in reading
    order, where id and label are what the node's POSITION in the tree
    implies: the source's own article at that position (re-derived from the
    body, not read from the output), the restart heading it sits under, and
    each node's parent chain plus own printed marker. Never read from the
    node's own id/label fields, which a mutation can leave pointing at the old place.

    `row_ids` are the ids of the table-row paragraphs the BODY yields (not the
    output's claim): a served paragraph with one of those ids is the k-th row
    of its article. Further paragraphs in a row are numbered within it.
    """
    unnumbered = 0

    def _alabel(a):
        n = a.get("number") or ""
        return (f"{_heading_nouns(scheme).get(a.get('type'), scheme.section_noun)} {n}" if n else (a.get("title") or ""))

    # an article label that repeats (an unnumbered heading set under every guideline) gives its unnumbered
    # paragraphs no unique label by itself: those say which numbered paragraph they follow
    repeated = ({lab for lab, c in Counter(_alabel(a) for a in articles if a.get("paragraphs")).items() if c > 1}
                if scheme.closing_blocks else set())
    source = narrative.articles
    ptr = 0
    for k, a in enumerate(articles):
        # A served article is matched to the source article it CLAIMS to be, looking only forward, so one
        # that was removed shows up as missing (and the ones after it keep their own positions) instead of
        # shifting every later article onto the wrong source. An id that matches nothing falls back to the
        # next source article in order, and then the id and label comparison fails the node.
        # The source articles the scan steps over are NOT forgotten here: the source's marker trace is
        # compared with the served one below ("served markers differ"), which names each as missing
        # (sources/eba/tests/test_article_matching.py removes, duplicates, reorders and renames articles).
        j = next((x for x in range(ptr, len(source)) if source[x].id == a.get("id")), None)
        if j is None:
            j = ptr
        src = source[j] if j < len(source) else None
        ptr = j + 1
        aid = src.id if src else f"s?{k}"
        alabel = src.label if src else ""
        yield a, aid, alabel
        rows = 0
        row_paragraph = 0
        continuations = {p.id for p in src.paragraphs if re.search(r"\.r\d+\.u\d+$", p.id)} if src else set()
        unnumbered_here = 0
        last_numbered = ""
        restart = narrative.article_restart.get(aid)
        for p in a.get("paragraphs") or []:
            pnum = p.get("number") or ""
            if pnum and restart:
                ns = restart_ns(*restart)
                pid, plabel = f"{ns}.p{pnum}", f"{restart_prefix(*restart)}{scheme.noun} {pnum}"
            elif pnum:
                pid, plabel = f"p{pnum}", f"{scheme.noun} {pnum}"
                last_numbered = pnum
            elif p.get("id") in row_ids:
                rows += 1
                row_paragraph = 1
                pid, plabel = f"{aid}.r{rows}", f"{alabel}, row {rows}"
            elif p.get("id") in continuations:
                row_paragraph += 1
                pid, plabel = f"{aid}.r{rows}.u{row_paragraph}", f"{alabel}, row {rows}, paragraph {row_paragraph}"
                # deliberate mirror of narrative._disambiguate_unnumbered's suffix for these labels
                if alabel in repeated and last_numbered:
                    plabel += f" (after {scheme.noun} {last_numbered})"
            else:
                unnumbered += 1
                unnumbered_here += 1
                pid = f"{aid}.u{live_position(unnumbered, scheme.retired_unnumbered)}"
                # a `closing_blocks` document numbers them per article, so labels (and their bullets') are unique
                plabel = (f"{alabel} (unnumbered paragraph {unnumbered_here}"
                          f"{' after ' + scheme.noun + ' ' + last_numbered if alabel in repeated and last_numbered else ''})"
                          if scheme.closing_blocks else f"{alabel} (unnumbered paragraph)")
            yield p, pid, plabel
            yield from _guidance_point_positions(p.get("points") or [], pid, plabel, scheme)


def _guidance_point_positions(points, parent_id, parent_label, scheme):
    for pt in points:
        pid = f"{parent_id}.{pt.get('key')}"
        plabel = f"{parent_label}{point_label(scheme, pt.get('key'))}"
        yield pt, pid, plabel
        yield from _guidance_point_positions(pt.get("sub_points") or [], pid, plabel, scheme)


def _retired_number_problems(articles, scheme) -> list[str]:
    """A number a scheme retires (`retired_positions`, `retired_unnumbered`) is checked from the served ids and words alone,
    not with the parser's `live_position`: the number is not in use, live numbers stand on both sides of it, and the words
    the scheme says are printed there are served between those two. A wrong or stale entry moves every later id, and the
    words are then somewhere else."""
    problems = []
    heads = [(re.fullmatch(r"s-(\d+)", a.get("id") or ""), " ".join([a.get("title") or "", *(_figure_unit_text(p) for p in a.get("paragraphs") or [])]))
             for a in articles]
    units = [(re.fullmatch(r"(?!.*\.r\d+\.).*\.u(\d+)", p.get("id") or ""), _figure_unit_text(p))
             for a in articles for p in a.get("paragraphs") or []]
    for what, seq, retired in (("retired_positions", heads, scheme.retired_positions), ("retired_unnumbered", units, scheme.retired_unnumbered)):
        live = [(int(m.group(1)), i) for i, (m, _) in enumerate(seq) if m]
        for n, words in retired:
            before, after = [i for k, i in live if k < n], [i for k, i in live if k > n]
            if any(k == n for k, _ in live):
                problems.append(f"{what}: {n} is retired and still in use")
            elif not before or not after:
                problems.append(f"{what}: {n} has no live number on both sides, so it retires nothing")
            elif not _canon(words) or _canon(words) not in _canon(" ".join(t for _, t in seq[max(before):min(after)])):
                problems.append(f"{what}: {words!r} is not served between the numbers either side of {n}: a wrong or stale entry")
    return problems


def _figure_unit_text(node: dict) -> str:
    parts = [node.get("text", ""), node.get("trailing_text", "")]
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        parts.append(_figure_unit_text(child))
    return " ".join(" ".join(parts).split())


def _guidance_figure_problems(body, articles, layout) -> list[str]:
    """The diagrams a layout declares (`Figure`): their text is counted as removed, the caption is still served, the
    paragraph that holds it carries one `figures` entry that says what was left out and where to see it, and the
    description in that entry (our words, not the publisher's) is nowhere in a served text."""
    figures = tuple(getattr(layout, "figures", ()) or ())
    problems: list[str] = []
    entries: list[tuple[str, dict]] = []
    stray = []
    for a in articles:
        for entry in a.get("figures") or []:
            entries.append((a.get("id"), entry))
        for p in a.get("paragraphs") or []:
            for node in _walk_nodes(p):
                if node.get("figures") and node is not p:
                    stray.append(node.get("id"))
            for entry in p.get("figures") or []:
                entries.append((p.get("id"), entry))
    if stray:
        problems.append(f"a figures entry sits on {stray}: only a numbered paragraph, or the article whose heading is the "
                        f"caption, carries one")
    for f in figures:
        if not layout.first_page <= f.page <= layout.last_page:
            problems.append(f"figure on p{f.page} is outside the pages the layout serves ({layout.first_page}-{layout.last_page})")
    removed = sum(1 for f in figures if f.area is not None)
    declared = sum(f.lines for f in figures if f.area is not None)
    got = body.exclusions.get("figure_lines")
    if removed and got != declared:
        problems.append(f"figure_lines: removed {got}, the layout declares {declared}")
    if not removed and got:
        problems.append(f"figure_lines: removed {got} but the layout declares no figure area")
    matched: set[int] = set()
    texts = [_figure_unit_text(p) for a in articles for p in a.get("paragraphs") or []] + \
            [" ".join((a.get("title") or "").split()) for a in articles] + \
            [" ".join(t.split()) for t in body.footnotes.values()]
    for fig in figures:
        key = " ".join((getattr(fig, "anchor", None) or fig.caption).split())
        what = f"figure on p{fig.page} ({key[:50]!r})"
        holders = [p for a in articles for p in a.get("paragraphs") or [] if key in _figure_unit_text(p)] or \
                  [(a.get("paragraphs") or [a])[0] for a in articles if key in " ".join((a.get("title") or "").split())]
        if not holders:
            problems.append(f"{what}: its caption is not found in any served paragraph or heading")
        elif len(holders) > 1:
            problems.append(f"{what}: its caption is found in {len(holders)} paragraphs, so the figure cannot be placed")
        same = [(i, e) for i, (pid, e) in enumerate(entries) if e.get("description") == fig.description]
        if holders and len(holders) == 1 and len(same) != 1:
            problems.append(f"{what}: {len(same)} figures entries carry its description, expected exactly 1")
        for i, e in same:
            matched.add(i)
            if holders and entries[i][0] != holders[0].get("id"):
                problems.append(f"{what}: its entry is on {entries[i][0]}, the caption is in {holders[0].get('id')}")
            if e.get("reproduced") is not False or e.get("caption") != fig.caption or e.get("pdf_page") != fig.page \
                    or not str(e.get("note", "")).startswith("Diagram not reproduced") \
                    or not str(e.get("source_url", "")).endswith(f"#page={fig.page}"):
                problems.append(f"{what}: its entry does not carry the declared caption, page and description, the not-reproduced note and the PDF page link")
        desc = " ".join(fig.description.split())
        if any(desc in t or " ".join(desc.split()[:8]) in t for t in texts):
            problems.append(f"{what}: its description is served in a text, where it would read as the publisher's words")
    for i, (pid, e) in enumerate(entries):
        if i not in matched:
            problems.append(f"{pid}: a figures entry for p{e.get('pdf_page')} that the layout does not declare")
    return problems


def spaced_dashes(lines, scheme) -> Counter:
    """The spaced dashes the body prints ("not - to"), each counted. A dash before "and" or "or" is normally a suspended
    hyphen ("pre- or post-") and is not one of them, so it is counted only where the scheme declares it ("signed off - or")."""
    declared = scheme.keep_spaced_dashes + scheme.wrapped_compounds
    found = Counter(m.group() for ln in lines for m in SPACED_DASH.finditer(ln))
    for first, second in zip(lines, lines[1:]):  # a dash set at a line end ("do not -" / "also take")
        for m in SPACED_DASH.finditer(first + " " + second):
            if m.start() < len(first) < m.end() and m.group() in declared:
                found[m.group()] += 1  # only a declared one: an undeclared break is an ordinary wrap
    for phrase in {p for p in declared if not SPACED_DASH.fullmatch(p)}:
        if n := len(re.findall(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ".join(lines))):
            found[phrase] = n
    return found


def _guidance_typography_problems(body, narrative, scheme, layout) -> list[str]:
    """The lines the PDF sets in bold or italic against the headings the scheme found (section 2d of the gate)."""
    problems: list[str] = []
    headings = narrative.headings
    # A heading the scheme does not know is glued onto the paragraph above it
    # and every word is still present, so containment is silent. The PDF sets
    # headings apart in a bold or italic face; the lines printed entirely in
    # one must be exactly the headings the splitter found, in order.
    if layout is not None and getattr(layout, "positional_footnotes", False):
        prose = set(scheme.emphasised_prose)
        declared_prose, found_prose = Counter(scheme.emphasised_prose), Counter(x for x in body.emphasis_lines if x in prose)
        if found_prose != declared_prose:
            problems.append(
                f"emphasised prose lines differ from the scheme's declaration: declared but not found "
                f"{dict(declared_prose - found_prose)}, found more often than declared {dict(found_prose - declared_prose)}"
            )
        # A heading wraps onto a second line ("IV. Guidelines on ... the MiFID II compliance" / "function requirements"): that
        # line is the rest of its title, so declaring it prose cuts the title short and leaves the words in a stray unit.
        # A declared prose line that opens with a lower-case letter right under a heading line is read that way.
        heading_lines = {k for first, last in narrative.heading_spans for k in range(first, last + 1)}
        for k in range(1, len(body.lines)):
            line = body.lines[k]
            if line in prose and k - 1 in heading_lines and k not in heading_lines and line[:1].islower():
                problems.append(
                    f"emphasised prose line {line[:50]!r} sits right under a heading and opens in lower case: "
                    f"is it the wrapped second line of that heading's title? (a heading's own line is not declared prose)"
                )
        seen = _canon("".join(x for x in body.emphasis_lines if x not in prose))
        want = _canon("".join(narrative.title_lines + headings))
        if seen != want:
            at = next((i for i, (x, y) in enumerate(zip(seen, want)) if x != y), min(len(seen), len(want)))
            problems.append(
                f"the PDF's bold/italic lines are not the headings the scheme recognises "
                f"(first difference near {seen[at:at + 50]!r} vs {want[at:at + 50]!r})"
            )
    return problems


def _guidance_dash_problems(body, scheme) -> list[str]:
    """The spaced dashes the body prints against the scheme's declared list."""
    problems: list[str] = []
    # The author's spaced dashes ("not - to") the scheme keeps are declared; the body must hold
    # exactly those, so a new one cannot slip through as a wrap artefact or the reverse.
    found_dashes = spaced_dashes(body.lines, scheme)
    if scheme.keep_spaced_dashes or scheme.wrapped_compounds or found_dashes:
        declared = Counter(scheme.keep_spaced_dashes + scheme.wrapped_compounds)
        if (scheme.keep_spaced_dashes or scheme.wrapped_compounds) and found_dashes != declared:
            problems.append(
                f"spaced dashes in the body differ from the scheme's declared list: "
                f"undeclared {dict(found_dashes - declared)}, declared but absent {dict(declared - found_dashes)}"
            )
    return problems


def _guidance_table_problems(articles, data, narrative, scheme) -> list[str]:
    """Served table rows, recorded tables and definitions against the rows the body yields (section 2c of the gate)."""
    problems: list[str] = []
    extraction = data.get("extraction") or {}
    # Containment cannot see a row merged with its neighbour or split in two
    # (every word is still there, in order), so rows are checked directly:
    # the rows the BODY yields are in `narrative.rows`, re-derived from it, and what
    # is served must be exactly those, one paragraph per row, text equal to
    # the cells joined by " | ".
    served_paras = {p.get("id"): p for a in articles for p in a.get("paragraphs") or []}
    derived_ids = {r.paragraph_id for r in narrative.rows}
    for r in narrative.rows:
        served = served_paras.get(r.paragraph_id)
        if served is None:
            problems.append(f"table row {r.paragraph_id} is in the body but not served (merged into another unit?)")
        elif (served.get("text") or "") != " | ".join(r.cells) or served.get("points"):
            problems.append(f"table row {r.paragraph_id}: served text is not its cells joined by ' | ' ({(served.get('text') or '')[:60]!r})")
    for a in articles:
        for p in a.get("paragraphs") or []:
            if re.fullmatch(r"s.*\.r\d+", p.get("id") or "") and p.get("id") not in derived_ids:
                problems.append(f"paragraph {p.get('id')} is shaped like a table row but the body has no such row")
    kinds = scheme.tables
    row_articles = {r.article_id: r for r in narrative.rows}
    for a in articles:
        kind = kinds.get(a.get("number") or a.get("title") or "")
        if kind is None:
            if a.get("id") in row_articles and kinds:
                problems.append(f"article {a.get('id')} holds table rows but the scheme does not declare its table kind")
            continue
        for r in (r for r in narrative.rows if r.article_id == a.get("id")):
            if len(r.cells) != 2 or not all(c.strip() for c in r.cells):
                problems.append(
                    f"table row {r.paragraph_id} has cells {r.cells!r}: a {kind} table is term | text, anything "
                    f"else is a matrix and needs a design decision"
                )
    derived_tables = {}
    for r in narrative.rows:
        derived_tables.setdefault((r.article_id, r.table), []).append(r.paragraph_id)
    recorded_tables = [(t.get("article"), t.get("table"), t.get("rows")) for t in extraction.get("tables") or []]
    if recorded_tables != [(a, t, ids) for (a, t), ids in derived_tables.items()]:
        problems.append("recorded tables differ from the rows the body yields")
    glossary = [
        {"term": r.cells[0], "text": r.cells[1], "citation_id": r.paragraph_id}
        for r in narrative.rows
        if len(r.cells) == 2 and kinds.get(next((x.get("number") or x.get("title") for x in articles if x.get("id") == r.article_id), "")) == "definition"
    ]
    if (data.get("definitions") or []) != glossary:
        problems.append("served definitions differ from the definition-table rows in the body")
    return problems


def _guidance_amendment_problems(body, articles, narrative, layout) -> list[str]:
    """The consolidation's amendment spans, and the records served for them."""
    problems: list[str] = []
    # The consolidation's marks: an end needs a start, and a start left open at the end of the region is
    # allowed only if the layout says the last span runs to the end. Then every served node's
    # Amendment records must be exactly those of the span it sits in, re-derived from the body.
    active = False
    orphans = 0
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            orphans += 1
        else:
            active = False
    if orphans != getattr(layout, "amendment_orphan_ends", 0):
        problems.append(f"{orphans} amendment marks end a span that was never started; the layout declares "
                        f"{getattr(layout, 'amendment_orphan_ends', 0)}")
    active = False
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            pass
        else:
            active = False
    if active and not (layout is not None and getattr(layout, "amendment_open_at_end", False)):
        problems.append("an amendment span is never closed (A1 without a following O) and the layout does not "
                        "declare amendment_open_at_end")
    for a in articles:
        for p in a.get("paragraphs") or []:
            for node in _walk_nodes(p):
                got = [x.get("ref") for x in node.get("amendments") or []]
                want = [narrative.amended_ids[node.get("id")]] if node.get("id") in narrative.amended_ids else []
                if got != want:
                    problems.append(f"{node.get('id')}: amendment records {got} do not match its marked span {want}")
    return problems


def _guidance_repair_problems(body, data, layout) -> list[str]:
    """Word repairs nobody reviewed, and declared ones that never applied."""
    problems: list[str] = []
    if body.unreviewed_repairs:
        problems.append(
            f"split-word candidates not reviewed (add to layout.word_repairs or layout.not_splits): "
            f"{body.unreviewed_repairs}"
        )
    # Known limit: repairs applied only to the emphasis lines (narrative_pdf.py, the table path) are not recorded in
    # body.word_repairs, so an entry that matches only there would be reported unused.
    declared = getattr(layout, "word_repairs", None) or ()
    applied = {a for a, _ in body.word_repairs}
    unused = sorted(e for e in declared if re.sub(r"~|\+(?!$)", " ", e) not in applied)
    if unused:
        problems.append(f"{data.get('id', '')}: declared word_repairs never applied (stale or mistyped): {unused}")
    return problems


def _guidance_title_unit_problems(narrative, scheme) -> list[str]:
    """Headings that must be served as a title unit and opened no article (section 2e of the gate)."""
    problems: list[str] = []
    headings = narrative.headings
    # A scheme may declare heading levels whose headings are always served as a title unit. A heading of
    # such a level that opened no article would be in the headings list and nowhere else: its words
    # served by nothing, with every other check clean.
    served_headings = set(narrative.article_heading.values())
    for i, level in enumerate(getattr(narrative, "heading_levels", [])):
        if level in getattr(scheme, "title_unit_levels", ()) and i not in served_headings:
            problems.append(f"heading {headings[i][:60]!r} (level {level}) is declared to be served as a title unit "
                            f"but opened no article, so its words are served nowhere")
    return problems


def _guidance_recorded_problems(body, extraction, layout, ids) -> list[str]:
    """What the output records about the extraction against what the extractor counted. `ids`: every served id."""
    problems: list[str] = []
    recorded = extraction.get("excluded") or {}
    if dict(recorded) != dict(body.exclusions):
        problems.append(f"recorded exclusions {dict(recorded)} differ from what extraction counted {dict(body.exclusions)}")
    for kind in body.exclusions:
        if kind not in GUIDANCE_EXCLUSION_KINDS:
            problems.append(f"exclusion kind {kind!r} is not a declared kind")
    if [list(r) for r in body.word_repairs] != [list(r) for r in extraction.get("word_repairs") or []]:
        problems.append("recorded word repairs differ from the extractor's")
    if layout is not None and (getattr(layout, "drawn_marker_lines", None) is not None or getattr(layout, "drawn_lists", ())):
        want = {"lines": layout.drawn_marker_lines, "lists": [list(x) for x in layout.drawn_lists]}
        if layout.drawn_paths:
            want["paths"] = {a: list(paths) for a, paths in layout.drawn_paths.items()}
            for anchor, paths in layout.drawn_paths.items():
                for path in paths:
                    if f"p{anchor}{path}" not in ids:
                        problems.append(f"declared drawn marker p{anchor}{path} not served")
        got = getattr(body, "drawn", None) or {}
        if layout.drawn_marker_lines is None:
            want["lines"] = got.get("lines")
        if got != want:
            problems.append(f"glyph-less marker lines/lists found {got}, the layout declares {want}")
        if (extraction.get("drawn_markers") or {}) != got:
            problems.append("recorded drawn markers differ from the extractor's")
    if body.wrapped_hyphens is not None and body.wrapped_hyphens != (extraction.get("wrapped_hyphens") or []):
        problems.append("recorded wrapped-hyphen joins differ from the extractor's")
    return problems


def _guidance_furniture_problems(body, layout) -> list[str]:
    """Running heads and page numbers removed, against one per page or the layout's declared count."""
    problems: list[str] = []
    pages = layout.last_page - layout.first_page + 1
    for kind in ("header_lines", "page_number_lines"):
        if kind == "header_lines" and not getattr(layout, "has_running_head", True):
            if body.exclusions.get(kind):
                problems.append(f"header_lines: removed {body.exclusions.get(kind)}, the layout declares no running head")
            # and what was removed as furniture on each page must be nothing but its page number: a
            # head-like line recorded as furniture is a head the declaration says does not exist
            for page, lines in sorted((getattr(body, "furniture", None) or {}).items()):
                # a page number, or a line the layout declares: a footer pattern (every page), or a
                # decoration pattern on a declared decoration page (a cover sharing the page with the body)
                declared = [re.compile(f) for f in getattr(layout, "footer_patterns", ())]
                if page in getattr(layout, "decoration_pages", ()):
                    declared += [re.compile(d) for d in getattr(layout, "decoration_patterns", ())]
                # or the text of a declared figure, which is counted (figure_lines) and checked on its own
                figure_words = (getattr(body, "figure_text", None) or {}).get(page, [])
                odd = [t for t in lines if not t.strip().isdigit() and not any(d.fullmatch(t) for d in declared)
                       and t not in figure_words]
                if odd:
                    problems.append(f"page {page}: furniture {odd[:3]} is not a page number, but the layout declares no running head")
            continue
        if kind == "header_lines" and getattr(layout, "positional_footnotes", False):
            # furniture is tagged, not matched by pattern: the region's count of furniture
            # lines other than the page number is declared in the layout, read off the PDF
            if body.exclusions.get(kind) != layout.furniture_lines:
                problems.append(
                    f"header_lines: removed {body.exclusions.get(kind)} lines of tagged furniture, "
                    f"the layout declares {layout.furniture_lines}"
                )
            continue
        expected = pages * (getattr(layout, "header_lines_per_page", 1) if kind == "header_lines" else 1)
        if kind == "header_lines" and not getattr(layout, "header_every_page", True):
            if getattr(layout, "header_lines", None) is None:
                problems.append("the layout has no header on every page but does not declare header_lines")
                continue
            expected = getattr(layout, "header_lines", None)
        if body.exclusions.get(kind) != expected:
            problems.append(
                f"{kind}: removed {body.exclusions.get(kind)}, expected one per page ({pages})"
                if expected == pages else
                f"{kind}: removed {body.exclusions.get(kind)}, expected {expected} (declared in the layout)")
    return problems


def _guidance_declared_count_problems(body, layout) -> list[str]:
    """Amendment markers, repeated box headers and decoration lines removed, against the layout's counts."""
    problems: list[str] = []
    if getattr(layout, "amendment_regions", ()):
        if getattr(layout, "amendment_marker_count", None) is None:
            problems.append("the layout has amendment regions but does not declare amendment_marker_count")
        elif body.exclusions.get("amendment_markers") != getattr(layout, "amendment_marker_count", None):
            problems.append(f"amendment_markers: removed {body.exclusions.get('amendment_markers')}, "
                            f"the layout declares {getattr(layout, "amendment_marker_count", None)}")
    declared = getattr(layout, "decoration_count", None)
    if getattr(layout, "repeated_box_headers", None) is not None and body.exclusions.get("repeated_box_headers") != layout.repeated_box_headers:
        problems.append(f"repeated_box_headers: removed {body.exclusions.get('repeated_box_headers')}, "
                        f"the layout declares {layout.repeated_box_headers}")
    if declared is not None and body.exclusions.get("decoration_lines") != declared:
        problems.append(
            f"decoration_lines: removed {body.exclusions.get('decoration_lines')}, the layout declares {declared}"
        )
    return problems


def _guidance_footnote_problems(body, layout) -> list[str]:
    """Footnote markers removed against footnotes found."""
    problems: list[str] = []
    if getattr(layout, "footnote_count", None) == 0 and (body.footnotes or body.exclusions.get("footnote_markers")):
        problems.append("the layout declares no footnotes but the extraction found some")
    cited_twice = 0  # a footnote the layout declares as cited more than once: each extra marker is one more removed
    for n in getattr(layout, "repeated_footnote_markers", ()):
        cited_twice += max(0, sum(1 for m, _pg, _sz in body.positional_markers if m == n) - 1)
    if layout.footnote_first is not None and body.exclusions.get("footnote_markers") - cited_twice != len(body.footnotes):
        problems.append("footnote markers removed do not equal footnotes found")
    return problems


def check_guidance_document(body, data, scheme, layout=None, expected_paragraphs=None) -> list[str]:
    """Fidelity check for a narrative-PDF guidance document.

    `body` is the `common.narrative_pdf.NarrativeBody` the parse was made
    from, `data` the dict that will be written (`{"articles": [...],
    "extraction": {...}}`), `scheme` the NumberingScheme, and `layout` the
    PdfLayout (optional; enables the furniture-count check). With
    `expected_paragraphs` (the registry's pinned count of numbered paragraphs)
    a different count fails here, not only in ingest. Empty list == clean,
    within what this looks for.

    WHAT IT CHECKS
      1. Numbering continuity: paragraph numbers run on from the first
         number within each scope with no gap, repeat or reordering; every
         point list is a prefix of a declared sequence (a, b, c ... / i, ii,
         iii ...), so a dropped or duplicated marker breaks it.
      2. Two-way containment against the extracted body. The served units
         are laid against the body text in reading order. (a) Each unit must
         be found in the body at or after the end of the previous one: an
         invented, altered or mis-ordered word, or a duplicated unit, is not
         found. (b) What lies BETWEEN consecutive units in the body must be
         fully explained: nothing but one paragraph/point marker and the
         document's headings. Anything else is text the parse dropped.
      2b. Boundaries and completeness: no served text contains the marker
         the splitter would have accepted NEXT at that point (the following
         paragraph number, a point's next sibling, the first item of a
         list), and the sequence of article/paragraph/point
         ids equals the one the source's markers produce (same ids, same
         order, same parents). The served ids are derived from each node's
         position in the tree, and every node's own id and label must equal
         what that position implies.
      3. Named, counted exclusions: what extraction removed (running
         headers, page numbers, footnote text and markers) and every word
         repair is recorded in `data["extraction"]` and must equal what the
         extractor counted; with `layout`, one header and one page number per
         page.

    WHAT A CLEAN RUN DOES NOT PROVE — read this before trusting it.
      - Both sides come from the same pypdf extraction. If pypdf drops or
        scrambles text from the PDF, body and units agree on the error. An
        independent count (PDF tag tree, translation) is the cure; see the
        PR notes for the spike.
      - Whitespace is ignored on both sides: a lost or added space, or two
        words wrongly glued, is invisible. Word repairs (rejoining "a r
        emote") are trusted transformations: they are listed in
        `extraction.word_repairs` and pinned by the tests, not re-derived.
      - A dropped run that is exactly one marker-shaped token ("a)", "14.")
        sitting between two units passes the gap check; the marker trace (2b)
        and continuity (1) are what catch it.
      - The marker trace re-runs the SPLITTER's rules over the body, so if a
        rule is wrong the same way on both sides (a marker the splitter
        never recognises, a paragraph it wrongly accepts) the two agree. The
        boundary scan (2b-i) is the independent half: it catches an
        unrecognised marker only when the token is still visible, in marker
        form, in a unit's text.
      - A line that OPENS like a marker and was not accepted as one (a
        numbering jump, a misread "54." printed as "55.") fails the gate
        unless the scheme declares it prose (`prose_line_starts`); this is the
        check that catches a final paragraph folded into the one before, which
        the id trace, built by the same splitter, repeats. The registry's
        pinned paragraph count is checked here too. Neither real guideline has
        such a line.
      - The in-text boundary scan flags only the marker that WOULD be next, so
        sentence-final cross-references ("... in paragraph 54.", "30 September
        2019.") are prose, not boundaries. The price: a merge that swallows a
        marker which is not next ("5" absorbing "7." with 6 served) is caught
        by the id trace and continuity, not by the scan. This replaced a scan
        that flagged every marker-shaped token, which EBA/GL/2019/02's
        cross-references and dates made unusable.
      - A node that carries a QUOTATION (an amending guideline quotes the text it
        inserts, with its own lists and numbering) is not scanned for marker-shaped
        tokens: they belong to the quoted document. The quote's extent is declared by
        the scheme, and an unclosed one raises in the splitter.
      - Hyphens and the spacing of a word cannot be read off this gate (both
        sides share pypdf's spacing, and whitespace is ignored). EBA/GL/2019/02's
        "sub - contractors", "up - to-date" (EBA/GL/2022/15) and a kerning
        split no heuristic proposed were found only by the poppler comparison,
        scripts/diff_guidance_vs_poppler.py: run it for every new guideline.
      - Each article's heading is matched to the printed heading the splitter
        derived it from (by body line, `Narrative.article_heading` and
        `heading_spans`), not searched for by text, which finds
        "Subject matter" inside "2. Subject matter, scope and definitions".
      - A merge that strips the marker token as well as joining the texts
        (so the unit reads as one sentence) still changes the id trace, so
        it is caught there; what is not caught is two units that are
        genuinely one in the source but were split by the printed layout.
      - Ancestor headings (chapter and section titles above the lowest
        heading) are not served as nodes. The list is re-derived from the
        body and must equal the output's copy, but their text is not served
        and their loss from the output would not be seen.
      - EBA tables are flattened to running text by the extractor (the para 8
        glossary entry is "Biometric data Personal data relating to ...");
        no row/column structure exists to check. A layout that declares
        `tables="tagged"` (ESMA) gets one served unit per row of the PDF's own
        structure tree, cells joined by " | ": the gate checks the units are
        exactly the rows the body yields (a merged or split row fails), that the
        tree's rows agree with rows re-derived from text positions alone, and that
        each declared table is term | text. Cell order and row order are
        read from the tree and then checked against the page (cells left to
        right, rows top to bottom); a tree wrong in a way the page does not show
        (two cells swapped in a row whose text cannot be told apart by position,
        which no real table has) passes. A layout that declares its tables
        gapless (`table_rows_gapless`: rows set line after line, no extra space) gives
        up the row COUNT check by position: each row must start level and the order is
        checked, and the layout's `table_row_counts`, read off the PDF by eye, is what
        notices a row merged or split in the tree. A PDF with no structure
        tree has no tables at all (the layout fails loudly).
      - Headings of a positional layout are cross-checked against the PDF's
        typography: the lines printed entirely in a bold or italic face must be
        exactly the headings the scheme found. An emphasised line that is not a
        heading (a bold run-in alone on a line) fails until the scheme says so.
      - Text moved across the point / trailing_text boundary is invisible:
        units are compared as one reading-order sequence, so a sentence
        shifted from the end of a point into the paragraph's or point's
        `trailing_text` (or back) still sits in the right place. The
        splitter never sets `trailing_text` (text after a list is appended
        to the last point), so this cannot arise from the parse today.
        MUST FIX before any consultation-paper adapter, whose text does
        close after lists: the splitter must emit trailing_text and the
        gate must check which field text lives in.
      - Text in the PDF outside the declared body region is out of scope by
        declaration, not proved absent.
    """
    problems: list[str] = []
    articles = data.get("articles") or []
    extraction = data.get("extraction") or {}
    # re-derived from the body, never from the output
    narrative = split(body, scheme)

    # --- 1. continuity and ids -------------------------------------------
    para_rx = re.compile(scheme.paragraph)
    last: dict[str, int] = {}
    last_sfx: dict[str, str] = {}
    ids: dict[str, int] = {}
    unnumbered = 0

    def note_id(node_id, where):
        if not node_id:
            problems.append(f"{where}: empty id")
        ids[node_id] = ids.get(node_id, 0) + 1

    def check_points(points, owner):
        keys = [p.get("key") for p in points]
        if keys and not any(keys == sequence(r.sequence, len(keys)) for r in scheme.points):
            problems.append(f"{owner}: point keys {keys} are not an unbroken run of any declared sequence")
        for pt in points:
            note_id(pt.get("id"), f"point under {owner}")
            if not (pt.get("text") or "").strip():
                problems.append(f"point {pt.get('id')}: empty text")
            if not pt.get("label"):
                problems.append(f"point {pt.get('id')}: empty label")
            check_points(pt.get("sub_points") or [], f"point {pt.get('id')}")

    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) + "|" if info else "|"
        note_id(a.get("id"), "article")
        if not a.get("label"):
            problems.append(f"article {a.get('id')}: empty label")
        for p in a.get("paragraphs") or []:
            note_id(p.get("id"), f"paragraph in {a.get('id')}")
            if not (p.get("text") or "").strip():
                problems.append(f"paragraph {p.get('id')}: empty text")
            if not p.get("label"):
                problems.append(f"paragraph {p.get('id')}: empty label")
            number = p.get("number") or ""
            if number:
                # the marker may or may not carry trailing punctuation ("14." vs "3.10")
                m = next(
                    (mm for cand in (number, number + ".")
                     if (mm := para_rx.fullmatch(cand)) and mm.group("number") == number),
                    None,
                )
                if not m:
                    problems.append(f"paragraph {p.get('id')}: number {number!r} does not fit the scheme")
                else:
                    scope = ns + (m.groupdict().get("scope") or "")
                    n = int(m.group("n"))
                    leading = number in getattr(scheme, "leading_numbers", ()) and scope not in last
                    sfx = m.groupdict().get("sfx") or ""
                    want = last.get(scope, scheme.first_number - 1) + 1  # (a declared leading number is outside the count)
                    prefix = number[: m.start("n") - m.start("number")]
                    while f"{prefix}{want}" in getattr(scheme, "skipped_numbers", ()):
                        want += 1
                    if leading:
                        pass  # declared: printed before the scope's first number, outside the count
                    elif sfx:
                        if n != last.get(scope) or sfx != next_suffix(last_sfx.get(scope, "")):
                            problems.append(
                                f"paragraph numbering: {number} is not the next insertion after "
                                f"{last.get(scope)}{last_sfx.get(scope, '')} at {p.get('id')}"
                                + (f" (scope {scope!r})" if scope else "")
                            )
                    elif n != want and (last.get(scope, scheme.first_number - 1), n) not in scheme.jumps:
                        problems.append(
                            f"paragraph numbering: expected {want}, got {n} at {p.get('id')}"
                            + (f" (scope {scope!r})" if scope else "")
                        )
                    if not leading:
                        last[scope] = n
                        last_sfx[scope] = sfx
            else:
                unnumbered += 1
            check_points(p.get("points") or [], f"paragraph {p.get('id')}")
    for node_id, count in ids.items():
        if count > 1:
            problems.append(f"id {node_id!r} appears {count} times")

    # --- 2. two-way containment ------------------------------------------
    # The heading list explains away body text in the gap check, so it must
    # not be taken from the output: a forged entry equal to a dropped sentence
    # would hide the loss. It is re-derived from the body and the output's
    # copy must equal it.
    headings = narrative.headings
    for (first, last), printed in zip(narrative.heading_spans, narrative.headings):
        if scheme.max_heading_lines is not None and last - first + 1 > scheme.max_heading_lines:
            problems.append(f"heading {printed[:60]!r} runs over {last - first + 1} lines (more than "
                            f"{scheme.max_heading_lines}): text glued onto a heading?")
    if (extraction.get("headings") or []) != headings:
        problems.append("extraction.headings differ from the headings the body yields")
    # headings a rule declares a count for: the count read must equal the declaration, and the output must say so
    declared = [(r, n) for r, n in zip(scheme.headings, getattr(narrative, "rule_hits", [])) if r.expected is not None]
    for rule, read in declared:
        if read != rule.expected:
            problems.append(f"heading rule {rule.noun or rule.pattern!r} declares {rule.expected} headings but read {read}")
    recorded_decl = extraction.get("declared_headings")
    want_decl = [{"rule": r.noun or r.pattern, "expected": r.expected, "read": n} for r, n in declared]
    if (recorded_decl or []) != want_decl:
        problems.append(f"extraction.declared_headings {recorded_decl} differ from the declared headings {want_decl}")
    body_canon = _canon(body.text)
    heading_canons = [_canon(h) for h in headings]
    title_canons = [_canon(t) for t in narrative.title_lines]
    # Longest first: a short heading ("Subject matter") is a substring of a
    # longer one ("2. Subject matter, scope and definitions"), and removing the
    # short one first would eat the middle of the long one.
    heading_by_length = sorted({hc for hc in heading_canons if hc}, key=len, reverse=True)
    marker_rxs = [re.compile(scheme.paragraph)] + [re.compile(r.pattern) for r in scheme.points]

    def explained(gap: str, start: bool = False) -> bool:
        if start:  # the document's title lines, at the very start only
            for tc in title_canons:
                if gap.startswith(tc):
                    gap = gap[len(tc):]
        for hc in heading_by_length:
            if hc in gap:
                gap = gap.replace(hc, "", 1)
        return gap == "" or any(rx.fullmatch(gap) for rx in marker_rxs)

    line_offsets = [0]
    for body_line in body.lines:
        line_offsets.append(line_offsets[-1] + len(_canon(body_line)))
    cursor = 0
    line_start_rules = [re.compile(r.pattern) for r in scheme.points if r.line_start_only]
    block_start_lines = set(getattr(body, "block_starts", ()))
    for where, text in _guidance_units(articles):
        c = _canon(text)
        if not c:
            continue
        if where.endswith("heading"):
            # A served heading is "number title"; the source prints it with
            # more ("Title V – Guidelines ...", "Chapter 1 First"). The
            # splitter knows which printed heading each article is the lowest
            # of, and on which body lines it sits (derived above from the body
            # itself, not read from the output), so it is looked up, not
            # searched for. The served words must be the tail of the printed
            # heading once punctuation is ignored.
            aid = where[len("article "):-len(" heading")]
            hidx = narrative.article_heading.get(aid)
            if hidx is None or hidx >= len(heading_canons):
                problems.append(f"{where}: no printed heading in the body corresponds to this article")
                continue
            # exact, punctuation included (whitespace was normalised by the
            # splitter): "third-party" must not pass as "thirdparty"
            art = next((x for x in articles if f"article {x.get('id')} heading" == where), {})
            if (art.get("number") or "", art.get("title") or "") != tuple(narrative.heading_parts[hidx]):
                problems.append(
                    f"{where}: served heading {text[:70]!r} is not the printed heading {headings[hidx][:70]!r}"
                )
                continue
            start_line, end_line = narrative.heading_spans[hidx]
            pos = line_offsets[start_line]
            c = body_canon[pos:line_offsets[end_line + 1]]
        else:
            pos = body_canon.find(c, cursor)
        if pos < cursor or pos < 0:
            problems.append(
                f"{where}: text not found in the body at or after the previous unit "
                f"(invented, altered, duplicated or out of order): {text[:70]!r}"
            )
            continue
        if not where.endswith("heading"):
            # Spacing. Everything above compares with whitespace removed, so a
            # word cut in two ("account able") or two glued ("ofthe") by anything
            # after extraction passes. The unit's text must be, character for
            # character, a stretch of the body lines it came from, joined and
            # tidied the way the splitter joins them.
            first_line = min(bisect_right(line_offsets, pos) - 1, len(body.lines) - 1)
            last_line = min(bisect_right(line_offsets, pos + len(c) - 1) - 1, len(body.lines) - 1)
            # A marker printed only at a line start also runs inline in text, so the scan for
            # marker-shaped tokens skips such a rule; its position is judged here instead: a line
            # of this unit's own stretch of the body, after its first, that opens with the marker
            # is another unit's start that was merged in.
            for k in range(first_line + 1, last_line + 1):
                head = body.lines[k].split()[:1]
                if (head and any(rx_.fullmatch(head[0]) for rx_ in line_start_rules)
                        and not any(body.lines[k].startswith(pr) for pr in scheme.prose_line_starts)):
                    problems.append(
                        f"{where}: body line {k} starts with the marker {head[0]!r} inside this unit's text "
                        f"(a point merged into it?)"
                    )
                    break
            # One unit, one source block: a unit must not run across the start of a block that begins back
            # at the paragraph indent after a list: that text is a closing paragraph, not part of this unit.
            crossed = [k for k in range(first_line + 1, last_line + 1) if k in block_start_lines]
            if crossed:
                problems.append(
                    f"{where}: runs across the start of a closing block at body line {crossed[0]} "
                    f"({body.lines[crossed[0]][:40]!r}): two source blocks in one unit"
                )
            window = join_pieces(scheme, body.lines[first_line:last_line + 1])
            if " ".join(text.split()) not in window:
                problems.append(
                    f"{where}: the spacing of the served text is not the body's "
                    f"(a word split or glued after extraction?): {text[:70]!r}"
                )
        gap = body_canon[cursor:pos]
        if not explained(gap, start=cursor == 0):
            problems.append(f"body text not served before {where}: {gap[:90]!r}")
        cursor = pos + len(c)
    if not explained(body_canon[cursor:]):
        problems.append(f"body text not served after the last unit: {body_canon[cursor:][:90]!r}")

    # --- 2b. boundaries and completeness ---------------------------------
    # Containment cannot see where one unit ends and the next begins: fold
    # point (e) into (d) with " e) " left in the text and every word is still
    # present, in order. Two checks close that, both built from the marker
    # rules the splitter itself uses.
    #  (i) No served text may contain a marker-shaped token. The splitter
    #      splits at line starts; a unit's text is its lines joined, so a
    #      token that matches a marker rule anywhere inside it is a split the
    #      parse missed (or a unit merged afterwards).
    #  (ii) The markers the source prints, in order, are re-derived from the
    #      body (same scheme, same continuity and sequence rules) and must
    #      equal, id for id and in order, what is served: a missing final
    #      paragraph, a point under the wrong parent, a lost heading.
    para_cmp = re.compile(scheme.paragraph)
    point_cmp = [(r, re.compile(r.pattern)) for r in scheme.points]

    def scan(where, text, next_para, own_key, node_id=None):
        """Flag a token that is the marker the splitter would have accepted
        NEXT here: the following paragraph number, a point's next sibling, or
        the first item of a list. A token that merely LOOKS like a marker is
        prose and is let through: "... in paragraph 54.", "30 September
        2019.", "Section 8." end sentences and are not boundaries.

        `scheme.scan_ignore` (regex, reason) pairs blank declared contexts first."""
        for rx, _reason in getattr(scheme, "scan_ignore", ()):
            text = re.sub(rx, lambda mm: " " * len(mm.group(0)), text)
        tokens = text.split()
        quoted = narrative.quoted.get(node_id)
        if quoted:
            # a quotation carries another document's markers: take exactly its tokens out and still
            # scan the rest (the lead-in), where a real marker glued in must be found
            q = quoted.split()
            at = next((i for i in range(len(tokens) - len(q) + 1) if tokens[i:i + len(q)] == q), -1)
            if at < 0:
                problems.append(f"{where}: its quoted text is not in the text served (altered?)")
                return
            tokens = tokens[:at] + tokens[at + len(q):]
        # the lead-in of a quotation says "point a) is replaced": point keys are references there,
        # so only a PARAGRAPH marker (the next number) is judged in it
        point_rules_here = [] if quoted else point_cmp
        for tok in tokens:
            m = para_cmp.fullmatch(tok)
            if (m and next_para is not None and int(m.group("n")) == next_para
                    and (m.groupdict().get("scope") or "") == cur_scope[0]):
                problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                continue
            for rule, rx in point_rules_here:
                m = rx.fullmatch(tok)
                if not m:
                    continue
                if rule.line_start_only:
                    continue  # judged by position, against the body's lines, where the unit is located
                if rule.sequence == "bullet":
                    problems.append(f"{where}: contains the bullet {tok!r} inside its text (units merged?)")
                    break
                key = m.group("key")
                allowed = {sequence(rule.sequence)[0]}
                if own_key is not None and own_key in sequence(rule.sequence, 99):
                    nxt = successor(rule.sequence, own_key)
                    if nxt:
                        allowed.add(nxt)
                if key in allowed:
                    problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                    break

    def scan_points(points, next_para):
        for pt in points:
            scan(f"point {pt.get('id')}", pt.get("text") or "", next_para, pt.get("key"), pt.get("id"))
            scan(f"point {pt.get('id')} trailing_text", pt.get("trailing_text") or "", next_para, pt.get("key"))
            scan_points(pt.get("sub_points") or [], next_para)

    # one running count per numbering namespace: the guidelines' own, and one per
    # restart heading (an Annex); a section after an Annex goes on from the main count
    running: dict[str, int] = {}
    cur_scope = [""]  # the numbering scope ("3" for 3.10) of the paragraph being scanned
    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) if info else ""
        for p in a.get("paragraphs") or []:
            number = p.get("number") or ""
            m = next((mm for cand in (number, number + ".") if number
                      and (mm := para_cmp.fullmatch(cand)) and mm.group("number") == number), None)
            if m:
                running[ns] = int(m.group("n"))
                cur_scope[0] = m.groupdict().get("scope") or ""
            nxt = running.get(ns, scheme.first_number - 1) + 1
            scan(f"paragraph {p.get('id')}", p.get("text") or "", nxt, None, p.get("id"))
            scan(f"paragraph {p.get('id')} trailing_text", p.get("trailing_text") or "", nxt, None)
            scan_points(p.get("points") or [], nxt)
    source_ids = narrative.trace
    served_ids = []
    for node, want_id, want_label in _guidance_positions(articles, scheme, narrative, {r.paragraph_id for r in narrative.rows}):
        served_ids.append(want_id)
        if node.get("id") != want_id:
            problems.append(f"node id {node.get('id')!r} does not match its position, which implies {want_id!r}")
        if node.get("label") != want_label:
            problems.append(f"node {want_id}: label {node.get('label')!r} does not match its position, which implies {want_label!r}")
    if source_ids != served_ids:
        missing = [i for i in source_ids if i not in set(served_ids)]
        extra = [i for i in served_ids if i not in set(source_ids)]
        first = next((n for n, (a, b) in enumerate(zip(source_ids, served_ids)) if a != b), min(len(source_ids), len(served_ids)))
        problems.append(
            f"served markers differ from the source's: {len(source_ids)} in source, {len(served_ids)} served; "
            f"missing {missing[:6]}, extra {extra[:6]}, first difference at position {first} "
            f"(source {source_ids[first:first + 1]}, served {served_ids[first:first + 1]})"
        )

    for line_no, text in narrative.heading_like_in_list:
        problems.append(f"body line {line_no} reads like a heading printed inside a list ({text[:70]!r}): declare it in "
                        f"inline_headings, or it is glued onto the end of the item before it")
    # A line that opens like a marker and was not accepted as one. Either the
    # source numbers differently from what the scheme says (a jump, a misread
    # marker: the splitter then folds the whole paragraph into the one before
    # and the id trace, derived the same way, agrees), or it is prose wrapped
    # to a line start, which the scheme must declare in `prose_line_starts`.
    for line_no, text in narrative.unaccepted_markers:
        if not any(text.startswith(p) for p in scheme.prose_line_starts):
            problems.append(
                f"body line {line_no} opens like a marker but was not accepted as one "
                f"(numbering jump or misread marker? declare it in prose_line_starts only if it is prose): {text[:70]!r}"
            )
    if narrative.unclosed_quote and expected_paragraphs is None:
        problems.append("the source's last quotation is unclosed: that is allowed only with a pinned paragraph "
                        "count (expected_paragraphs), which fixes where the document ends")
    for line_no, text in getattr(narrative, "inert_markers", []):
        if any(text.startswith(prefix) for prefix, _reason in getattr(scheme, "inert_marker_ok", ())):
            continue
        problems.append(
            f"body line {line_no} was declared inert (table cell or figure label) but is exactly the next "
            f"paragraph or point marker, so it would have been served as one: {text[:70]!r}"
        )
    if expected_paragraphs is not None:
        numbered = sum(1 for a in articles for p in a.get("paragraphs") or [] if p.get("number"))
        if numbered != expected_paragraphs:
            problems.append(f"{numbered} numbered paragraphs parsed, the registry pins {expected_paragraphs} (wrong page range or a changed PDF?)")

    # --- 2d. headings against the PDF's own typography ----------------------
    problems += _retired_number_problems(articles, scheme)
    problems += _guidance_typography_problems(body, narrative, scheme, layout)

    # --- 2c. tables --------------------------------------------------------
    problems += [f"table: {p}" for p in body.table_problems]
    if layout is not None:
        for n in getattr(layout, "heading_footnote_markers", ()):
            if n not in {m for m, _pg, _sz in body.positional_markers}:
                problems.append(f"the layout declares footnote {n} as a heading marker but no marker {n} was read")
    problems += _guidance_dash_problems(body, scheme)
    problems += _guidance_table_problems(articles, data, narrative, scheme)
    problems += _guidance_amendment_problems(body, articles, narrative, layout)

    # --- 3. exclusions ----------------------------------------------------
    problems += _guidance_repair_problems(body, data, layout)
    # --- 2e. headings that must be served --------------------------------
    problems += _guidance_title_unit_problems(narrative, scheme)
    problems += _guidance_recorded_problems(body, extraction, layout, ids)
    if layout is not None:
        problems += _guidance_furniture_problems(body, layout)
        problems += _guidance_declared_count_problems(body, layout)
        problems += _guidance_figure_problems(body, articles, layout)
        problems += _guidance_footnote_problems(body, layout)
    return problems
