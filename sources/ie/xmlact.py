"""Walker for Irish Acts: eISB "as enacted" XML and the Law Reform Commission's
revised (consolidated) XML. Both use the same legislation.dtd.

Shape: <act><frontmatter/><body> part > chapter > sect </body><backmatter> schedule </backmatter></act>.
A <sect id="SEC25"> holds <number>, <title> and a flat run of <p>; subsections and
paragraphs are not elements, their markers are the first characters of the text, so
sources.ie.levels recovers them. The LRC's revised text brackets amended wording with
processing instructions <?change id="..." type="addition|subs|repeal" mark="start|end"?>
(ElementTree discards PIs unless asked, see `load`) and explains each change in an
"f-note" annotation; amendments.py turns those into Amendment records.

Things that must not leak into the text: annotations (<div class="annotations">: amendment,
modification and editorial notes), footnotes (<fn> sits mid-sentence), the processing
instructions themselves, and the section number lead-in "5.\u2014" which is held in `number`.
"""

import re
import xml.etree.ElementTree as ET
from datetime import datetime

from common.schema import Annex, AnnexPart, Article, Point
from sources.ie.amendments import ChangeTracker, build_note_index, parse_pi
from sources.ie.levels import Item, build, nest_schedule_items, schedule_key
from sources.ie.text import strip_stray_gt, tidy

# Typographic elements the DTD declares as empty elements; they stand for one character.
CHARS = {
    "emdash": "\u2014", "odq": "\u201c", "cdq": "\u201d", "osq": "\u2018", "csq": "\u2019",
    "euro": "\u20ac", "bull": "\u2022",
    "afada": "\u00e1", "efada": "\u00e9", "ifada": "\u00ed", "ofada": "\u00f3", "ufada": "\u00fa",
    "Afada": "\u00c1", "Efada": "\u00c9", "Ifada": "\u00cd", "Ofada": "\u00d3", "Ufada": "\u00da",
}
_TRANSPARENT = {"i", "b", "u", "font", "xref", "su", "sup", "sub", "span", "a", "small", "marker"}
_IGNORED = {"hr1"}

_PI_TAG = ET.ProcessingInstruction
_PREFIX_RE = re.compile(r"^\s*{number}\s*\.\s*[\u2014\u2013-]*\s*")


def load(path):
    """Parse an Act's XML, keeping the processing instructions."""
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_pis=True))
    return ET.parse(str(path), parser=parser).getroot()


def updated_to(path):
    """The LRC's "updated to" date from the DTD entity, as ISO text, or None."""
    head = open(path, "rb").read(4096).decode("utf-8", "replace")
    match = re.search(r'<!ENTITY\s+updatedtodate\s+"([^"]*)"', head)
    if not match:
        return None
    raw = match.group(1).strip()
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return raw


class Rendered:
    """A <p>, <title> or similar, rendered to text with its side channels."""

    __slots__ = ("text", "events", "footnotes", "graphics")

    def __init__(self):
        self.graphics = []   # href of each <graphic> met (filled from the PDF or not)
        self.text = ""
        self.events = []     # [(change id, type, mark)] in source order
        self.footnotes = []  # [(marker, text)]


def _render_into(element, out, rendered, fills=None):
    if element.text:
        out.append(element.text)
    for child in element:
        tag = child.tag
        if tag is _PI_TAG:
            event = parse_pi(child.text or "")
            if event:
                rendered.events.append(event)
        elif tag in CHARS:
            out.append(CHARS[tag])
        elif tag == "fn":
            rendered.footnotes.append(_footnote(child))
        elif tag == "graphic":
            href = child.get("href") or ""
            rendered.graphics.append(href)
            if fills and href in fills:
                # a picture of table text, filled from the official PDF (sources.ie.source_defects)
                out.append(f" {fills[href]['text']} ")
        elif tag in _IGNORED or (tag == "div" and "annotations" in (child.get("class") or "")):
            pass
        elif tag in _TRANSPARENT or tag == "p":
            _render_into(child, out, rendered, fills)
            if tag == "p":
                out.append(" ")
        elif tag == "br":
            out.append(" ")
        else:
            nearest = element.get("id") or element.tag
            raise NotImplementedError(f"unhandled element <{tag}> inside <{nearest}>")
        if child.tail:
            out.append(child.tail)


def render(element, fills=None) -> Rendered:
    rendered = Rendered()
    out = []
    _render_into(element, out, rendered, fills)
    rendered.text = strip_stray_gt(tidy("".join(out)))
    return rendered


def _footnote(fn):
    marker = tidy("".join(fn.find("marker").itertext())) if fn.find("marker") is not None else ""
    body = []
    for p in fn.findall("p"):
        body.append(render(p).text)
    text = tidy(" ".join(body))
    if marker and text.startswith(marker):
        text = text[len(marker):].strip()
    return marker, text


def _indent(p):
    """Printed left indent of a <p>: the `li` attribute, or the second number of `class`."""
    raw = p.get("li")
    if raw is None and p.get("class"):
        parts = p.get("class").split()
        raw = parts[1] if len(parts) > 1 else None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def number_of(sect) -> str:
    """The printed section number: <number>, else the id ("SEC109L" -> "109L")."""
    element = sect.find("number")
    raw = tidy("".join(element.itertext())).rstrip(".").strip() if element is not None else ""
    if not raw:
        raw = re.sub(r"^SEC", "", sect.get("id") or "")
    return raw


def title_of(element) -> str:
    title = element.find("title") if element is not None else None
    if title is None:
        return ""
    rendered = render(title)
    return rendered.text


def heading_parts(title_element, drop_pattern):
    """Heading text from a part/chapter/schedule <title>.

    These titles hold the heading twice (as loose text and as <p> children); the <p>
    children are the printed form. The "PART 1" / "SCHEDULE 2" line is the number, not the title.
    """
    if title_element is None:
        return "", ""
    paras = [render(p).text for p in title_element.findall("p")]
    if not paras:
        loose = render(title_element).text
        paras = [loose] if loose else []
    heading = [p for p in paras if p]
    label_line = next((p for p in heading if re.fullmatch(drop_pattern, p, re.IGNORECASE)), "")
    title = " ".join(p for p in heading if p != label_line)
    return label_line, title


class Walker:
    def __init__(self, root, doc_slug):
        self.root = root
        self.slug = doc_slug
        self.notes = build_note_index(root)
        self.changes = ChangeTracker(self.notes)
        self.footnotes = []
        self.structure = []
        self.articles = []
        self.annexes = []
        self.warnings = []
        self.gaps = []
        from sources.ie import source_defects

        self.fills = source_defects.image_fills(doc_slug)

    def _render(self, element):
        return render(element, self.fills)

    # --- sections ---------------------------------------------------------
    def sect(self, sect, parent_ref):
        number = number_of(sect)
        sect_id = sect.get("id") or f"SEC{number}"
        label = f"section {number}"
        title = title_of(sect)

        # Changes in force when the section opens, or marked at section level, cover the whole section.
        article_amendments = list(self.changes.open_amendments())
        items = []
        prefix = re.compile(_PREFIX_RE.pattern.replace("{number}", re.escape(number)))
        first = True
        for child in sect:
            tag = child.tag
            if tag is _PI_TAG:
                article_amendments.extend(self.changes.apply(parse_pi(child.text or "")))
            elif tag == "p":
                rendered = self._render(child)
                amendments = self.changes.cover(rendered.events)
                text = rendered.text
                if first and text:
                    text = prefix.sub("", text, count=1) if prefix.match(text) else text
                if text:
                    first = False
                self._footnotes(sect_id, rendered)
                items.append(Item(text=text, amendments=amendments, indent=_indent(child)))
            elif tag == "table":
                items.extend(self._table_items(child, sect_id))
            elif tag in ("title", "number"):
                rendered = self._render(child)
                article_amendments.extend(self.changes.cover(rendered.events))
                self._footnotes(sect_id, rendered)
            elif tag == "div":
                if "annotations" not in (child.get("class") or ""):
                    raise NotImplementedError(f"unhandled <div class={child.get('class')!r}> inside {sect_id}")
            else:
                raise NotImplementedError(f"unhandled element <{tag}> inside {sect_id}")

        paragraphs, extra, warnings, gaps = build(sect_id, label, items)
        article = Article(
            type="section", number=number, id=sect_id, title=title, paragraphs=paragraphs,
            label=label, amendments=article_amendments + extra,
        )
        self.warnings.extend(warnings)
        self.gaps.extend(gaps)
        article.ordinal = len(self.articles) + 1
        self.articles.append(article)
        parent_ref["sections"].append(sect_id)

    def _footnotes(self, owner_id, rendered):
        for marker, text in rendered.footnotes:
            self.footnotes.append({
                "id": f"{owner_id}-fn{len([f for f in self.footnotes if f['provision'] == owner_id]) + 1}",
                "marker": marker, "text": text, "provision": owner_id,
            })

    def _table_items(self, table, owner_id):
        items = []
        for row in table.iter("tr"):
            cells = []
            amendments = []
            for cell in row.findall("td"):
                rendered = self._render(cell)
                self._footnotes(owner_id, rendered)
                amendments.extend(self.changes.cover(rendered.events))
                cells.append(rendered.text)
            items.append(Item(text=" | ".join(c for c in cells if c), amendments=amendments, plain=True))
        return items

    # --- parts and chapters -----------------------------------------------
    def container(self, element, parent):
        kind = element.tag  # part | chapter
        ident = element.get("id") or ""
        label_line, title = heading_parts(element.find("title"), rf"{kind}\s+\S+")
        number = re.sub(rf"(?i)^{kind}\s+", "", label_line) or re.sub(rf"(?i)^{kind.upper()}", "", ident)
        if not ident and number:
            # eISB's enacted XML for newer Acts (Act 5/2023) carries no ids at all: derive them the way
            # the LRC's own ids read ("PART3", "PART3-CHAP1")
            ident = f"{parent}-CHAP{number}" if kind == "chapter" and parent else f"{kind.upper()}{number}"
        entry = {"type": kind, "id": ident, "number": number, "title": title, "parent": parent, "sections": []}
        self.structure.append(entry)
        for child in element:
            tag = child.tag
            if tag is _PI_TAG:
                self.changes.apply(parse_pi(child.text or ""))
            elif tag == "sect":
                self.sect(child, entry)
            elif tag in ("part", "chapter"):
                self.container(child, ident)
            elif tag == "title":
                rendered = self._render(child)
                self.changes.apply_all(rendered.events)
                self._footnotes(ident, rendered)
            elif tag == "div":
                if "annotations" not in (child.get("class") or ""):
                    raise NotImplementedError(f"unhandled <div class={child.get('class')!r}> inside {ident}")
            else:
                raise NotImplementedError(f"unhandled element <{tag}> inside {ident or kind}")

    def body(self):
        body = self.root.find("body")
        loose = {"type": "body", "id": "", "number": "", "title": "", "parent": "", "sections": []}
        for child in body:
            tag = child.tag
            if tag is _PI_TAG:
                self.changes.apply(parse_pi(child.text or ""))
            elif tag in ("part", "chapter"):
                self.container(child, "")
            elif tag == "sect":
                self.sect(child, loose)
            elif tag == "div":
                if "annotations" not in (child.get("class") or ""):
                    raise NotImplementedError(f"unhandled <div class={child.get('class')!r}> inside body")
            else:
                raise NotImplementedError(f"unhandled element <{tag}> inside body")
        if loose["sections"]:
            self.structure.append(loose)

    # --- schedules --------------------------------------------------------
    def schedules(self):
        for schedule in self.root.iter("schedule"):
            self.schedule(schedule)

    def schedule(self, schedule):
        sched_id = schedule.get("id") or ""
        label_line, title = heading_parts(schedule.find("title"), r"schedule(?:\s+\S+)?")
        match = re.search(r"(?i)schedule\s+(\S+)", label_line)
        number = match.group(1) if match else re.sub(r"^SCHED", "", sched_id)
        printed = f"Schedule {number}" if number else "Schedule"
        counter = [0]
        parts: list[AnnexPart] = []

        def add_items(part, element):
            for child in element:
                tag = child.tag
                if tag is _PI_TAG:
                    self.changes.apply(parse_pi(child.text or ""))
                elif tag == "p" or tag == "sectionreference":
                    rendered = self._render(child)
                    self._footnotes(sched_id, rendered)
                    amendments = self.changes.cover(rendered.events)
                    if rendered.text:
                        part.items.append(self._item(sched_id, part, rendered.text, amendments, counter))
                    else:
                        part.amendments.extend(amendments)
                elif tag == "table":
                    for item in self._table_items(child, sched_id):
                        if item.text:
                            point = self._item(sched_id, part, item.text, item.amendments, counter, plain=True)
                            point.label = f"{part.label}, row {sum(1 for x in part.items if ', row ' in x.label) + 1}"
                            part.items.append(point)
                elif tag in ("title", "part"):
                    pass
                elif tag == "div":
                    if "annotations" not in (child.get("class") or ""):
                        raise NotImplementedError(f"unhandled <div class={child.get('class')!r}> inside {sched_id}")
                else:
                    raise NotImplementedError(f"unhandled element <{tag}> inside {sched_id}")

        current = AnnexPart(title=None, label=printed)
        if schedule.find("title") is not None:
            rendered = self._render(schedule.find("title"))
            current.amendments.extend(self.changes.cover(rendered.events))
            self._footnotes(sched_id, rendered)
        parts.append(current)
        add_items(current, schedule)
        for part in schedule.findall("part"):
            line, part_title = heading_parts(part.find("title"), r"part\s+\S+")
            label = f"{printed}, {line.title()}" if line else printed
            node = AnnexPart(title=" ".join(x for x in (line, part_title) if x) or None, label=label)
            if part.find("title") is not None:
                rendered = self._render(part.find("title"))
                node.amendments.extend(self.changes.cover(rendered.events))
                self._footnotes(sched_id, rendered)
            add_items(node, part)
            parts.append(node)
        parts = [p for i, p in enumerate(parts) if i > 0 or p.items or p.amendments or p.trailing_text]
        numbering = [0]
        for part in parts:
            part.items = nest_schedule_items(part.items, sched_id, part.label, numbering)
        if not parts:
            parts = [AnnexPart(title=None, label=printed)]
        self.annexes.append(Annex(
            type="schedule", roman=None, number=number, id=sched_id, title=title, parts=parts, label=printed,
        ))

    def _item(self, sched_id, part, text, amendments, counter, plain=False):
        counter[0] += 1
        key = ""
        if not plain:
            key = schedule_key(text)
        label = f"{part.label}, paragraph {key}" if key else part.label
        return Point(id=f"{sched_id}-i{counter[0]}", key=key, text=text, label=label, amendments=list(amendments))


def front_text(root):
    """The long title, date and enacting words: the <p> run after the last actnumber."""
    front = root.find("frontmatter")
    if front is None:
        return ""
    children = list(front)
    last = max((i for i, c in enumerate(children) if c.tag == "actnumber"), default=-1)
    paras = [render(c).text for c in children[last + 1:] if c.tag == "p"]
    return " ".join(p for p in paras if p)


def parse(root, slug):
    walker = Walker(root, slug)
    walker.body()
    walker.schedules()
    return walker
