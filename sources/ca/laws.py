"""Walker for Justice Canada consolidated Acts and regulations (LIMS XML).

Input is one <Statute> or <Regulation> document from
justicecanada/laws-lois-xml. Output is the shared schema: each <Section> is an
`Article` (label "section 5"), each <Subsection> and each <Definition> a
`Paragraph`, each nested <Paragraph>/<Subparagraph>/<Clause>/<Subclause> a
`Point`, each <Schedule> an `Annex`.

Element names below <Paragraph> were confirmed against real files, not the
repository README (which has typos): Paragraph > Subparagraph > Clause >
Subclause, in that order, and nothing deeper.

Anything this walker does not know raises NotImplementedError naming the tag
and the nearest id-bearing ancestor, so a new document shape is a loud failure
and never a silent drop.
"""

import re
import xml.etree.ElementTree as ET

from common.schema import Amendment, Annex
from sources.ca.definitions import inline_terms, is_repealed_text
from sources.ca.schema import CaAnnexPart, CaArticle, CaDefinition, CaParagraph, CaPoint

LIMS = "{http://justice.gc.ca/lims}"

# Elements that appear inside running text.
INLINE = {
    "XRefExternal", "XRefInternal", "DefinedTermEn", "DefinedTermFr", "DefinitionRef",
    "DefinitionEnOnly", "Language", "Emphasis", "Repealed", "FootnoteRef",
}
FORMULA = {
    "FormulaGroup", "Formula", "FormulaText", "FormulaConnector", "FormulaDefinition",
    "FormulaTerm", "FormulaParagraph",
}
# A level of the legal hierarchy that can nest inside a section (point-level).
_ITEM_HEADER = re.compile(r"(?i)\s*(item|items|no\.?|item no\.?)\s*")
POINT_LEVELS = ("Paragraph", "Subparagraph", "Clause", "Subclause")
_NEXT_LEVEL = {"Paragraph": "Subparagraph", "Subparagraph": "Clause", "Clause": "Subclause", "Subclause": None}

_WS = re.compile(r"\s+")
_SLUG = re.compile(r"[^A-Za-z0-9.]+")


def load(path):
    return ET.parse(path).getroot()


def _ws(text):
    return _WS.sub(" ", text).strip()


def slug(text):
    return _SLUG.sub("-", text).strip("-").lower()


class Parser:
    def __init__(self, root):
        self.root = root
        self.pit = root.get(LIMS + "pit-date") or ""
        self.parents = {child: parent for parent in root.iter() for child in parent}
        self.used = set()
        self.definition_labels = {}  # definition label -> times issued
        self.row_labels = set()  # labels given to schedule table rows (kept unique within the document)
        self.definitions = []
        self.sites = []  # (Text element, node) for inline definitions: "In this Act, X means ..."
        self.consumed = set()  # Text elements whose term is carried by a following <Definition>
        self.in_body = False

    # ---- low-level helpers -------------------------------------------------

    def fail(self, element, why):
        node, near = element, ""
        while node is not None:
            near = node.get(LIMS + "id") or node.get("id") or ""
            if near:
                break
            node = self.parents.get(node)
        raise NotImplementedError(f"{why}: <{element.tag}> (nearest id {near or 'none'})")

    def flat(self, element, allowed=INLINE, skip=()):
        """Whitespace-collapsed text of `element`; every nested tag must be a known inline one.
        A child tag in `skip` is left out (its tail stays)."""
        parts = []

        def walk(node, top):
            if node.text:
                parts.append(node.text)
            for child in node:
                if child.tag not in allowed:
                    self.fail(child, f"unhandled inline element inside <{node.tag}>")
                if child.tag not in skip:
                    if child.tag == "Repealed" and parts and not parts[-1][-1:].isspace():
                        parts.append(" ")  # "<DefinedTermEn>x</DefinedTermEn><Repealed>" must not glue
                    walk(child, False)
                if child.tail:
                    parts.append(child.tail)

        walk(element, True)
        return _ws("".join(parts))

    def formula(self, element):
        """Formula text: the formula's own pieces (terms, connectors, Text) are separated by a space,
        inline markup inside a piece (a cross-reference followed by a comma) is not."""
        for node in element.iter():
            if node is not element and node.tag not in FORMULA and node.tag not in INLINE and node.tag not in ("Text", "Label"):
                self.fail(node, "unhandled element inside <FormulaGroup>")
        pieces = []

        def walk(node):
            if all(c.tag in INLINE for c in node):
                pieces.append("".join(node.itertext()))
                return
            pieces.append(node.text or "")
            for child in node:
                walk(child)
                pieces.append(child.tail or "")

        walk(element)
        return _ws(" ".join(pieces))

    def child(self, element, tag):
        return next((c for c in element if c.tag == tag), None)

    def label(self, element, marker_ok=False):
        """The element's label, without a footnote marker. Only a Section keeps its marker (`footnote`);
        a marker anywhere else fails loudly rather than being dropped."""
        node = self.child(element, "Label")
        if node is None:
            return ""
        if node.find("FootnoteRef") is not None and not marker_ok:
            self.fail(node.find("FootnoteRef"), "footnote marker inside a <Label> other than a section's")
        return self.flat(node, skip=("FootnoteRef",))

    def footnote_marker(self, element):
        """(marker, idref) of a <FootnoteRef> inside the element's <Label>, else ("", "")."""
        node = self.child(element, "Label")
        ref = node.find("FootnoteRef") if node is not None else None
        return (self.flat(ref), ref.get("idref") or "") if ref is not None else ("", "")

    @staticmethod
    def key(label):
        found = re.fullmatch(r"\(\s*(.+?)\s*\)", label)
        return found.group(1) if found else label

    def note_title(self, element):
        node = self.child(element, "MarginalNote")
        return self.flat(node) if node is not None else ""

    def uid(self, base):
        candidate, n = base, 1
        while candidate in self.used:
            n += 1
            candidate = f"{base}-dup{n}"
        self.used.add(candidate)
        return candidate

    def status(self, element):
        """(status, in_force_from) from the element's own markers."""
        start = element.get(LIMS + "inforce-start-date") or ""
        if start and self.pit and start > self.pit:
            return "not_in_force", start
        if element.get("in-force") == "no":
            return "not_in_force", ""
        texts = [c for c in element if c.tag == "Text"]
        if texts and is_repealed_text(texts[0]):
            return "repealed", ""
        return "", ""

    def amendments(self, element):
        out = []
        for note in element:
            if note.tag != "HistoricalNote":
                continue
            for sub in note:
                if sub.tag != "HistoricalNoteSubItem":
                    self.fail(sub, "unhandled element inside <HistoricalNote>")
                kind = "original" if sub.get("type") == "original" else "amendment"
                ref = sub.get(LIMS + "enactId") or sub.get(LIMS + "id") or ""
                out.append(Amendment(type=kind, ref=ref, note=self.flat(sub)))
        return out

    def site(self, text_element, node):
        """Remember a Body <Text> that defines a term inline (outside a <Definition> element)."""
        if self.in_body and inline_terms(text_element):
            self.sites.append((text_element, node))

    @staticmethod
    def add_text(node, text):
        """Further <Text> in one node: before its sub-items it extends the lead, after them it trails."""
        if not text:
            return
        if getattr(node, "points", None) or getattr(node, "sub_points", None):
            node.trailing_text = _ws(f"{node.trailing_text} {text}")
        else:
            node.text = _ws(f"{node.text} {text}")

    def continued(self, element):
        """<ContinuedSectionSubsection> and kin wrap one or more <Text> children."""
        parts = []
        for c in element:
            if c.tag != "Text":
                self.fail(c, f"unhandled child of <{element.tag}>")
            parts.append(self.flat(c))
        return _ws(" ".join(parts))

    @staticmethod
    def place_continued(node, points, element, child, text):
        """A <Continued...> closes the node's text. When more list items follow it in the source it
        interrupts the list ("together with", "if the aggregate value of"): it is recorded where it was
        printed, after the item above it (`interstitial`), never in the single `trailing_text` slot."""
        siblings = list(element)
        later = siblings[siblings.index(child) + 1:]
        if points and any(c.tag in POINT_LEVELS or c.tag == "List" for c in later):
            node.interstitial.append({"after": points[-1].id, "text": text})
        else:
            node.trailing_text = _ws(f"{node.trailing_text} {text}")

    def term_texts(self, definition):
        return [c for c in definition if c.tag == "Text"]

    # ---- points (any depth, also used for schedule content) ----------------

    def point(self, element, parent_label, parent_id, quoted=False):
        tag = element.tag
        lab = self.label(element)
        key = self.key(lab)
        quoted = quoted or tag in ("SectionPiece", "AmendedText")
        in_quote = "[quoted text]" in parent_label
        if tag == "Definition":
            term = self.defined_terms(element)
            key = ""
            lab_cite = f"{parent_label}, definition of “{term[0]}”" if term else f"{parent_label}, definition"
            base = f"{parent_id}-def-{slug(term[0])}" if term else f"{parent_id}-def"
            # two definitions of one term under one provision (a live one and a repealed twin, SOR/2001-317
            # s. 1(2) "cash") would share a citation: the later one is "(2)"
            seen = self.definition_labels.get(lab_cite, 0) + 1
            self.definition_labels[lab_cite] = seen
            if seen > 1:
                lab_cite = f"{lab_cite} ({seen})"
        elif tag in ("SectionPiece", "AmendedText"):
            # one marker per quoted block: a block nested in another is cited as its parent is
            lab_cite = parent_label if in_quote else f"{parent_label} [quoted text]"
            base, key = f"{parent_id}-quoted", ""
        elif tag in ("Section", "Subsection", "Item", "Provision") or tag in POINT_LEVELS:
            if not lab:
                lab_cite, base = parent_label, f"{parent_id}-p"
            elif lab.startswith("("):
                # "section 54(1) [quoted text]" then ", (1.1)": the marker is not run into the number
                lab_cite = f"{parent_label}, ({key})" if parent_label.endswith("[quoted text]") else f"{parent_label}({key})"
            else:
                lab_cite = f"{parent_label}, {'section' if tag == 'Section' else 'item'} {lab}"
            if lab:
                base = f"{parent_id}-{slug(key)}"
        elif tag == "Heading":
            lab_cite, base = f"{parent_label} {self.heading_text(element)}".strip(), f"{parent_id}-heading"
            key = ""
        else:
            self.fail(element, "unhandled node inside a schedule or quoted text")
        status, since = self.status(element)
        node = CaPoint(
            id=self.uid(base), key=key, text="", label=lab_cite,
            title=self.note_title(element) if tag != "Heading" else "", status=status, quoted=quoted,
        )
        if tag == "Heading":
            node.text = self.heading_text(element)
        node.amendments = self.amendments(element)
        self.fill_children(element, node, lab_cite, quoted)
        return node

    def fill_children(self, element, node, cite, quoted):
        for child in element:
            tag = child.tag
            if tag in ("Label", "MarginalNote", "HistoricalNote", "TitleText"):
                continue
            if tag == "Text":
                self.add_text(node, self.flat(child))
                if element.tag != "Definition" and not quoted:
                    self.site(child, node)
            elif tag.startswith("Continued"):
                self.place_continued(node, node.sub_points, element, child, self.continued(child))
            elif tag in FORMULA:
                node.trailing_text = _ws(f"{node.trailing_text} {self.formula(child)}")
            elif tag == "Footnote":
                node.trailing_text = _ws(f"{node.trailing_text} {self.footnote(child)}")
            elif tag in ("Subsection", "Paragraph", "Subparagraph", "Clause", "Subclause", "Section",
                         "Definition", "SectionPiece", "AmendedText", "Heading", "Item", "Provision"):
                node.sub_points.append(self.point(child, cite, node.id, quoted))
            elif tag == "List":
                for item in child:
                    if item.tag != "Item":
                        self.fail(item, "unhandled element inside <List>")
                    node.sub_points.append(self.point(item, cite, node.id, quoted))
            else:
                self.fail(child, f"unhandled child of <{element.tag}>")

    def footnote(self, element):
        parts = []
        for child in element:
            if child.tag in ("Label", "Text"):
                parts.append(self.flat(child))
            else:
                self.fail(child, "unhandled element inside <Footnote>")
        return _ws(" ".join(parts))

    def heading_text(self, element):
        parts = []
        for child in element:
            if child.tag in ("Label", "TitleText"):
                parts.append(self.flat(child))
            elif child.tag != "HistoricalNote":
                self.fail(child, "unhandled element inside <Heading>")
        return _ws(" ".join(parts))

    # ---- definitions -------------------------------------------------------

    def defined_terms_in(self, text):
        terms = []
        for node in text.iter("DefinedTermEn"):
            value = self.flat(node)
            if value and value not in terms:
                terms.append(value)
        return terms

    def defined_terms(self, definition):
        terms = []
        for text in self.term_texts(definition):
            terms += [t for t in self.defined_terms_in(text) if t not in terms]
        return terms

    def definition_text(self, paragraph):
        parts = [paragraph.text]

        def points(owner, items):
            between = {}
            for i in owner.interstitial:
                between.setdefault(i["after"], []).append(i["text"])
            for p in items:
                parts.append(f"({p.key}) {p.text}" if p.key else p.text)
                points(p, p.sub_points)
                if p.trailing_text:
                    parts.append(p.trailing_text)
                parts.extend(between.get(p.id, []))

        points(paragraph, paragraph.points)
        if paragraph.trailing_text:
            parts.append(paragraph.trailing_text)
        return _ws(" ".join(x for x in parts if x))

    # ---- articles ----------------------------------------------------------

    def paragraph_from_point(self, point, number, ordinal, label):
        return CaParagraph(
            id=point.id, number=number, text=point.text, points=point.sub_points,
            trailing_text=point.trailing_text, label=label, amendments=point.amendments,
            ordinal=ordinal, title=point.title, status=point.status, interstitial=point.interstitial,
        )

    def article(self, section, ordinal):
        num = self.label(section, marker_ok=True)
        marker, marker_ref = self.footnote_marker(section)
        status, since = self.status(section)
        aid = self.uid(f"section-{slug(num)}")
        cite = f"section {num}"
        art = CaArticle(
            type="section", number=num, id=aid, title=self.note_title(section), label=cite,
            ordinal=ordinal, in_force_from=since, status=status, footnote_marker=marker, footnote_ref=marker_ref,
        )
        art.amendments = self.amendments(section)
        paras = art.paragraphs
        cur = None

        def new_lead():
            p = CaParagraph(id=self.uid(f"{aid}-text"), number="", text="", label=cite, ordinal=len(paras) + 1)
            p.status = status  # the lead of a repealed / not-in-force section is as repealed / not in force as it
            paras.append(p)
            return p

        for child in section:
            tag = child.tag
            if tag in ("Label", "MarginalNote", "HistoricalNote"):
                continue
            if tag == "Text":
                text = self.flat(child)
                if cur is not None and cur.id.startswith(f"{aid}-text") and not cur.points:
                    self.add_text(cur, text)
                else:
                    cur = new_lead()
                    cur.text = text
                self.site(child, cur)
            elif tag == "Subsection":
                self.subsection(child, art, paras)
                cur = None
            elif tag == "Definition":
                self.definition_into(child, cite, aid, paras)
                cur = None
            elif tag == "Paragraph":
                if cur is None:
                    cur = new_lead()
                cur.points.append(self.point(child, cite, cur.id))
            elif tag.startswith("Continued"):
                target = cur or (paras[-1] if paras else None)
                if target is None:
                    target = cur = new_lead()
                self.place_continued(target, target.points, section, child, self.continued(child))
            elif tag in FORMULA:
                if cur is None:
                    cur = new_lead()
                self.attach_formula(cur, self.formula(child))
            elif tag == "AmendedText":
                if cur is None:
                    cur = new_lead()
                cur.points.append(self.point(child, cite, cur.id, quoted=True))
            elif tag == "Footnote":
                art.trailing_text = _ws(f"{art.trailing_text} {self.footnote(child)}")
            else:
                self.fail(child, "unhandled child of <Section>")
        for n, p in enumerate(paras, 1):
            p.ordinal = n
        return art

    @staticmethod
    def attach_formula(node, text):
        if node.points:
            node.trailing_text = _ws(f"{node.trailing_text} {text}")
        else:
            node.text = _ws(f"{node.text} {text}")

    def subsection(self, element, art, paras):
        lab = self.label(element)
        key = self.key(lab)
        status, _since = self.status(element)
        p = CaParagraph(
            id=self.uid(f"{art.id}-{slug(key)}"), number=key, text="", label=f"{art.label}({key})",
            title=self.note_title(element), status=status,
        )
        p.amendments = self.amendments(element)
        paras.append(p)
        cur = p

        def lead():
            q = CaParagraph(id=self.uid(f"{p.id}-text"), number="", text="", label=p.label, status=p.status)
            paras.append(q)
            return q

        for child in element:
            tag = child.tag
            if tag in ("Label", "MarginalNote", "HistoricalNote"):
                continue
            if tag == "Text":
                text = self.flat(child)
                if cur is None:
                    cur = lead()
                    cur.text = text
                else:
                    self.add_text(cur, text)
                self.site(child, cur)
            elif tag == "Paragraph":
                cur = cur or lead()
                cur.points.append(self.point(child, p.label, cur.id))
            elif tag == "Definition":
                self.definition_into(child, p.label, p.id, paras)
                cur = None
            elif tag.startswith("Continued"):
                target = cur or paras[-1]
                self.place_continued(target, target.points, element, child, self.continued(child))
            elif tag in FORMULA:
                self.attach_formula(cur or paras[-1], self.formula(child))
            elif tag == "AmendedText":
                cur = cur or lead()
                cur.points.append(self.point(child, p.label, cur.id, quoted=True))
            else:
                self.fail(child, "unhandled child of <Subsection>")

    def definition_into(self, element, parent_label, parent_id, paras):
        terms = self.defined_terms(element)
        lead = ""
        if not terms:
            # "In this Part, <term> includes a contravention of" + a <Definition> holding
            # only the lettered list: the term sits in the <Text> just before it.
            parent = self.parents.get(element)
            before = [c for c in parent[: list(parent).index(element)] if c.tag == "Text"] if parent is not None else []
            if before:
                lead = self.flat(before[-1])
                terms = self.defined_terms_in(before[-1])
                if terms:
                    self.consumed.add(before[-1])
        point = self.point(element, parent_label, parent_id)
        para = self.paragraph_from_point(point, "", len(paras) + 1, point.label)
        paras.append(para)
        if terms:
            text = _ws(f"{lead} {self.definition_text(para)}")
            self.definitions.append(CaDefinition(term=terms[0], aliases=terms[1:], text=text, citation_id=para.id,
                                                 status=para.status if para.status == "repealed" else ""))
        return para

    # ---- body --------------------------------------------------------------

    collect_definitions = True

    def finish_sites(self):
        for text_element, node in self.sites:
            if text_element in self.consumed:
                continue
            terms = inline_terms(text_element)
            para = node if hasattr(node, "points") else CaParagraph(
                id=node.id, number="", text=node.text, points=node.sub_points, trailing_text=node.trailing_text,
                interstitial=node.interstitial)
            self.definitions.append(
                CaDefinition(term=terms[0], aliases=terms[1:], text=self.definition_text(para), citation_id=node.id,
                             status="repealed" if is_repealed_text(text_element) else "")
            )

    def parse_body(self):
        self.in_body = True
        body = self.root.find("Body")
        articles, headings = [], []
        if body is None:
            return articles, headings
        for child in body:
            if child.tag == "Section":
                articles.append(self.article(child, len(articles) + 1))
            elif child.tag == "Heading":
                headings.append(self.heading(child, len(headings) + 1, len(articles)))
            else:
                self.fail(child, "unhandled child of <Body>")
        # `before` was recorded as a count of articles; make it the following article's id.
        for h in headings:
            index = h.pop("_before")
            h["before"] = articles[index].id if index < len(articles) else ""
        self.finish_sites()
        self.in_body = False
        return articles, headings

    def heading(self, element, ordinal, before_index):
        status, since = self.status(element)
        return {
            "id": self.uid(f"heading-{ordinal}"),
            "level": int(element.get("level") or 0),
            "label": self.label(element),
            "title": self.flat(self.child(element, "TitleText")) if self.child(element, "TitleText") is not None else "",
            "status": status,
            "amendments": [vars(a) for a in self.amendments(element)],
            "_before": before_index,
        }

    # ---- schedules ---------------------------------------------------------

    def annexes(self):
        out = []
        for n, sch in enumerate((c for c in self.root if c.tag == "Schedule"), 1):
            out.append(self.annex(sch, n))
        return out

    def annex(self, sch, ordinal):
        head = self.child(sch, "ScheduleFormHeading")
        lab = self.label(head) if head is not None else ""
        title_node = self.child(head, "TitleText") if head is not None else None
        title = self.flat(title_node) if title_node is not None else ""
        origin = self.child(head, "OriginatingRef") if head is not None else None
        if head is not None:
            for c in head:
                if c.tag not in ("Label", "TitleText", "OriginatingRef"):
                    self.fail(c, "unhandled element inside <ScheduleFormHeading>")
        number = re.sub(r"^schedule\b\s*", "", lab, flags=re.I).strip()
        ident = number or sch.get("id") or str(ordinal)
        aid = self.uid(f"schedule-{slug(ident)}")
        cite = f"Schedule {number}" if number else (_ws(lab.title()) if lab else (title or f"Schedule {ordinal}"))
        annex = Annex(type="schedule", roman=None, number=number, id=aid, title=title, label=cite)
        parts = [CaAnnexPart(title=None, label=cite)]
        if origin is not None:
            parts[0].trailing_text = self.flat(origin)
        counter = {"row": 0}
        cur = parts[0]

        def new_part(heading_title):
            part = CaAnnexPart(title=heading_title, label=f"{cite}, {heading_title}" if heading_title else cite)
            parts.append(part)
            return part

        for child in sch:
            tag = child.tag
            if tag == "ScheduleFormHeading":
                continue
            if tag == "Heading":
                cur = new_part(self.heading_text(child))
                cur.amendments.extend(self.amendments(child))
            elif tag == "List":
                for item in child:
                    if item.tag != "Item":
                        self.fail(item, "unhandled element inside <List>")
                    cur.items.append(self.point(item, self.part_cite(cite, cur), aid))
            elif tag == "Provision":
                cur.items.append(self.point(child, self.part_cite(cite, cur), aid))
            elif tag == "TableGroup":
                self.table(child, cur, cite, aid, counter)
            elif tag == "HistoricalNote":
                continue  # read once, below, with amendments(sch)
            elif tag == "Repealed":
                cur.trailing_text = _ws(f"{cur.trailing_text} {self.flat(child)}")
            elif tag in ("BillPiece", "RegulationPiece"):
                for related in child:
                    if related.tag != "RelatedOrNotInForce":
                        self.fail(related, f"unhandled child of <{tag}>")
                    cur = self.related(related, parts, cite, aid)
            else:
                self.fail(child, "unhandled child of <Schedule>")
        parts[0].amendments.extend(self.amendments(sch))
        annex.parts = parts
        return annex

    @staticmethod
    def part_cite(cite, part):
        """What a schedule item's label is built on: the schedule, plus its part when the schedule has headed
        parts ("Schedule 1, PART B"), because item numbers restart in each part. Only the part's own number
        ("PART B"), not the long title printed after it."""
        if not part.title:
            return cite
        short = re.match(r"(?i:part|division|subdivision|chapter|form)\s+\S+", part.title)
        return f"{cite}, {short.group(0) if short else part.title}"

    def related(self, element, parts, cite, aid):
        heading = self.child(element, "Heading")
        title = self.heading_text(heading) if heading is not None else ""
        part = CaAnnexPart(title=title, label=f"{cite}, {title}" if title else cite)
        parts.append(part)
        for child in element:
            if child.tag == "Heading":
                continue
            if child.tag == "Section":
                part.items.append(self.point(child, cite, aid))
            else:
                self.fail(child, "unhandled child of <RelatedOrNotInForce>")
        return part

    def table(self, group, part, cite, aid, counter):
        """One <TableGroup>: the flattened " | " row items (search/validate) and `part.tables`
        (row/column structure, spans). A <Caption> precedes the <table> it names and a <Footnote> follows
        the one it annotates, both inside the same <TableGroup>: they belong to that table's record (and
        are served from there once), never to the part's trailing_text or to a neighbouring table."""
        pending_caption = ""
        mine = []  # this group's tables
        for child in group:
            if child.tag == "table":
                structured = {"id": self.uid(f"{aid}-table-{len(part.tables) + 1}"), "caption": pending_caption,
                              "title": "", "footnotes": [], "header_rows": [], "rows": [], "spans": [],
                              "header_row_ids": [], "row_ids": []}
                pending_caption = ""
                for sub in child:
                    if sub.tag == "title":
                        structured["title"] = self.flat(sub)
                    elif sub.tag == "tgroup":
                        columns = [c.get("colname") for c in sub if c.tag == "colspec"]
                        for section in sub:
                            if section.tag == "colspec":
                                continue
                            if section.tag not in ("thead", "tbody"):
                                self.fail(section, "unhandled element inside <tgroup>")
                            kind = "header" if section.tag == "thead" else "body"
                            for row in section:
                                if row.tag != "row":
                                    self.fail(row, f"unhandled element inside <{section.tag}>")
                                counter["row"] += 1
                                cells = []
                                rows = structured["header_rows" if kind == "header" else "rows"]
                                for entry in row:
                                    if entry.tag != "entry":
                                        self.fail(entry, "unhandled element inside <row>")
                                    span = self.span(entry, columns, kind, len(rows), len(cells))
                                    if span:
                                        structured["spans"].append(span)
                                    cells.append(self.flat(entry))
                                n = counter["row"]
                                item = CaPoint(id=self.uid(f"{aid}-row-{n}"), key="", text=" | ".join(cells),
                                               label=self.row_label(part, cite, structured, kind, cells, n,
                                                                    len(rows)))
                                part.items.append(item)
                                rows.append(cells)
                                structured["header_row_ids" if kind == "header" else "row_ids"].append(item.id)
                    else:
                        self.fail(sub, "unhandled element inside <table>")
                part.tables.append(structured)
                mine.append(structured)
            elif child.tag == "Caption":
                pending_caption = _ws(f"{pending_caption} {self.flat(child)}")
            elif child.tag == "Footnote":
                if not mine:
                    self.fail(child, "<Footnote> before any <table> in a <TableGroup>")
                mine[-1]["footnotes"].append(self.footnote(child))
            else:
                self.fail(child, "unhandled child of <TableGroup>")
        if pending_caption:
            self.fail(group, "<Caption> with no <table> after it in a <TableGroup>")

    def row_label(self, part, cite, table, kind, cells, n, row):
        """A table row's citation: the schedule, the table's caption ("PART 2") and the row's own printed
        item number, "Schedule, PART 2, item 10"; "header row k" for a header row. The id keeps the position
        across the schedule (`-row-n`). A table with no item column ("Name of Bank | Head Office") has
        nothing printed to cite by, so its rows fall back to "table row n" (n counted across the schedule,
        unchanged). A label already used by an earlier row (a repeated item, or two tables without a caption)
        gets ", table k" / ", row n" so that no two rows share one."""
        prefix = f"{cite}, {table['caption']}" if table["caption"] else cite
        item_column = bool(table["header_rows"]) and _ITEM_HEADER.fullmatch(table["header_rows"][-1][0] or "")
        if kind == "header":
            label = f"{prefix}, header row {row + 1}"
        elif item_column and cells and cells[0].strip():
            label = f"{prefix}, item {cells[0].strip()}"
        else:
            label = f"{prefix}, table row {n}"
        if label in self.row_labels:
            label = f"{label} (table {len(part.tables) + 1}, row {n})"
        self.row_labels.add(label)
        return label

    def span(self, entry, columns, kind, row, col):
        """The span record of an <entry> that spans columns (namest/nameend) or rows (morerows), else None."""
        start, end, more = entry.get("namest"), entry.get("nameend"), entry.get("morerows")
        if not (start or end or more):
            return None
        out = {"section": kind, "row": row, "col": col, "colspan": 1, "rowspan": int(more or 0) + 1}
        if start and end:
            if start in columns and end in columns:
                out["colspan"] = columns.index(end) - columns.index(start) + 1
            else:
                out["namest"], out["nameend"] = start, end  # column names the colspecs do not resolve
        return out

    # ---- preliminary text and metadata --------------------------------------

    def preliminary(self):
        out = []

        def provision(element, kind):
            parts = []
            for c in element:
                if c.tag in ("MarginalNote", "Text"):
                    parts.append(self.flat(c))
                elif c.tag == "Footnote":
                    parts.append(self.footnote(c))
                elif c.tag == "HistoricalNote":
                    parts.append("; ".join(a.note for a in self.amendments(element)))
                else:
                    self.fail(c, f"unhandled child of <{element.tag}>")
            out.append({"type": kind, "text": _ws(" ".join(p for p in parts if p))})

        for container in (self.root.find("Introduction"), self.root.find("Order")):
            if container is None:
                continue
            for block in container:
                if block.tag == "Preamble":
                    for p in block:
                        provision(p, "preamble")
                elif block.tag in ("Enacts", "Provision"):
                    kind = "enacts" if block.tag == "Enacts" else "order"
                    if block.tag == "Provision":
                        provision(block, kind)
                    else:
                        for p in block:
                            if p.tag == "Provision":
                                provision(p, kind)
                            elif p.tag == "HistoricalNote":
                                out.append({"type": "enacts-note", "text": self.flat(p)})
                            else:
                                self.fail(p, "unhandled child of <Enacts>")
                else:
                    self.fail(block, f"unhandled child of <{container.tag}>")
        return out

    def metadata(self):
        root = self.root
        ident = root.find("Identification")
        get = lambda tag: self.flat(ident.find(tag)) if ident is not None and ident.find(tag) is not None else ""  # noqa: E731
        short, long_title = get("ShortTitle"), get("LongTitle")
        meta = {
            "type": "act" if root.tag == "Statute" else "regulation",
            "title": short or long_title,
            "short_title": short,
            "long_title": long_title,
            "language": "en",
            "pit_date": self.pit,
            "current_date": root.get(LIMS + "current-date") or "",
            "last_amended": root.get(LIMS + "lastAmendedDate") or "",
            "in_force_start": root.get(LIMS + "inforce-start-date") or "",
            "in_force": root.get("in-force") or "",
            "regulation_type": root.get("regulation-type") or "",
        }
        if root.tag == "Statute":
            chap = ident.find("Chapter") if ident is not None else None
            number = chap.find("ConsolidatedNumber") if chap is not None else None
            meta["consolidated_number"] = self.flat(number) if number is not None else ""
        else:
            meta["instrument_number"] = get("InstrumentNumber")
            enabling = ident.find("EnablingAuthority") if ident is not None else None
            meta["enabling_authority"] = (
                [{"title": self.flat(x), "link": x.get("link") or ""} for x in enabling.iter("XRefExternal")]
                if enabling is not None else []
            )
        note = ident.find("ReaderNote") if ident is not None else None
        meta["reader_note"] = _ws(" ".join(note.itertext())) if note is not None else ""
        meta["recent_amendments"] = [
            {
                "citation": self.flat(a.find("AmendmentCitation")),
                "date": self.flat(a.find("AmendmentDate")),
                "link": a.find("AmendmentCitation").get("link") or "",
            }
            for a in self.root.iter("Amendment")
            if a.find("AmendmentCitation") is not None
        ]
        return meta

    def parse(self):
        articles, headings = self.parse_body()
        annexes = self.annexes()
        return {
            "metadata": self.metadata(),
            "preliminary": self.preliminary(),
            "headings": headings,
            "articles": articles,
            "annexes": annexes,
            "definitions": self.definitions,
        }
