"""Table-walker for lettered sub-points, which have no native id in the ELI schema.

Scoped to *inside* a single paragraph div only — each lettered point is a
plain two-cell <table> with no id attribute, so the letter itself must be
read from the printed key cell and used to synthesize the point's citation
id (never table position — a citation must match how a lawyer would
actually cite the provision, and table position isn't stable across
document variants).
"""

import re

from common.schema import QUOTE_CHARS, clean_text
from sources.eu.schema import EuPoint

_PARAGRAPH_DIV_ID_RE = re.compile(r"^\d{3}\.\d{3}$")


def iter_blocks(parent, where, inline=()):
    """Yield the <p>/<table> blocks under `parent` in document order,
    descending into plain wrapper <div>s (e.g. MiCA Art 6(3)'s mandatory
    statement, 32025R1126 Annex I's form text). Numbered paragraph divs
    (NNN.NNN) are other units and are skipped. Any other element that
    carries text raises: an original-act walker must not drop content
    silently (same rule as consolidated.py). `inline` names extra tags
    (e.g. "span") that are yielded as blocks too."""
    for child in parent.children:
        name = getattr(child, "name", None)
        if name is None:
            if type(child).__name__ == "NavigableString" and child.strip():
                raise ValueError(f"{where}: unexpected bare text {child.strip()[:60]!r}")
            continue
        if name in ("p", "table") or name in inline:
            yield child
        elif name == "div":
            if _PARAGRAPH_DIV_ID_RE.match(child.get("id") or ""):
                continue
            yield from iter_blocks(child, where, inline)
        elif child.get_text(strip=True):
            raise ValueError(f"{where}: unhandled <{name}> element carrying text")


_KEY_RE = re.compile(r"^\(([a-zA-Z0-9]+)\)$")
# Amendment articles (e.g. Art 146, 147) quote a replacement list from
# ANOTHER document's Annex, sometimes formatted "N." rather than "(N)".
_QUOTED_KEY_RE = re.compile(r"^(\d+)\.$")
# A table-of-contents-style annex item list (e.g. MiCA secondary legislation
# 32024R2902 Annex II item 10) uses a bare lowercase letter + period ("a.",
# "b.") instead of either format above — a third real key shape, found via
# direct HTML inspection rather than assumed.
_LETTER_DOT_KEY_RE = re.compile(r"^([a-z])\.$")
# Whichever format, the item opening a quoted block carries a leading (and
# sometimes trailing) quotation mark — strip those before matching either
# pattern rather than special-casing every quote/format combination.
# (QUOTE_CHARS itself lives in schema.py — core.py needs the identical set.)
# Deeper-nested dash bullets (e.g. inside Art 17(1)(b)(ii)) carry NO printed
# key at all — just an indent marker, no letter/number/anything to preserve.
# Positional numbering is the one legitimate exception to "never table
# position": there is no position-independent label to lose in the first
# place, unlike the lettered/numbered cases the citation-ID rule protects.
_DASH_KEYS = {"—", "-", "–"}
# PSD2 Art 9(1) (32015L2366) uses the same 2-cell point-table shape purely
# for visual indentation of named (not numbered) blocks — "Method A"/"Method
# B"/"Method C" — with a genuinely blank first cell (a lone non-breaking
# space, not any dash/letter/number). Confirmed via direct HTML inspection
# this is the ONLY blank-key shape in the whole document (467 point-shaped
# tables checked, exactly 3 blank). Same "no printed label to lose" logic as
# the dash-bullet case above applies: there is nothing position-independent
# to preserve, so positional numbering is legitimate here too.


def is_data_table(table):
    """True for a literal data/formula table, false for a lettered point.

    Every genuine lettered/numbered point <table> in the ELI schema carries
    no `class` attribute at all; literal data tables (MiCA Annex IV) and
    formula tables (fraction rendering, e.g. secondary-legislation RTS
    liquidity formulas) always do (`oj-table`, `borderOj`, or similar) —
    confirmed against every fixture parsed so far (2026-07-07). Checking for
    "any class" rather than a specific allowlisted name is deliberate: a
    still-unknown class name should also route here, not crash.
    """
    return bool(table.get("class"))


def is_point_table_shape(table):
    """True if an unclassed table's first row has a point-table cell count.

    2 cells, or 3 cells with an empty leading spacer cell — the two shapes
    parse_point_table itself recognizes and validates. Callers still need
    this before invoking parse_point_table because a data table (e.g. a
    3-real-cell table-of-contents row) must be routed away from it entirely,
    not fed in and rejected.
    """
    tbody = table.find("tbody")
    rows = tbody.find_all("tr", recursive=False) if tbody else []
    cells_in_first_row = rows[0].find_all("td", recursive=False) if rows else []
    return len(cells_in_first_row) == 2 or (
        len(cells_in_first_row) == 3 and not clean_text(cells_in_first_row[0])
    )


def table_row_text(table):
    """Flatten a data/formula table's rows into a single string, in order."""
    tbody = table.find("tbody")
    if not tbody:
        return ""
    rows = [clean_text(tr) for tr in tbody.find_all("tr", recursive=False)]
    return " / ".join(r for r in rows if r)


def parse_point_table(table, paragraph_id, dash_index=0, keep_marker=False):
    """Parse a single lettered/numbered point <table> into a Point.

    Recurses into any nested point <table>s found inside the content cell
    (e.g. a lettered point with its own roman-numeral sub-points) so deeper
    sub-clause nesting is preserved as structured `sub_points`, not silently
    flattened into the parent point's text.
    """
    tbody = table.find("tbody")
    rows = tbody.find_all("tr", recursive=False) if tbody else []
    if len(rows) != 1:
        raise ValueError(
            f"paragraph {paragraph_id}: expected exactly 1 row in point table, found {len(rows)}"
        )
    cells = rows[0].find_all("td", recursive=False)
    # Annex V/VI's infringement-list tables have 3 cells: an empty leading
    # one (no id attribute for the row, so a spacer cell instead), the key,
    # then the content — same 2-meaningful-cells shape once the empty
    # leading cell is dropped.
    if len(cells) == 3 and not clean_text(cells[0]):
        cells = cells[1:]
    if len(cells) != 2:
        raise ValueError(
            f"paragraph {paragraph_id}: expected a 2-cell point table, found {len(cells)} cells"
        )
    key_text = clean_text(cells[0]).strip(QUOTE_CHARS)
    # Form tick-boxes ("☐ (a)", 32025R1126 Annex I) print the box before the
    # key; the box is kept as the start of the point text.
    tick = key_text.startswith("☐")
    if tick:
        key_text = key_text.removeprefix("☐").strip()
    if key_text in _DASH_KEYS or not key_text:
        key = f"bullet_{dash_index}"
    else:
        match = (
            _KEY_RE.match(key_text)
            or _QUOTED_KEY_RE.match(key_text)
            or _LETTER_DOT_KEY_RE.match(key_text)
        )
        if not match:
            raise ValueError(f"paragraph {paragraph_id}: unrecognized point key '{key_text}'")
        key = match.group(1)
    point_id = f"{paragraph_id}.point_{key}"

    # Content is usually one or more direct <p>; Annex V/VI's infringement
    # lists put it in a bare <span> instead — the previous fallback
    # (clean_text(cells[1]) when content_children is empty) only covered a
    # span with NO nested table alongside it. PSD2 Annex I items 3/4
    # (32015L2366) have a lead <span> immediately followed by their own
    # nested (a)/(b)/(c) point tables — content_children was non-empty
    # (it found the tables), so that fallback never triggered and the span
    # was silently dropped since the walk below didn't look for "span" at
    # all. Now included in the same walk as <p>/<div>, so a lead span with
    # sibling tables is treated as this point's own lead text, exactly like
    # a lead <p> would be.
    # Amendment articles (e.g. DORA Art 59-61 quoting EMIR/CRA Regulation
    # text) wrap the actual replacement text in a direct <div id="NNN.NNN">
    # sibling instead of a <p> — that id coincidentally matches the amended
    # document's own paragraph numbering, not this document's (see core.py's
    # recursive=False fix for the same collision), so its text must still be
    # collected here. A trailing <p class="oj-note"> is the footnote's own
    # citation text, not part of the substantive point — excluded.
    # recursive=False throughout: a sub-point's own content cell might have
    # further nesting still, handled by the recursive parse_point_table call
    # below, not by accidentally slurping grandchild text/tables here.
    #
    # <p>/<div> before the first nested <table> are the point's own lead
    # text; anything after are a closing sentence (e.g. DORA Art 20(1)(a): a
    # lead clause, then (i)/(ii)/(iii), then "When developing those draft
    # regulatory technical standards, ..."). Found via adversarial audit
    # (2026-07-07) — treating all content_children as one flat list glued
    # the closing sentence onto the lead regardless of the table between
    # them, same root cause as core.py's paragraph-level fix.
    content_children = cells[1].find_all(["p", "div", "span", "table"], recursive=False)
    lead_parts, trailing_parts = [], []
    seen_table = False
    bridging = bridging_blocks(content_children)
    for child in content_children:
        if child.name == "table":
            seen_table = True
            continue
        if child.name == "p" and child.get("class") and "oj-note" in child["class"]:
            continue
        if id(child) in bridging:
            continue  # stored with the sub-list it follows, below
        (trailing_parts if seen_table else lead_parts).append(clean_text(child))
    text = " ".join(t for t in lead_parts if t) if content_children else clean_text(cells[1])
    trailing_text = " ".join(t for t in trailing_parts if t)
    if tick:
        text = f"☐ {text}"

    # A point can carry two separate sub-lists split by a sentence (MiFID II
    # Art 4(1)(1): an (a)/(b) list, "However, ...", then its own (a)-(d)
    # list), so group the tables into runs exactly as parse_points does.
    sub_runs, current_run, bridges = [], [], {}
    for child in content_children:
        if child.name == "table":
            current_run.append(child)
        elif current_run and not (child.get("class") and "oj-note" in child["class"]):
            sub_runs.append(current_run)
            current_run = []
        if id(child) in bridging and sub_runs:
            bridges.setdefault(len(sub_runs) - 1, []).append(clean_text(child))
    if current_run:
        sub_runs.append(current_run)
    sub_points, interstitial = _parse_runs(
        sub_runs, point_id, continuous_bullets=True, bridges=bridges, keep_marker=keep_marker
    )

    return EuPoint(id=point_id, key=key, text=text, sub_points=sub_points, trailing_text=trailing_text,
                   interstitial=interstitial, marker=key_text if keep_marker else None)


def _is_note(block):
    return bool(block.get("class")) and "oj-note" in block["class"]


def bridging_blocks(blocks):
    """Ids of the non-table blocks that sit BETWEEN two point-list runs ("provided that:", "However, ...",
    "... shall mean any of the following:"). They belong to neither list: the parent keeps them as its own
    `interstitial` entries, each after the last point of the list above it (served as a continuation unit
    between the two lists); text after the last list stays the parent's trailing text."""
    tables = [i for i, block in enumerate(blocks) if block.name == "table" and not is_data_table(block)]
    if len(tables) < 2:
        return set()
    return {
        id(block) for i, block in enumerate(blocks)
        if tables[0] < i < tables[-1] and block.name != "table" and not _is_note(block)
    }


def parse_points(paragraph_div, paragraph_id):
    """Parse every lettered/numbered point <table> directly under the paragraph.

    Usually a single run of tables. Some paragraphs (e.g. secondary-legislation
    32025R1142 Art 6(1): a main (a)/(b)/(c) list, then a sentence — "For the
    purposes of ... point (b)(ii), ... shall mean any of the following:" —
    then its OWN (a)/(b)/(c) list) contain two separate point-list "runs"
    split by an intervening <p>. Flattening both runs into one id-space
    collided identical printed keys ("point_a" twice) — found via QA wave 4
    fan-out (2026-07-08).

    A later run only gets its ids (not its printed `key`, which always stays
    the literal letter/number per the citation-ID grammar) disambiguated with
    a group suffix when its keys actually collide with an earlier run's.
    DORA Art 36(1) has the same two-run shape (a lead list, a bridging
    sentence, then a second list) but with non-colliding key alphabets
    (a/b, then i/ii/iii/iv) — those ids were already unique and must stay
    untouched, or every downstream reference/citation to them silently
    breaks and from-scratch reproducibility is lost for no reason.
    """
    blocks = list(iter_blocks(paragraph_div, f"paragraph {paragraph_id}"))
    bridging = bridging_blocks(blocks)
    runs, bridges, current_run = [], {}, []
    for child in blocks:
        if child.name == "table":
            if not is_data_table(child):
                current_run.append(child)
            continue
        if current_run:
            runs.append(current_run)
            current_run = []
        if id(child) in bridging and runs:
            bridges.setdefault(len(runs) - 1, []).append(clean_text(child))
    if current_run:
        runs.append(current_run)

    return _parse_runs(runs, paragraph_id, bridges=bridges)


def _parse_runs(runs, paragraph_id, continuous_bullets=False, bridges=None, keep_marker=False):
    """Parse each run of point tables; a later run whose keys collide with an
    earlier run's gets a `.grpN` id suffix (see parse_points). Nested
    sub-points number dash bullets across the whole list, not per run
    (`continuous_bullets`), so their ids stay as they were before runs."""
    points, interstitial = [], []
    used_keys = set()
    seen = 0
    for run_index, run in enumerate(runs):
        base = seen if continuous_bullets else 0
        seen += len(run)
        # dash_index=i+1 matters when a run's points are themselves
        # top-level dash bullets with no letter/number at all (e.g. GDPR
        # Art 53(1): 4 unlettered "—" items directly under the paragraph,
        # not nested under a lettered/numbered parent) — found via the
        # generic-invariants test suite (2026). Harmless for lettered/
        # numbered points, which ignore dash_index entirely. Same
        # enumerate-based indexing already used for nested sub_points.
        run_points = [
            parse_point_table(table, paragraph_id, dash_index=base + i + 1, keep_marker=keep_marker)
            for i, table in enumerate(run)
        ]
        if run_index > 0 and any(pt.key in used_keys for pt in run_points):
            run_paragraph_id = f"{paragraph_id}.grp{run_index}"
            run_points = [
                parse_point_table(table, run_paragraph_id, dash_index=base + i + 1, keep_marker=keep_marker)
                for i, table in enumerate(run)
            ]
        text = " ".join(t for t in (bridges or {}).get(run_index, []) if t)
        if text and run_points:
            interstitial.append({"after": run_points[-1].id, "text": text})
        points.extend(run_points)
        used_keys.update(pt.key for pt in run_points)
    return points, interstitial
