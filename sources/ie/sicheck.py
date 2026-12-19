"""The gate for an Irish statutory instrument parsed from eISB HTML.

Three independent lines, none of which trusts the walker's own judgement:

1. TILING. The walker records, for every output unit, the run of source blocks it was made from
   (`parse_notes.tiling`). The gate re-reads the HTML, then requires that every text block of the
   instrument lands in exactly one tile, that the tiles run in source order, and that the words of
   each unit (marker keys included) equal, in order, the words of its tile. A dropped block, a
   repeated block, a moved provision or a reordered paragraph all change that equality.
2. OUTLINE. The HTML's own contents list (where it has one) must equal the regulations, parts,
   chapters and schedules the walker produced; regulation and paragraph numbers must run in turn,
   with every gap either absent or explained by the walker's own `gaps` (source quirks).
3. PDF. eISB publishes each S.I. as a typeset PDF too. After page furniture and footnote text are
   removed, every unit's letters and digits must occur in the PDF text, in document order, and
   hardly any PDF text may be left unused. Squashed alphanumerics are compared because pypdf puts
   spurious spaces and hyphenation breaks inside words.

What a clean run does not prove: that the walker split a regulation at the right sub-paragraph
boundary when the words are unchanged (the tile check sees words in order, not nesting); the PDF
and the HTML are two renderings of one publisher's text, so an error present in both is invisible.
"""

import difflib
import re
from collections import Counter
from pathlib import Path

from sources.ie import source_defects
from sources.ie.invariants import _check_sequence, _diff, _node_words, _order_key, check_shape
from sources.ie.sihtml import _REF_LINE_RE, pdf_text_for, read_blocks
from sources.ie.text import squash as _squash
from sources.ie.text import tokens

_ORDINAL_RE = re.compile(r"(?<=\d)(?:st|nd|rd|th)(?![a-z])")
_LIGATURE_RE = re.compile(r"(?<![^\W\d_])(Th|St)(?=[a-z])")

# eISB prints each page as "8 [183]" or "[80] 3" (page number and instrument number) then the
# series line, the instrument line and the title (which can wrap to a second line).
_PAGE_MARK_RE = re.compile(r"^(?:\d+\s*\[\d+\]|\[\d+\]\s*\d+)$")
_SERIES_RE = re.compile(r"^(?:STATUTORY INSTRUMENTS\.?|S\.I\. No\. \d+ of \d{4}|[\u2014_\-\u2013]{4,})$")
_NOTICE_RE = re.compile(r"^Notice of the making|Iris Oifigi", re.I)
_IMPRINT_RE = re.compile(r"PUBLISHED BY THE STATIONERY OFFICE")
_IMPRINT_START_RE = re.compile(r"^(?:BAILE .THA CLIATH|ARNA FHOILSI|DUBLIN|PUBLISHED BY THE STATIONERY OFFICE)\b")
_UNUSED_LIMIT = 0.01


def _unit_words(unit, data) -> list[str] | None:
    """The words an output unit should have, in the order the source prints them."""
    kind = unit["unit"]
    if kind == "preliminary":
        return tokens(data["preliminary"])
    if kind == "closing":
        return tokens(data.get("closing", ""))
    if kind == "explanatory_notes":
        return [w for line in data.get("explanatory_notes", []) for w in tokens(line)]
    if kind in ("contents", "furniture"):
        return None
    for article in data["articles"]:
        if article["id"] == kind:
            words = tokens(article.get("title") or "") + tokens(article["number"])
            for paragraph in article["paragraphs"]:
                words += _node_words(paragraph)
            return words + tokens(article.get("trailing_text", ""))
    for annex in data["annexes"]:
        if annex["id"] == kind:
            words = tokens(annex["label"]) + tokens(annex.get("title") or "")
            for part in annex["parts"]:
                # a reference line ("Regulation 80") prints above the PART heading it opens
                refs = [i for i in part["items"] if re.search(r"-r\d+$", i["id"])]
                for item in refs:
                    words += _node_words(item)
                if part.get("title"):
                    words += tokens(part["title"])
                for item in part["items"]:
                    if item not in refs:
                        words += _node_words(item)
            return words
    for entry in data["structure"]:
        if entry["id"] == kind:
            return tokens(entry["type"]) + tokens(entry["number"]) + tokens(entry.get("title") or "")
    return None


def _annex_title_anywhere(tile, data, source, expected) -> bool:
    """True if `source` and `expected` differ only in WHERE the schedule's title sits. A schedule's
    title is usually the first line after its heading, but S.I. 147/2024 Schedule 1 prints a lead-in
    paragraph first and its caption ("Inherent Responsibilities") above the table after it. Every
    other word must still be in order, and the title must occur whole, once, in the source."""
    annex = next((a for a in data["annexes"] if a["id"] == tile["unit"]), None)
    title = tokens(annex.get("title") or "") if annex else []
    n = len(title)
    if not n:
        return False
    skip = len(tokens(annex["label"]))
    rest_expected = expected[:skip] + expected[skip + n:]
    for at in range(skip, len(source) - n + 1):
        if source[at:at + n] == title and source[:at] + source[at + n:] == rest_expected:
            return True
    return False


def _check_tiling(blocks, data) -> list[str]:
    problems = []
    tiles = data["parse_notes"].get("tiling")
    if not tiles:
        return ["tiling: the output carries no parse_notes.tiling"]
    owner = {}
    for tile in tiles:
        for index in tile["blocks"]:
            if index in owner:
                problems.append(f"tiling: block {index} is used by both {owner[index]} and {tile['unit']}")
            owner[index] = tile["unit"]
    wanted = [b.index for b in blocks if b.text and b.fn_def is None]
    allowed = {b.index for b in blocks if b.fn_def is None}
    missing = [i for i in wanted if i not in owner]
    if missing:
        problems.append(f"tiling: {len(missing)} source blocks reach no output unit, first {missing[:3]}: {blocks[missing[0]].text[:80]!r}")
    unknown = sorted(set(owner) - allowed)
    if unknown:
        problems.append(f"tiling: tiles name blocks that are not instrument text: {unknown[:5]}")

    ids = [t["unit"] for t in tiles]
    served = (
        ["preliminary", "contents", "closing"]
        + [a["id"] for a in data["articles"]]
        + [a["id"] for a in data["annexes"]]
        + [s["id"] for s in data["structure"]]
        + (["explanatory_notes"] if data.get("explanatory_notes") else [])
        + (["furniture"] if data["parse_notes"].get("furniture") else [])
    )
    if len(ids) != len(set(ids)):
        problems.append("tiling: a unit is tiled more than once")
    if set(ids) != set(served):
        problems.append(f"tiling: units differ from the output: {sorted(set(ids) ^ set(served))[:6]}")
    start = {t["unit"]: t["blocks"][0] for t in tiles if t["blocks"]}
    for name, unit_ids in (
        ("regulations", [a["id"] for a in data["articles"]]),
        ("schedules", [a["id"] for a in data["annexes"]]),
        ("parts and chapters", [s["id"] for s in data["structure"]]),
    ):
        order = [start[i] for i in unit_ids if i in start]
        if order != sorted(order):
            problems.append(f"tiling: {name} are not served in the order they are printed")

    furniture = data["parse_notes"].get("furniture") or []
    for entry in furniture:
        if entry.get("class") != "schedule_reference_line" or not _REF_LINE_RE.match(entry.get("text", "")):
            problems.append(f"furniture: block {entry.get('block')} is not a recognised furniture line: {entry.get('text', '')[:50]!r}")
        elif blocks[entry["block"]].text != entry["text"]:
            problems.append(f"furniture: block {entry['block']} does not hold the recorded text")
    if [f["block"] for f in furniture] != next((t["blocks"] for t in tiles if t["unit"] == "furniture"), []):
        problems.append("furniture: the recorded furniture blocks are not the furniture tile")

    for tile in tiles:
        expected = _unit_words(tile, data)
        if expected is None:
            continue
        source = [w for i in tile["blocks"] for w in tokens(blocks[i].text)]
        problem = _diff(f"{tile['unit']}", source, expected)
        if problem:
            problem = None if _annex_title_anywhere(tile, data, source, expected) else problem
        if problem:
            problems.append("text: " + problem)
    return problems


def _check_outline(data) -> list[str]:
    problems = []
    contents = data.get("contents") or []
    if contents:
        regs = [(e["number"], e["title"]) for e in contents if e["type"] == "regulation"]
        out = [(a["number"], a.get("title") or "") for a in data["articles"]]
        if [n for n, _ in regs] != [n for n, _ in out]:
            seen = {n for n, _ in out}
            problems.append(
                f"contents: regulation numbers differ from the output ({len(regs)} listed, {len(out)} served, "
                f"listed but not served {[n for n, _ in regs if n not in seen][:5]})"
            )
        else:
            # the publisher's own contents list has typos of its own; a near match is a match
            for (n, listed), (_, served) in zip(regs, out):
                if difflib.SequenceMatcher(None, tokens(listed), tokens(served)).ratio() < 0.7:
                    problems.append(f"contents: regulation {n} is listed as {listed!r} but headed {served!r}")
        before_schedules = []
        for e in contents:
            if e["type"] == "schedule":
                break
            before_schedules.append(e)
        listed = [(e["type"], e["number"]) for e in before_schedules if e["type"] in ("part", "chapter")]
        served = [(s["type"], s["number"]) for s in data["structure"]]
        if listed != served:
            problems.append(f"contents: parts and chapters differ: {listed[:4]} vs {served[:4]}")
        schedules = [e for e in contents if e["type"] == "schedule"]
        if len(schedules) != len(data["annexes"]):
            problems.append(f"contents: {len(schedules)} schedules listed, {len(data['annexes'])} served")

    gaps = " ".join(data["parse_notes"].get("gaps", []))
    numbers = [a["number"] for a in data["articles"]]
    problems += _check_sequence("regulations", numbers)
    for article in data["articles"]:
        keys = [p["number"] for p in article["paragraphs"] if p["number"]]
        explained = f"Regulation {article['number']}:" in gaps
        problems += [f"{article['label']}: {p}" for p in _check_sequence("paragraphs", keys, repealed_ok=explained)]
    for message in data["parse_notes"].get("warnings", []):
        problems.append(f"walker warning: {message}")
    article_ids = {a["id"] for a in data["articles"]}
    for entry in data["structure"]:
        for ref in entry.get("sections", []):
            if ref not in article_ids:
                problems.append(f"structure: {entry['id']} lists {ref}, which is not a served regulation")
    return problems


def _footnote_checks(blocks, data) -> list[str]:
    defs = {b.fn_def: b for b in blocks if b.fn_def is not None}
    problems = []
    for note in data["footnotes"]:
        d = defs.get(note["anchor"])
        if d is None:
            problems.append(f"footnotes: {note['id']} has no definition in the source")
            continue
        raw = re.sub(rf"^\s*{re.escape(note['marker'])}\s*", "", d.text, count=1)
        if tokens(raw) != tokens(note["text"]):
            problems.append(f"footnotes: {note['id']} text differs from its definition")
    return problems


def plain(text: str) -> str:
    """ASCII letters and digits, lower case. Accented letters are dropped on both sides: the
    HTML prints "vis--vis" where the PDF has "vis-\u00e0-vis"."""
    return "".join(c for c in _squash(text) if ord(c) < 128)


def _pattern(text: str, refs=()) -> str:
    """A regular expression that matches `text` as the PDF prints it.

    The PDFs typeset "Th" and "St" as ligature glyphs which pypdf sometimes drops ("The size"
    reads "e size") and sometimes keeps, so a capitalised "Th"/"St" at a word start is optional;
    an ordinal suffix is optional too (eISB's HTML says "25st March", its PDF "25th").
    `refs` is [(marker, offset)] with offsets in `plain(text)`: a footnote reference is printed
    in the PDF text as a bare number where the HTML keeps it out of the text.
    """
    chars = []  # (kind, value)
    for m in re.finditer(r"(?<=\d)(?:st|nd|rd|th)\b|(Th|St)(?=[a-z])|.", text, re.S):
        if m.group(0)[:1] in "stnrdh" and len(m.group(0)) == 2 and not m.group(1) and m.group(0).islower():
            chars.append(("ord", ""))
        elif m.group(1) and not re.search(r"[^\W\d_]$", text[: m.start()]):
            chars.append(("opt", plain(m.group(1))))
        else:
            chars.extend(("lit", c) for c in plain(m.group(0)))
    out, count = [], 0
    marks = sorted(refs, key=lambda r: r[1])
    mi = 0
    for kind, value in chars:
        while mi < len(marks) and marks[mi][1] <= count:
            out.append(re.escape(plain(marks[mi][0])))
            mi += 1
        if kind == "ord":
            out.append("(?:st|nd|rd|th)?")
        elif kind == "opt":
            out.append(f"(?:{value})?")
        else:
            out.append(re.escape(value))
        count += len(value) if kind != "ord" else 0
    for marker, _ in marks[mi:]:
        out.append(re.escape(plain(marker)))
    return "".join(out)


def _block_pattern(block, title_plain) -> str:
    return _pattern(block.text, list(zip((m for m, _ in block.footnote_refs), block.ref_at)))


def _is_furniture(block, title) -> bool:
    text = block.text
    if _SERIES_RE.match(text):
        return True
    squashed = plain(text)
    return bool(squashed) and len(squashed) >= 8 and squashed in title


_TOP_FURNITURE_RE = re.compile(r"^\(Prn\. [A-Z0-9/]+\)$")


def _pdf_body(pdf_text: str, title: str) -> str:
    """The PDF's text as one plain string. Page furniture (page number, series line, instrument
    line, running title) is taken off the top of each page only, so a wrapped line in the text
    that happens to read "S.I. No. 6 of 2018" is kept; the imprint page is dropped."""
    lines = []
    for page in pdf_text.split("\f"):
        page_lines = [ln.strip() for ln in page.splitlines() if ln.strip()]
        if _IMPRINT_RE.search(page):
            # the imprint (Irish then English "published by ...") closes the last page, which can
            # also carry the end of the instrument or its explanatory note: cut there, keep the rest
            cut = next((n for n, ln in enumerate(page_lines) if _IMPRINT_START_RE.match(ln)), len(page_lines))
            page_lines = page_lines[:cut]
        i = 0
        while i < len(page_lines):
            ln = page_lines[i]
            if _PAGE_MARK_RE.match(ln) or _SERIES_RE.match(ln) or _TOP_FURNITURE_RE.match(ln):
                i += 1
                continue
            acc, j = "", i
            while j < len(page_lines) and plain(page_lines[j]) and title.startswith(acc + plain(page_lines[j])):
                acc += plain(page_lines[j])
                j += 1
            if title and acc == title:
                i = j
                continue
            break
        lines.extend(page_lines[i:])
    return plain("\n".join(lines))


def _prepared_body(blocks, data, pdf_text):
    """The PDF body with the footnote texts and the notice of making taken out (they sit at the
    foot of a page, inside whatever unit the page break cuts); and the problems met doing so."""
    problems = []
    title = plain(data["document"]["title"])
    body = _pdf_body(pdf_text, title)
    tiles = data["parse_notes"]["tiling"]
    removable = [(f"footnote {n['id']}", _pattern(n["marker"] + n["text"])) for n in data["footnotes"]]
    for t in tiles:
        if t["unit"] == "preliminary":
            removable += [("notice", _block_pattern(blocks[i], title)) for i in t["blocks"] if _NOTICE_RE.search(blocks[i].text)]
    for name, pattern in removable:
        found = re.compile(pattern).search(body)
        if found is None:
            problems.append(f"pdf: {name} text not found")
        else:
            body = body[: found.start()] + body[found.end():]
    return body, problems


def _check_pdf(blocks, data, pdf_text, notes) -> list[str]:
    title = plain(data["document"]["title"])
    body, problems = _prepared_body(blocks, data, pdf_text)
    tiles = data["parse_notes"]["tiling"]

    def locate(block_ids, start=0):
        parts = [_block_pattern(blocks[i], title) for i in block_ids if not _is_furniture(blocks[i], title)]
        pattern = "".join(parts)
        if not pattern:
            return None
        return re.compile(pattern).search(body, start)

    used = [False] * len(body)
    bag_used = 0

    def mark(found):
        for i in range(found.start(), found.end()):
            used[i] = True

    front = [t for t in tiles if t["unit"] in ("preliminary", "contents", "closing", "explanatory_notes")]
    run = sorted((t for t in tiles if t not in front and t["unit"] != "furniture" and t["blocks"]), key=lambda t: t["blocks"][0])
    reported = 0

    def report(message):
        nonlocal reported
        if reported < 12:
            problems.append(message)
        reported += 1

    fn_plain = {plain(n["marker"] + n["text"]) for n in data["footnotes"]} | {plain(n["text"]) for n in data["footnotes"]}

    def near(block, start):
        """A block that differs from the PDF by a few characters (the PDF and the HTML are two
        renderings and the publisher fixed one and not the other): accepted, and noted."""
        text = plain(block.text)
        if len(text) < 40:
            return None
        head = re.compile(_pattern(block.text[:40])).search(body, start) or re.compile(_pattern(block.text[:40])).search(body)
        if head is None:
            return None
        candidate = body[head.start(): head.start() + len(text) + 3]
        fold = lambda x: x.replace("th", "").replace("st", "")
        matcher = difflib.SequenceMatcher(None, fold(text), fold(candidate), autojunk=False)
        changes = [(fold(text)[i1:i2], fold(candidate)[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]
        # a trailing sliver of the next unit is not a difference
        diffs = [c for c in changes if c[0]]
        if sum(len(a) for a, _ in diffs) > max(4, len(text) // 33) or matcher.ratio() < 0.94:
            return None
        notes.append(f"note: {block.text[:50]!r} differs from the PDF at {diffs[:3]!r}")
        return head

    def first_free(pattern, start):
        """The first match at or after `start` that no earlier unit has already claimed: a schedule
        repeats identical rows ("PR1 | Responsibility for ...") in each of its parts, and each
        PDF occurrence belongs to exactly one of them."""
        compiled, pos = re.compile(pattern), start
        while True:
            found = compiled.search(body, pos)
            if found is None or not any(used[found.start():found.end()]):
                return found
            pos = found.start() + 1

    def block_by_block(unit, ids, start):
        """A run whose blocks the PDF prints in another order (a reference line above its
        heading) or a table whose cells it interleaves: each block is found on its own, a table
        row by its letters and digits within the next stretch of text."""
        nonlocal bag_used
        end = start
        for i in ids:
            block = blocks[i]
            if _is_furniture(block, title) or not plain(block.text) or plain(block.text) in fn_plain:
                continue
            pattern = _block_pattern(block, title)
            if block.kind == "row":
                found = first_free(pattern, start)  # identical rows each take their own occurrence
            else:
                found = re.compile(pattern).search(body, start) or re.compile(pattern).search(body)
            if found is not None:
                mark(found)
                end = max(end, found.end())
                continue
            if block.kind != "row":
                found = near(block, start)
                if found is not None:
                    continue
            if block.kind == "row":
                want = Counter(plain(block.text))
                window = Counter(body[start:start + 4 * sum(want.values()) + 3000])
                short = sum(max(0, n - window[c]) for c, n in want.items())
                if short <= max(2, 0.04 * sum(want.values())):
                    bag_used += sum(want.values())
                    continue
            report(f"pdf: {unit} text not found in the PDF ({block.text[:50]!r})")
        return end

    cursor = 0
    for tile in run:
        found = locate(tile["blocks"], cursor)
        if found is not None:
            cursor = found.end()
            mark(found)
            continue
        anywhere = locate(tile["blocks"])
        if anywhere is not None:
            report(f"pdf: {tile['unit']} appears out of order in the PDF text")
            mark(anywhere)
            continue
        block_by_block(tile["unit"], tile["blocks"], cursor)
    for tile in front:
        groups = [tile["blocks"]] if tile["unit"] == "contents" else [[i] for i in tile["blocks"]]
        for group in groups:
            if tile["unit"] == "preliminary" and _NOTICE_RE.search(blocks[group[0]].text):
                continue
            found = locate(group)
            if found is not None:
                mark(found)
            else:
                block_by_block(tile["unit"], group, 0)
    unused = (used.count(False) - bag_used) / max(len(used), 1)
    if unused > _UNUSED_LIMIT:
        # an S.I. whose HTML has no contents list still has one in the PDF: it must be the
        # served regulations, parts and chapters, in order, and nothing else
        masked = "".join("#" if u else c for c, u in zip(body, used))
        for entries in (
            [a["number"] + (a.get("title") or "") for a in data["articles"]],
            [e["type"] + e["number"] + (e.get("title") or "") for e in data["structure"]],
        ):
            at = 0
            for entry in entries:
                found = re.compile(_pattern(entry)).search(masked, at)
                if found is None:
                    continue
                at = found.end()
                mark(found)
        unused = (used.count(False) - bag_used) / max(len(used), 1)
    if unused > _UNUSED_LIMIT:
        first = used.index(False)
        problems.append(
            f"pdf: {unused:.1%} of the PDF text is not in any output unit (limit {_UNUSED_LIMIT:.0%}); "
            f"first near {body[max(0, first - 20):first + 40]!r}"
        )
    return problems


def _check_label_uniqueness(data, notes) -> list[str]:
    """Report (never fail) how many provision labels are shared by several units, into `notes`."""
    from collections import Counter

    seen: Counter = Counter()

    def walk(u):
        label = u.get("label")
        if label:
            seen[label] += 1
        for k in ("paragraphs", "sub_points", "parts", "points", "children"):
            for c in u.get(k) or []:
                if isinstance(c, dict):
                    walk(c)

    for a in data.get("articles", []) + data.get("annexes", []):
        for k in ("paragraphs", "sub_points", "parts", "points"):
            for c in a.get(k) or []:
                if isinstance(c, dict):
                    walk(c)
    dup = {k: v for k, v in seen.items() if v > 1}
    if dup and notes is not None:
        notes.append(f"labels: {len(dup)} labels shared by {sum(dup.values())} units (form prose / formula lines)")
    return []


def check_si(path, data, pdf_text=None, notes=None) -> list[str]:
    path = Path(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    pdf_text = pdf_text_for(path, pdf_text)
    blocks, repairs = read_blocks(html, pdf_text, path.stem.split('.')[0])
    problems = _check_tiling(blocks, data) + _check_outline(data) + _footnote_checks(blocks, data) + check_shape(data)
    if repairs != data["parse_notes"].get("source_repairs", []):
        problems.append("repairs: the source repairs recorded in parse_notes are not the ones the PDF evidences")
    slug = path.stem.split(".")[0]
    declared = source_defects.declared_repairs(slug)
    got = source_defects.recorded_repairs(repairs)
    if pdf_text and sorted(got) != sorted(declared):
        problems.append(
            "defects: the repairs the PDF evidences differ from the registry in sources/ie/source_defects.py "
            f"(undeclared {[g for g in got if g not in declared][:3]}, "
            f"no longer found {[d for d in declared if d not in got][:3]})"
        )
    problems += source_defects.check_documented_text(slug, html, pdf_text)
    problems += _check_label_uniqueness(data, notes)
    if pdf_text:
        problems += _check_pdf(blocks, data, pdf_text, notes if notes is not None else [])
    else:
        problems.append("pdf: no PDF text to check against (the S.I. is not verified against its typeset PDF)")
    return problems


__all__ = ["check_si"]
_ = _order_key
