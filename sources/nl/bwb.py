"""Walker for BWB toestand XML (Basis Wettenbestand, wetten.overheid.nl) -> the shared schema.

Element names below were read off real toestanden (Wft, Wwft, BGfo, Bpr,
Uitvoeringsregeling Wft), not assumed:

    toestand > wetgeving > intitule, citeertitel, (wet-besluit | regeling), meta-data
    wet-besluit  > aanhef, wettekst, wetsluiting, bijlage*
    regeling     > aanhef, regeling-tekst, regeling-sluiting, bijlage*      (ministeriële regeling)
    wettekst/regeling-tekst > titeldeel | hoofdstuk | afdeling | paragraaf | sub-paragraaf | artikel
    artikel      > kop(label, nr, titel?), (lid | al | lijst | table)*
    lid          > lidnr, (al | lijst | table | plaatje)*
    lijst > li > li.nr?, (al | lijst | table | plaatje)*       (li.nr absent in `ongemarkeerd` lists)
    bijlage      > kop, (al | lijst | table | tussenkop | divisie | plaatje)*

`meta-data` blocks (publication references, juriconnect `jci` links) carry no
statutory text and are skipped wherever they occur. Inline elements are
flattened to their text: nadruk, intref, extref, redactie, sup, inf. A footnote
(`noot`) leaves a "[noot N]" marker in the text and is served separately.

Mapping to the shared schema:

    artikel -> Article (type "artikel" | "vervallen" | "nog_niet_in_werking")
    lid     -> Paragraph(number = lidnr);  an article with no lid: one unnumbered
               Paragraph per `al`, a following `lijst` attaching to it
    li      -> Point(key = printed marker without trailing "."/")"), nested to any depth
    bijlage -> Annex(type "bijlage"); each `divisie` an AnnexPart; every block of an
               annex (al, list item, tussenkop, table) an ordered Point so reading order survives
    hoofdstuk/afdeling/... -> `structure` outline (document order, referencing article ids)

Text order inside a lid/li is: lead `al`s joined by a space (text), the list
items (points), `al`s between two lists as unnumbered points, and the `al`s
after the last list (trailing_text). Whitespace (incl. non-breaking spaces) is
collapsed to single spaces.

Anything not listed raises NotImplementedError naming the tag and the nearest
structural ancestor: a quiet skip would drop statutory text while counts still
reconcile.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import asdict

from common.schema import Amendment, Annex, AnnexPart, Article, Paragraph, Point
from sources.nl import labels

SKIP = {"meta-data"}
INLINE = {"nadruk", "intref", "extref", "redactie", "sup", "inf"}
STRUCTURE = {"titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf"}
HEADING_LABEL = {"titeldeel": "Titeldeel", "hoofdstuk": "Hoofdstuk", "afdeling": "Afdeling",
                 "paragraaf": "§", "sub-paragraaf": "§"}
EFFECT_TYPES = {"nieuw": "addition", "wijziging": "substitution", "vervallen": "repeal"}
STATUS_TYPES = {"vervallen": "vervallen", "nogniet": "nog_niet_in_werking"}
_WS = re.compile(r"\s+")


def norm(text):
    return _WS.sub(" ", text or "").strip()


def load(path):
    return ET.parse(path).getroot()


def point_key(raw):
    """'a.' -> 'a', 'e)' -> 'e', '1°.' -> '1°', '–' stays."""
    key = norm(raw)
    if key in labels.DASHES:
        return key
    return key.strip("()").rstrip(".)").strip()


class Walker:
    def __init__(self, root):
        self.root = root
        self.parent = {c: p for p in root.iter() for c in p}
        self.graphics = []
        self.footnotes = []
        self._taken = set()

    # -- helpers ---------------------------------------------------------
    def where(self, el):
        """Nearest ancestor-or-self that says where in the instrument we are."""
        while el is not None:
            variable = el.get("bwb-ng-variabel-deel")
            if variable:
                return variable
            if el.tag in ("artikel", "bijlage", *STRUCTURE):
                nr = el.findtext("kop/nr")
                if nr:
                    return f"{el.tag} {norm(nr)}"
            el = self.parent.get(el)
        return "document root"

    def refuse(self, el, inside):
        raise NotImplementedError(f"unhandled <{el.tag}> inside <{inside.tag}> near {self.where(inside)}")

    def unique(self, base):
        candidate, n = base, 1
        while candidate in self._taken:
            n += 1
            candidate = f"{base}-dup{n}"
        self._taken.add(candidate)
        return candidate

    def text(self, el):
        """Flatten inline content; footnotes become markers."""
        return norm(self._raw(el))

    def _raw(self, el):
        """Unstripped: a space may sit inside an inline element, and must survive."""
        parts = [el.text or ""]
        for child in el:
            if child.tag in SKIP:
                pass
            elif child.tag == "noot":
                nr = norm(child.findtext("noot.nr"))
                body = norm(" ".join(self.text(a) for a in child.findall("noot.al")))
                self.footnotes.append({"id": f"noot-{len(self.footnotes) + 1}", "number": nr, "text": body})
                parts.append(f" [noot {nr}]")
            elif child.tag in INLINE:
                parts.append(self._raw(child))
            else:
                self.refuse(child, el)
            parts.append(child.tail or "")
        return "".join(parts)

    def heading(self, kop):
        """Title text of a kop: titel then subtitel."""
        if kop is None:
            return ""
        return " ".join(t for t in (self.text(c) for c in kop if c.tag in ("titel", "subtitel")) if t)

    # -- tables / graphics -------------------------------------------------
    def table_text(self, table):
        rows = []
        for el in table:
            if el.tag == "title":
                rows.append(self.text(el))
            elif el.tag == "tgroup":
                for part in el:
                    if part.tag == "colspec":
                        continue
                    if part.tag not in ("thead", "tbody"):
                        self.refuse(part, el)
                    for row in part:
                        if row.tag != "row":
                            self.refuse(row, part)
                        cells = []
                        for entry in row:
                            if entry.tag != "entry":
                                self.refuse(entry, row)
                            cells.append(" ".join(t for t in (self._block_text(c, entry) for c in entry) if t))
                        rows.append(" | ".join(cells))
            elif el.tag not in SKIP:
                self.refuse(el, table)
        return "\n".join(r for r in rows if r)

    def _block_text(self, el, parent):
        if el.tag == "al":
            return self.text(el)
        if el.tag in SKIP:
            return ""
        self.refuse(el, parent)

    def graphic(self, plaatje, owner):
        for ill in plaatje.iter("illustratie"):
            self.graphics.append({"name": ill.get("naam", ""), "near": self.where(owner)})

    # -- flows: al / lijst / table ------------------------------------------
    def flow(self, el, id_base, label, depth, skip):
        """(text, points, trailing_text) of a lid / li."""
        lead, pending, points = [], [], []
        opened = False

        def flush():
            for al in pending:
                points.append(Point(id="", key="", text=al, label=""))
            pending.clear()

        for child in el:
            tag = child.tag
            if tag in SKIP or tag in skip:
                continue
            if tag in ("al", "tussenkop"):
                (pending if opened else lead).append(self.text(child))
            elif tag == "lijst":
                flush()
                opened = True
                points.extend(self.list_points(child, id_base, label, depth, len(points)))
            elif tag == "table":
                flush()
                opened = True
                points.append(Point(id="", key="", text=self.table_text(child), label=""))
            elif tag == "plaatje":
                self.graphic(child, el)
            else:
                self.refuse(child, el)
        trailing = " ".join(pending)
        self.finish_points(points, id_base, label, depth)
        return " ".join(lead), points, trailing

    def list_points(self, lijst, id_base, label, depth, offset):
        out = []
        for li in lijst:
            if li.tag in SKIP:
                continue
            if li.tag != "li":
                self.refuse(li, lijst)
            nr = li.find("li.nr")
            key = point_key(nr.text if nr is not None else "")
            text, subs, trailing = self.flow(li, "", "", depth + 1, {"li.nr"})
            out.append(Point(id="", key=key, text=text, sub_points=subs, trailing_text=trailing, label=""))
        return out

    def finish_points(self, points, id_base, label, depth):
        """Assign ids and labels top-down once siblings are known."""
        keys = [p.key for p in points]
        for position, point in enumerate(points, 1):
            unique = point.key and keys.count(point.key) == 1
            point.id = f"{id_base}/{point.key}" if unique else f"{id_base}/{point.key or 'i'}{position}"
            point.label = labels.point_label(label, point.key, depth, position)
            self._relabel(point, depth)

    def _relabel(self, point, depth):
        if point.sub_points:
            self.finish_points(point.sub_points, point.id, point.label, depth + 1)

    # -- articles -------------------------------------------------------------
    def article(self, el):
        number = norm(el.findtext("kop/nr"))
        if not number:
            raise NotImplementedError(f"<artikel> without a number near {self.where(el)}")
        art_id = self.unique(f"artikel-{number}")
        label = labels.article_label(number)
        paragraphs = []
        current = None
        for child in el:
            tag = child.tag
            if tag in SKIP or tag == "kop":
                continue
            if tag == "lid":
                lidnr = norm(child.findtext("lidnr"))
                if not lidnr:
                    raise NotImplementedError(f"<lid> without lidnr near {self.where(child)}")
                lid_id = self.unique(f"{art_id}/lid-{lidnr}")
                lid_label = labels.lid_label(label, lidnr)
                text, points, trailing = self.flow(child, lid_id, lid_label, 0, {"lidnr"})
                paragraphs.append(Paragraph(id=lid_id, number=lidnr, text=text, points=points,
                                            trailing_text=trailing, label=lid_label, ordinal=len(paragraphs) + 1))
                current = None
            elif tag in ("al", "tussenkop"):
                current = self._loose(paragraphs, art_id, label)
                current.text = self.text(child)
            elif tag in ("lijst", "table", "plaatje"):
                if tag == "plaatje":
                    self.graphic(child, el)
                    continue
                if current is None:
                    current = self._loose(paragraphs, art_id, label)
                if tag == "lijst":
                    current.points.extend(self.list_points(child, "", "", 0, 0))
                else:
                    current.points.append(Point(id="", key="", text=self.table_text(child), label=""))
            else:
                self.refuse(child, el)
        for p in paragraphs:
            if not p.number:
                self.finish_points(p.points, p.id, p.label, 0)
        status = STATUS_TYPES.get(el.get("status", ""), "artikel")
        amendments = []
        if el.get("effect") in EFFECT_TYPES and el.get("bron"):
            amendments.append(Amendment(type=EFFECT_TYPES[el.get("effect")], ref=el.get("bron"),
                                        note=f"BWB effect '{el.get('effect')}', in werking {el.get('inwerking', '')}".strip()))
        return Article(type=status, number=number, id=art_id, title=self.heading(el.find("kop")),
                       paragraphs=paragraphs, label=label, amendments=amendments, in_force_from=(
                           el.get("inwerking", "") if status == "nog_niet_in_werking" else ""))

    def _loose(self, paragraphs, art_id, label):
        ordinal = len(paragraphs) + 1
        p = Paragraph(id=self.unique(f"{art_id}/p{ordinal}"), number="", text="", label=label, ordinal=ordinal)
        paragraphs.append(p)
        return p

    # -- structure ---------------------------------------------------------------
    def structure(self, container, articles, nodes):
        for child in container:
            tag = child.tag
            if tag in SKIP or tag == "kop":
                continue
            if tag == "artikel":
                art = self.article(child)
                art.ordinal = len(articles) + 1
                articles.append(art)
                nodes.append({"article": art.id})
            elif tag in STRUCTURE:
                kop = child.find("kop")
                nr = norm(kop.findtext("nr")) if kop is not None else ""
                label = " ".join(x for x in (HEADING_LABEL[tag], nr) if x)
                node = {"id": self.unique(f"{tag}-{nr or len(self._taken)}"), "type": tag, "number": nr,
                        "label": label, "title": self.heading(kop),
                        "status": STATUS_TYPES.get(child.get("status", ""), "goed"),
                        "in_force_from": child.get("inwerking", "") if child.get("status") == "nogniet" else "",
                        "children": []}
                self.structure(child, articles, node["children"])
                nodes.append(node)
            else:
                self.refuse(child, container)

    # -- annexes -------------------------------------------------------------------
    def annex(self, el, index):
        kop = el.find("kop")
        nr = norm(kop.findtext("nr")) if kop is not None else ""
        number = nr or str(index)
        ann_id = self.unique(f"bijlage-{index}")
        label = f"bijlage {number}"
        parts = []
        state = {"n": 0}

        def new_part(title, part_label):
            part = AnnexPart(title=title or None, label=part_label)
            part._id = f"{ann_id}/d{len(parts) + 1}"  # type: ignore[attr-defined]
            parts.append(part)
            return part

        def block(part, text):
            state["n"] += 1
            part.items.append(Point(id=f"{part._id}/b{state['n']}", key="", text=text, label=part.label))  # type: ignore[attr-defined]

        def walk(container, part, part_label):
            for child in container:
                tag = child.tag
                if tag in SKIP or tag == "kop":
                    continue
                if tag in ("al", "tussenkop"):
                    block(part, self.text(child))
                elif tag == "table":
                    block(part, self.table_text(child))
                elif tag == "plaatje":
                    self.graphic(child, container)
                elif tag == "lijst":
                    for point in self.list_points(child, "", "", 0, 0):
                        state["n"] += 1
                        point.id = f"{part._id}/b{state['n']}"  # type: ignore[attr-defined]
                        point.label = labels.point_label(part_label, point.key, 0, state["n"])
                        self._relabel(point, 0)
                        part.items.append(point)
                elif tag == "divisie":
                    dkop = child.find("kop")
                    dnr = norm(dkop.findtext("nr")) if dkop is not None else ""
                    dtitle = self.heading(dkop)
                    dlabel = f"{label}, divisie {dnr}" if dnr else f"{label}, divisie"
                    sub = new_part(dtitle, dlabel)
                    walk(child, sub, dlabel)
                    part = new_part(None, part_label)  # prose after a nested divisie continues the parent
                else:
                    self.refuse(child, container)

        walk(el, new_part(None, label), label)
        parts = [p for p in parts if p.items or p.title]
        return Annex(type="bijlage", roman=None, number=number, id=ann_id, title=self.heading(kop),
                     parts=parts, label=label), {"status": STATUS_TYPES.get(el.get("status", ""), "goed"), "printed_number": nr}

    def plain(self, el):
        """All text of `el` in order, meta-data skipped, no element policing (preamble, signatures)."""
        parts = [el.text or ""]
        for child in el:
            if child.tag not in SKIP:
                parts.append(self.plain(child) if child.tag in INLINE else f" {self.plain(child)} ")
            parts.append(child.tail or "")
        return norm("".join(parts))

    def block_text(self, el):
        """Preamble / closing: one block per paragraph-like element, separated by blank lines."""
        blocks = []

        def collect(e):
            for c in e:
                if c.tag in SKIP:
                    continue
                if c.tag in ("wij", "wie", "al", "considerans.al", "slotformulering", "ondertekening", "gegeven", "uitgifte") or not len(c):
                    blocks.append(self.plain(c))
                else:
                    collect(c)

        collect(el)
        return "\n\n".join(b for b in blocks if b)


def parse(root):
    """-> dict with the parsed instrument (see export.py for the document block)."""
    w = Walker(root)
    wetgeving = root.find("wetgeving")
    if wetgeving is None:
        raise NotImplementedError("toestand without <wetgeving>")
    body = None
    sections = {"intitule": "", "aanhef": "", "closing": ""}
    articles, structure, annexes = [], [], []
    statuses = []
    for child in wetgeving:
        if child.tag in SKIP or child.tag == "citeertitel":
            continue
        if child.tag == "intitule":
            sections["intitule"] = w.text(child)
        elif child.tag in ("wet-besluit", "regeling"):
            body = child
        else:
            w.refuse(child, wetgeving)
    if body is None:
        raise NotImplementedError("wetgeving without <wet-besluit> or <regeling>")
    for child in body:
        tag = child.tag
        if tag in SKIP:
            continue
        if tag == "aanhef":
            sections["aanhef"] = w.block_text(child)
        elif tag in ("wettekst", "regeling-tekst"):
            w.structure(child, articles, structure)
        elif tag in ("wetsluiting", "regeling-sluiting"):
            sections["closing"] = w.block_text(child)
        elif tag == "bijlage":
            annex, extra = w.annex(child, len(annexes) + 1)
            annexes.append(annex)
            statuses.append(extra)
        else:
            w.refuse(child, body)
    return {
        "intitule": sections["intitule"],
        "preliminary": sections["aanhef"],
        "closing": sections["closing"],
        "structure": structure,
        "articles": [asdict(a) for a in articles],
        "annexes": [dict(asdict(a), **s) for a, s in zip(annexes, statuses)],
        "footnotes": w.footnotes,
        "graphics_omitted": w.graphics,
    }
