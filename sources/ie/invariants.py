"""Mechanical completeness checks for Irish documents: the gate `ingest` runs after every parse.

There is no NumberOfProvisions to reconcile against (UK) and no outline to match (guidance), so
completeness is established from the source itself:

Acts (XML)
  * every <sect> of the source is exactly one Article, in order, and every section the
    contents table (<acttoc>) lists is among them, once;
  * for every section, the ordered words of the output (number, subsections, paragraphs,
    quoted text, trailing text) equal the ordered words of the source subtree, read here by
    an extractor that shares no code with the walker, with annotations, footnotes and change
    markers excluded. Equality of the ordered word list is containment both ways, and it also
    catches a provision moved within its section;
  * titles, part/chapter headings, schedules and footnotes the same way;
  * every <?change?> marker of the source is an Amendment somewhere, with a resolved note;
  * section numbers, and subsection numbers within a section, rise without unexplained gaps;
  * ids are unique and the level builder reported nothing it could not place.

S.I.s (HTML, no ids, no provision elements): see check_si below. Text is read against the
eISB PDF as an independent second source, plus numbering continuity and the HTML's own contents
list where it has one.

What a clean run does NOT prove: that the words are the law. The LRC's revised text is its
own consolidation, and S.I.s are never consolidated: read `document.version` and
`document.authoritative`. Equality is of alphanumeric words, so a changed punctuation mark,
quote style or a dropped "(" is invisible.
"""

import re
from pathlib import Path

from sources.ie import xmlact
from sources.ie.amendments import note_type
from sources.ie.text import STRAY_GT_RE, squash, tokens, wrong_ordinals

# The source extractor: deliberately its own table, not xmlact.CHARS.
_CHAR = {
    "emdash": "\u2014", "odq": "\u201c", "cdq": "\u201d", "osq": "\u2018", "csq": "\u2019", "euro": "\u20ac",
    "bull": "\u2022", "afada": "\u00e1", "efada": "\u00e9", "ifada": "\u00ed", "ofada": "\u00f3",
    "ufada": "\u00fa", "Afada": "\u00c1", "Efada": "\u00c9", "Ifada": "\u00cd", "Ofada": "\u00d3",
    "Ufada": "\u00da",
}


def _iter(element):
    """Every node under `element`, annotations excluded (they quote other instruments' text)."""
    for child in element:
        if isinstance(child.tag, str) and child.tag == "div" and "annotations" in (child.get("class") or ""):
            continue
        yield child
        if isinstance(child.tag, str):
            yield from _iter(child)


def _words(element, skip_fn=True) -> list[str]:
    """Words of an element's printed text: no annotations, footnotes or processing instructions."""
    return tokens(_raw(element, skip_fn))


_FILLS: dict = {}  # href -> declared defect, for the Act being checked (see check_ie_document)


def _raw(element, skip_fn=True) -> str:
    out = []

    def walk(node):
        if node.text:
            out.append(node.text)
        for child in node:
            tag = child.tag
            if not isinstance(tag, str):
                pass  # <?change?> / <?source?>
            elif tag in _CHAR:
                out.append(_CHAR[tag])
            elif tag == "graphic":
                if child.get("href") in _FILLS:
                    out.append(f" {_FILLS[child.get('href')]['text']} ")
            elif tag == "fn" and skip_fn:
                pass
            elif tag == "div" and "annotations" in (child.get("class") or ""):
                pass
            else:
                walk(child)
                if tag == "p":
                    out.append(" ")
            if child.tail:
                out.append(child.tail)

    walk(element)
    return "".join(out)


def _node_words(node, with_key=True) -> list[str]:
    """Words of an output Paragraph/Point in reading order."""
    words = []
    key = node.get("number") if "number" in node else node.get("key")
    if key and with_key:
        words += tokens(key)
    words += tokens(node.get("text", ""))
    for child in node.get("points", []) + node.get("sub_points", []):
        words += _node_words(child)
    words += tokens(node.get("trailing_text", ""))
    return words


def _article_words(article) -> list[str]:
    words = tokens(article["number"])
    for paragraph in article["paragraphs"]:
        words += _node_words(paragraph)
    words += tokens(article.get("trailing_text", ""))
    return words


def _sect_words(sect) -> list[str]:
    words = []
    for child in sect:
        if child.tag == "p":
            words += _words(child)
        elif child.tag == "table":
            for cell in child.iter("td"):
                words += _words(cell)
    return words


def _diff(label, expected, actual) -> str | None:
    if expected == actual:
        return None
    n = 0
    while n < min(len(expected), len(actual)) and expected[n] == actual[n]:
        n += 1
    return (
        f"{label}: words differ at word {n}: source {' '.join(expected[max(0, n - 3):n + 6])!r} "
        f"vs output {' '.join(actual[max(0, n - 3):n + 6])!r} "
        f"({len(expected)} source words, {len(actual)} output words)"
    )


def _order_key(number: str):
    m = re.fullmatch(r"(\d+)([A-Z]*)", number)
    return (int(m.group(1)), m.group(2)) if m else None


def _check_sequence(label, numbers, repealed_ok=False) -> list[str]:
    """Numbers must rise; an integer step of more than one must be explained."""
    problems = []
    prev = None
    for number in numbers:
        key = _order_key(number)
        if key is None:
            problems.append(f"{label}: {number!r} is not a printed number")
            continue
        if prev is not None:
            if key <= prev:
                problems.append(f"{label}: {number} follows {prev[0]}{prev[1]} out of order")
            elif key[0] - prev[0] > 1 and not repealed_ok:
                problems.append(f"{label}: gap from {prev[0]}{prev[1]} to {number}")
        prev = key
    return problems


def _walk_nodes(node):
    yield node
    for child in node.get("points", []) + node.get("sub_points", []):
        yield from _walk_nodes(child)


def _ids(data):
    ids = []
    for article in data["articles"]:
        ids.append(article["id"])
        for paragraph in article["paragraphs"]:
            ids.append(paragraph["id"])  # an unnumbered lead paragraph has its own id, never the article's
            ids += [n["id"] for p in paragraph.get("points", []) for n in _walk_nodes(p)]
    for annex in data["annexes"]:
        ids.append(annex["id"])
        for part in annex["parts"]:
            ids += [n["id"] for item in part["items"] for n in _walk_nodes(item)]
    return ids


def _all_amendments(data):
    def walk(node):
        if isinstance(node, dict):
            for a in node.get("amendments", []) or []:
                yield a
            for v in node.values():
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)

    return list(walk([data["articles"], data["annexes"]]))


def _units(data):
    """Every paragraph and point of the output, with the unit (article or annex) it sits in."""
    for article in data["articles"]:
        for paragraph in article["paragraphs"]:
            for node in _walk_nodes(paragraph):
                yield article["label"], node
    for annex in data["annexes"]:
        for part in annex["parts"]:
            for item in part["items"]:
                for node in _walk_nodes(item):
                    yield annex["label"], node


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in ("terms_used", "amendments"):
                yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


_CONNECTOR_RE = re.compile(r"^[,;]?\s*(?:and|or)\s*[,;.]?$", re.IGNORECASE)


def check_shape(data) -> list[str]:
    """Checks every Irish document must pass, whatever its source format."""
    problems = []
    seen, dupes = set(), set()
    for ident in _ids(data):
        (dupes if ident in seen else seen).add(ident)
    if dupes:
        problems.append(f"duplicate ids: {sorted(dupes)[:8]}")
    connectors, empty = [], []
    for unit, node in _units(data):
        text = (node.get("text") or "").strip()
        children = node.get("points", []) + node.get("sub_points", [])
        if not node.get("key", node.get("number")) and _CONNECTOR_RE.match(text):
            connectors.append(node["id"])
        if not text and not children and not (node.get("trailing_text") or "").strip():
            empty.append(node["id"])
    strings = list(_strings([data.get("preliminary", ""), data["articles"], data["annexes"]]))
    stray = [t[:40] for t in strings if STRAY_GT_RE.search(t)]
    if stray:
        problems.append(f"stray '>' before a word (a source artefact that must be removed): {stray[:3]}")
    ordinals = sorted({o for t in strings for o in wrong_ordinals(t)})
    if ordinals:
        problems.append(f"ordinals with the wrong suffix (typos the PDF does not share): {ordinals[:5]}")
    if connectors:
        problems.append(f"connector words served as units of their own (they belong to the item they follow): {connectors[:8]}")
    if empty:
        problems.append(f"nodes with no text and no children: {empty[:8]}")
    for article in data["articles"]:
        for paragraph in article["paragraphs"]:
            if not paragraph["number"] and len(article["paragraphs"]) == 1 and paragraph["id"] == article["id"]:
                problems.append(f"{article['label']}: the lead paragraph reuses the article's id")
    return problems


def _toc_refs(root) -> list[str]:
    toc = root.find(".//acttoc")
    if toc is None:
        return []
    refs = [x.get("href")[1:] for x in toc.iter("xref") if (x.get("href") or "").startswith("#SEC")]
    if refs:
        return refs
    refs = []
    for p in toc.iter("p"):
        m = re.match(r"\s*(\d+[A-Z]*)\.\s", "".join(p.itertext()))
        if m:
            refs.append(f"SEC{m.group(1)}")
    return refs


def source_sect_id(sect) -> str | None:
    """A section's id as the source gives it: the id attribute, else (eISB's enacted XML for newer
    Acts has none) "SEC" and the printed number of its <number> element."""
    if sect.get("id"):
        return sect.get("id")
    number = sect.find("number")
    raw = re.sub(r"\s+", "", "".join(number.itertext())).rstrip(".") if number is not None else ""
    return f"SEC{raw}" if raw else None


def source_container_id(el, parent_id="") -> str | None:
    """A part's or chapter's id as the source gives it, else derived from the printed heading
    ("PART 2" -> PART2, a chapter inside it PART2-CHAP1), like the LRC's own ids."""
    if el.get("id"):
        return el.get("id")
    title = el.find("title")
    first = " ".join("".join(title.find("p").itertext()).split()) if title is not None and title.find("p") is not None else ""
    m = re.match(rf"(?i){el.tag}\s+(\S+)$", first)
    if not m:
        return None
    number = m.group(1).upper()
    return f"{parent_id}-CHAP{number}" if el.tag == "chapter" and parent_id else f"{el.tag.upper()}{number}"


def check_act(root, data) -> list[str]:
    problems = []
    sects = list(root.iter("sect"))
    articles = data["articles"]
    source_ids = [source_sect_id(s) for s in sects]
    out_ids = [a["id"] for a in articles]

    if out_ids != source_ids:
        missing = [i for i in source_ids if i not in out_ids]
        extra = [i for i in out_ids if i not in source_ids]
        problems.append(
            f"sections: output {len(out_ids)} vs source {len(source_ids)}; "
            f"missing {missing[:8]}, unexpected {extra[:8]}"
            + ("" if missing or extra else ", same sections in a different order")
        )
    toc = _toc_refs(root)
    if toc:
        for ref in toc:
            if out_ids.count(ref) != 1:
                problems.append(f"contents lists {ref}, which appears {out_ids.count(ref)} times in the output")
    else:
        problems.append("the source has no contents table to check sections against")

    by_id = {a["id"]: a for a in articles}
    for sect in sects:
        article = by_id.get(source_sect_id(sect))
        if article is None:
            continue
        label = article["label"]
        problem = _diff(label, _sect_words(sect), _article_words(article))
        if problem:
            problems.append(problem)
        title = sect.find("title")
        if title is not None:
            problem = _diff(f"{label} title", _words(title), tokens(article["title"]))
            if problem:
                problems.append(problem)

    problems += _check_structure(root, data)
    problems += _check_schedules(root, data)
    problems += _check_footnotes(root, data)
    problems += _check_changes(root, data)

    problems += _check_sequence("section numbers", [a["number"] for a in articles])
    for article in articles:
        nums = [p["number"] for p in article["paragraphs"] if p["number"]]
        has_repeal = any(a["type"] == "repeal" for a in article["amendments"] + [
            am for p in article["paragraphs"] for n in _walk_nodes(p) for am in n.get("amendments", [])
        ])
        problems += _check_sequence(article["label"] + " subsections", nums, repealed_ok=has_repeal)

    problems += check_shape(data)
    notes = data.get("parse_notes", {})
    for warning in notes.get("warnings", []):
        problems.append(f"level builder: {warning}")
    return problems


def _check_structure(root, data) -> list[str]:
    problems = []
    source = []
    parents = {child: parent for parent in root.find("body").iter() for child in parent}
    for kind in ("part", "chapter"):
        for el in root.find("body").iter(kind):
            title = el.find("title")
            paras = title.findall("p") if title is not None else []
            up = parents.get(el)
            parent_id = source_container_id(up) if up is not None and up.tag == "part" else ""
            source.append((source_container_id(el, parent_id or ""), [w for p in paras for w in _words(p)] or (_words(title) if title is not None else [])))
    out = {e["id"]: e for e in data["structure"] if e["id"]}
    for ident, words in source:
        entry = out.get(ident)
        if entry is None:
            problems.append(f"structure: {ident} missing from the output")
            continue
        got = tokens(f"{entry['type']} {entry['number']} {entry['title']}")
        if got != words:
            problems.append(f"structure: {ident} heading differs: source {' '.join(words)!r} vs output {' '.join(got)!r}")
    placed = [s for e in data["structure"] for s in e["sections"]]
    if sorted(placed) != sorted(a["id"] for a in data["articles"]):
        problems.append("structure: the sections placed in parts and chapters are not the output's sections")
    return problems


def _schedule_words(schedule):
    words = []
    for child in schedule:
        if child.tag in ("p", "sectionreference"):
            words += _words(child)
        elif child.tag == "table":
            for cell in child.iter("td"):
                words += _words(cell)
        elif child.tag == "part":
            title = child.find("title")
            words += [w for p in (title.findall("p") if title is not None else []) for w in _words(p)]
            words += _schedule_words(child)
    return words


def _check_schedules(root, data) -> list[str]:
    problems = []
    schedules = list(root.iter("schedule"))
    if len(schedules) != len(data["annexes"]):
        return [f"schedules: output {len(data['annexes'])} vs source {len(schedules)}"]
    for schedule, annex in zip(schedules, data["annexes"]):
        if schedule.get("id") != annex["id"]:
            problems.append(f"schedules: {annex['id']} where the source has {schedule.get('id')}")
            continue
        title = schedule.find("title")
        heading = [w for p in (title.findall("p") if title is not None else []) for w in _words(p)]
        got = tokens(f"{annex['label']} {annex['title']}")
        if heading and got != heading:
            problems.append(f"{annex['label']} heading differs: source {' '.join(heading)!r} vs output {' '.join(got)!r}")
        out = []
        for part in annex["parts"]:
            out += tokens(part["title"] or "")
            for item in part["items"]:
                out += _node_words(item)
            out += tokens(part.get("trailing_text", ""))
        problem = _diff(annex["label"], _schedule_words(schedule), out)
        if problem:
            problems.append(problem)
    return problems


def _check_footnotes(root, data) -> list[str]:
    source = []
    for scope in (root.find("body"), root.find("backmatter")):
        if scope is None:
            continue
        for fn in _iter(scope):
            if fn.tag != "fn":
                continue
            marker = "".join(fn.find("marker").itertext()).strip() if fn.find("marker") is not None else ""
            text = " ".join(_raw(p) for p in fn.findall("p")).strip()
            if marker and text.startswith(marker):
                text = text[len(marker):]
            source.append(tokens(text))
    out = [tokens(f["text"]) for f in data["footnotes"]]
    if source != out:
        return [f"footnotes: source has {len(source)}, output {len(out)}, or their words differ"]
    return []


def _check_changes(root, data) -> list[str]:
    source = set()
    for scope in list(root.iter("sect")) + list(root.iter("schedule")):
        for el in _iter(scope):
            if not isinstance(el.tag, str) and (el.text or "").startswith("change"):
                m = re.search(r'id="(\d+)"', el.text)
                if m:
                    source.add(m.group(1))
    amendments = _all_amendments(data)
    found = {a["ref"] for a in amendments}
    problems = []
    marker_types = {}
    for scope in list(root.iter("sect")) + list(root.iter("schedule")):
        for el in _iter(scope):
            if not isinstance(el.tag, str) and (el.text or "").startswith("change"):
                m = re.search(r'id="(\d+)"[^?]*type="(\w+)"', el.text) or re.search(r'type="(\w+)"[^?]*id="(\d+)"', el.text)
                if m:
                    ident, kind = (m.group(1), m.group(2)) if m.group(1).isdigit() else (m.group(2), m.group(1))
                    marker_types[ident] = {"subs": "substitution"}.get(kind, kind)
    disagree = set()
    for a in amendments:
        from_note = note_type(a["note"])
        want = from_note or marker_types.get(a["ref"])
        if want and a["type"] != want:
            problems.append(f"amendments: change {a['ref']} is typed {a['type']!r} but its note says {a['note'][:40]!r}")
        if from_note and marker_types.get(a["ref"]) not in (None, from_note):
            disagree.add(a["ref"])
    recorded = (data.get("parse_notes", {}).get("amendment_type_disagreements") or {}).get("count", 0)
    if recorded != len(disagree):
        problems.append(
            f"amendments: {len(disagree)} change types disagree with their notes but parse_notes counts {recorded}"
        )
    if source - found:
        problems.append(f"amendments: change ids in the source with no Amendment in the output: {sorted(source - found)[:8]}")
    unresolved = sorted({a["ref"] for a in amendments if not a["note"]})
    if unresolved:
        problems.append(f"amendments: no f-note text for change ids {unresolved[:8]}")
    return problems


def _check_graphics(root, data, slug, pdf_text) -> list[str]:
    """Pictures are counted, and a picture of text served from the PDF must be declared AND found."""
    from sources.ie import source_defects
    from sources.ie.export import graphics_of
    from sources.ie.sicheck import plain

    problems = []
    notes = data["parse_notes"]
    if notes.get("graphics") != graphics_of(root, slug):
        problems.append(f"graphics: parse_notes.graphics {notes.get('graphics')} is not the source's own count")
    declared = source_defects.defects_of(slug, "image_text_from_pdf")
    hrefs = {g.get("href") for g in root.iter("graphic")}
    for d in declared:
        if d["href"] not in hrefs:
            problems.append(f"source_defects: {d['href']} is declared for {slug} but the XML has no such picture")
    if [(r["rule"], r["was"], r["now"]) for r in notes.get("source_repairs", [])] != [
        ("image_text_from_pdf", d["was"], d["now"]) for d in declared
    ]:
        problems.append("repairs: the source repairs recorded in parse_notes are not the ones declared in sources.ie.source_defects")
    if declared:
        if not pdf_text:
            problems.append(f"pdf: no PDF beside {slug} to check the picture text filled from it")
        else:
            body = plain(pdf_text)
            for d in declared:
                if plain(d["text"]) not in body:
                    problems.append(f"pdf: the text declared for {d['href']} ({d['text'][:40]!r}) is not in the PDF")
    return problems


def check_ie_document(source_path, data, pdf_text=None, notes=None) -> list[str]:
    """Problems found in a parsed Irish document; empty means the gate passed.

    `notes`, if given, collects differences that are tolerated but worth keeping (an S.I.'s HTML
    and PDF disagreeing by a few characters)."""
    path = Path(source_path)
    if path.suffix == ".xml":
        from sources.ie import source_defects
        from sources.ie.export import graphics_of
        from sources.ie.sihtml import pdf_text_for

        slug = f"act-{data['document']['year']}-{data['document']['number']}"
        _FILLS.clear()
        _FILLS.update(source_defects.image_fills(slug))
        root = xmlact.load(path)
        problems = check_act(root, data)
        pdf = pdf_text_for(path, pdf_text)
        problems += _check_graphics(root, data, slug, pdf)
        registry_slug = slug if ".enacted." in path.name else f"{slug}@revised"
        problems += source_defects.check_act_stray_gt(root, registry_slug, pdf)
        problems += source_defects.check_documented_text(slug, path.read_text(encoding="utf-8"), pdf)
        return problems
    from sources.ie.sicheck import check_si

    return check_si(path, data, pdf_text, notes)
