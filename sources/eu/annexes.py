"""Walker for Annexes — a genuinely different structure from articles,
investigated directly against real MiCA HTML rather than assumed.

Four distinct shapes found across MiCA and its secondary legislation, all
rooted at <div class="eli-container" id="anx_N">:
  - Annex I/II/III: a title, then "Part A/B/C..." sub-headers, each followed
    by numbered ("N.") 2-cell point tables — the same key format Article
    146/147's amendment lists already use, so parse_point_table is reused.
  - Annex IV: a literal multi-column data table (minimum capital by service
    class), not a list of numbered items at all.
  - Annex V/VI: numbered infringement-list items, but as 3-cell rows (a
    blank spacer cell first) with content in a bare <span>, not <p>.
  - Secondary legislation (e.g. 32024R2902 Annexes II/IV): an unclassed
    table-of-contents table — 3 real, non-empty cells (a section label like
    "PART I:"/"I.", a title, a page number). Doesn't match either point-table
    shape above, so it's routed as a data table too.

Routing between data tables and point tables is decided purely by table
*shape* (has a class, or cell count doesn't match a known point-table
pattern) — never by which annex number it happens to be. parse_point_table
(sources/eu/points.py) owns all point-key syntax and validation; this module
doesn't re-derive it.
"""

import re

from sources.eu.points import is_data_table, is_point_table_shape, iter_blocks, parse_point_table
from common.schema import Annex, AnnexPart, clean_text

_ROMAN_VALUES = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


def roman_to_int(roman):
    result, i = 0, 0
    for value, numeral in _ROMAN_VALUES:
        while roman[i : i + len(numeral)] == numeral:
            result += value
            i += len(numeral)
    if i != len(roman):
        raise ValueError(f"not a valid roman numeral: '{roman}'")
    return result


def _bold_title_follows(tag):
    """True if a bold `oj-ti-grseq-1` heading comes after `tag` before the annex's first table."""
    for sibling in tag.find_next_siblings(["p", "table"]):
        if sibling.name == "table":
            return False
        if "oj-ti-grseq-1" in (sibling.get("class") or []):
            return bool(sibling.find("span", class_="oj-bold"))
        return False
    return False


# "PART I: GENERAL INSTRUCTIONS", "Part A: Information about ...": the printed "Part A" is the citation.
_SHORT_HEADING_RE = re.compile(r"^((?:PART|Part|SECTION|Section)\s+[A-Z0-9]+)(?:\s*:|$)")


def _heading_chain(parts, n):
    """The headings an item of part `n` is cited under, as printed: its own title, preceded by any "Part X" /
    "Section X" heading in the run of heading-only parts printed straight before it ("SECTION A", a
    sub-heading, then this part). Other headings in that run belong to a different level and are left out,
    as is a heading that is wholly a parenthesised cross-reference ("(as referred to in ...)"). A part with
    items, or with prose of its own, ends the run. "Part A: <long title>" is cited as "Part A"."""
    chain = []
    k = n - 1
    while k >= 0 and parts[k].title and not parts[k].items and not parts[k].trailing_text:
        if _SHORT_HEADING_RE.match(parts[k].title):
            chain.insert(0, parts[k].title)
        k -= 1
    if parts[n].title:
        chain.append(parts[n].title)
    chain = [t for t in chain if not (t.startswith("(") and t.endswith(")"))]
    return [m.group(1) if (m := _SHORT_HEADING_RE.match(t)) else t for t in chain]


def label_items(points, context, parent=None):
    """Label annex items from what the document prints: the annex and heading(s) in `context`, then the point
    as printed ("point 10", "point 10(a)", "point (a)"). A dash item prints no number: it is labelled
    "unnumbered item (position N)", N its place in its list. The middle segment of an item id is the
    ordinal of a heading group and is never shown. `parent` is the (reference, is a point) of the item above."""
    for point in points:
        above, above_is_point = parent or ("", False)
        if point.key.startswith("bullet_"):
            ref = ", ".join(x for x in (above, f"unnumbered item (position {point.key.removeprefix('bullet_')})") if x)
            is_point = False
        else:
            printed = point.marker.rstrip(".")
            segment = printed if printed.isdigit() and not above else (printed if printed.startswith("(") else f"({printed})")
            ref = above + segment if above_is_point else ", ".join(x for x in (above, f"point {segment}") if x)
            is_point = True
        point.label = f"{context}, {ref}"
        label_items(point.sub_points, context, (ref, is_point))


def parse_annexes(soup):
    annexes = []
    for div in soup.find_all("div", class_="eli-container", id=re.compile(r"^anx_([IVXLCDM]+|\d+)$")):
        suffix = div["id"].removeprefix("anx_")
        if suffix.isdigit():
            # A single unnumbered "ANNEX" (no printed roman numeral) gets
            # id="anx_1" instead of "anx_I" — seen across 12 secondary-
            # legislation instruments that have exactly one annex titled
            # just "ANNEX". No numeral is printed, so roman is empty.
            roman = ""
            number = suffix
        else:
            roman = suffix
            number = str(roman_to_int(roman))

        # The annex title lives in one of two places depending on document:
        # most secondary-legislation instruments print it as a second
        # consecutive <p class="oj-doc-ti"> right after the "ANNEX N" label
        # (e.g. "ANNEX I" then "FORM FOR REQUEST FOR..."); MiCA's own
        # annexes instead fold it into the first oj-ti-grseq-1 paragraph.
        # Detect the doc-ti case first (skip both label + title from the
        # main loop below), falling back to the old oj-ti-grseq-1 detection
        # when there's no second oj-doc-ti paragraph.
        leading_doc_ti = []
        for p in div.find_all("p", recursive=False):
            if p.get("class") and "oj-doc-ti" in p["class"]:
                leading_doc_ti.append(p)
            else:
                break
        title = clean_text(leading_doc_ti[1]) if len(leading_doc_ti) >= 2 else ""
        skip_tags = set(leading_doc_ti[:2] if title else leading_doc_ti[:1])

        # A third title-placement shape (PSD2 Annex II, 32015L2366): a
        # single <p class="oj-ti-tbl"> immediately after the "ANNEX N"
        # label, wrapping the title in a <span class="oj-bold"> — this
        # annex has no Parts at all (just one data table), so it's neither
        # the "second oj-doc-ti" pair above nor a Part's own
        # oj-ti-grseq-1 title (handled in the main loop below).
        if not title and leading_doc_ti:
            next_p = leading_doc_ti[-1].find_next_sibling("p")
            if next_p and next_p.get("class") and "oj-ti-tbl" in next_p["class"]:
                title = clean_text(next_p)
                skip_tags.add(next_p)

        parts = []
        current_title = None
        current_items = []
        current_trailing = []
        data_table_rows = []
        # A table caption (oj-ti-tbl) belongs to the table that follows it:
        # kept with that table's content when the table is emitted as item(s),
        # dropped with it when the table is a data table (not served).
        pending_caption = []
        # A heading printed before the bold annex title ("SECTION 1" / "PART A", then the bold title line) is
        # the title of the first part, like "SECTION 2", "SECTION 3" after it; the bold line alone is the
        # annex title. It is read first but served after the title (the gate knows).
        pre_title = []

        def flush():
            if current_title is not None or current_items or current_trailing:
                parts.append(
                    AnnexPart(
                        title=current_title,
                        items=list(current_items),
                        trailing_text=" ".join(current_trailing),
                    )
                )

        for tag in iter_blocks(div, f"annex {div['id']}", inline=("span",)):
            if tag in skip_tags:
                continue
            if tag.name in ("p", "span"):
                if not (tag.get("class") and "oj-ti-grseq-1" in tag["class"]):
                    # A stray oj-normal paragraph directly in the annex body
                    # (not a part header, not inside an item table) — a
                    # lead-in before the part's table(s) or a closing
                    # sentence after them. Real content; keep it rather than
                    # silently dropping it (32025R0299 QA finding).
                    # Unclassed <p>/<span> come from wrapper divs (32025R1126
                    # Annex I form text) and are kept the same way. Any other
                    # class carrying text raises rather than being dropped.
                    classes = tag.get("class") or []
                    text = clean_text(tag)
                    if text and not (set(classes) & {"oj-note"}):
                        if classes and not set(classes) & {"oj-normal", "oj-ti-tbl"}:
                            raise ValueError(
                                f"annex {div['id']}: unhandled <{tag.name} class={classes}>: {text[:60]!r}"
                            )
                        if "oj-ti-tbl" in classes:
                            pending_caption.append(text)
                        else:
                            current_trailing.append(text)
                    continue
                text = clean_text(tag)
                if not title and tag.find("span", class_="oj-bold"):
                    title = text
                    if pre_title:
                        current_title = " ".join(pre_title)
                        pre_title = []
                    continue
                if not title and not parts and current_title is None and not current_items and _bold_title_follows(tag):
                    pre_title.append(text)
                    continue
                flush()
                current_title = text
                current_items = []
                current_trailing = []
            elif tag.name == "table":
                # Route by table *shape*, not by which annex this is.
                # A classed table (oj-table, borderOj, etc.) is always a
                # data table. An unclassed table is only a point table if
                # its first row's cell count matches one of the two known
                # point-table shapes (2 cells, or 3 cells with an empty
                # leading spacer) — parse_point_table itself still validates
                # the key syntax inside and raises loudly if it doesn't
                # recognize it. Anything else (e.g. a 3-real-cell table of
                # contents row) is a data table.
                tbody = tag.find("tbody")
                rows = tbody.find_all("tr", recursive=False) if tbody else []

                is_point_table = not is_data_table(tag) and is_point_table_shape(tag)

                if is_point_table and pending_caption:
                    current_trailing.append(" ".join(pending_caption))
                pending_caption = []

                if is_point_table:
                    item_id = f"{div['id']}.{len(parts) + 1:03d}"
                    # dash_index: position within the part, so unlettered
                    # "—" items get distinct ids (bullet_1, bullet_2, ...).
                    current_items.append(
                        parse_point_table(
                            tag, item_id, dash_index=len(current_items) + 1, keep_marker=True
                        )
                    )
                else:
                    # Treat as data table
                    rows_data = (
                        [
                            [clean_text(td) for td in tr.find_all("td", recursive=False)]
                            for tr in rows
                        ]
                        if tbody
                        else []
                    )
                    data_table_rows.extend(rows_data)
        if pending_caption:
            raise ValueError(f"annex {div['id']}: caption {pending_caption[0][:40]!r} has no table")
        flush()

        annex_label = f"Annex {roman}" if roman else "Annex"
        for n, part in enumerate(parts):
            part.label = f"{annex_label}, {part.title}" if part.title else annex_label
            label_items(part.items, ", ".join([annex_label, *_heading_chain(parts, n)]))

        annexes.append(
            Annex(
                type="annex",
                roman=roman,
                number=number,
                id=div["id"],
                title=title,
                label=annex_label,
                parts=parts,
                data_table=data_table_rows or None,
            )
        )
    return annexes
