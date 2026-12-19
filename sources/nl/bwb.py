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
from collections import Counter
from dataclasses import asdict, dataclass, field

from common.schema import Amendment, Annex, AnnexPart, Article, Paragraph, Point
from sources.nl import labels

SKIP = {"meta-data"}
INLINE = {"nadruk", "intref", "extref", "redactie", "sup", "inf"}
STRUCTURE = {"titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf"}
HEADING_LABEL = {"titeldeel": "Titeldeel", "hoofdstuk": "Hoofdstuk", "afdeling": "Afdeling",
                 "paragraaf": "§", "sub-paragraaf": "§"}
EFFECT_TYPES = {"nieuw": "addition", "wijziging": "amendment", "vervallen": "repeal"}
STATUS_TYPES = {"vervallen": "vervallen", "nogniet": "nog_niet_in_werking"}
_WS = re.compile(r"\s+")
_CAPTION = re.compile(r"Tabel\s+(\d+[a-z]?)\b", re.I)
_VARIABLE_NUMBER = re.compile(r"(?:Bijlage|Divisie)_?([^/]*)$")
_TITLE_NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\.?\s")  # "3.1. Persoonlijk" -> "3.1"
_ENTRY = re.compile(r"^(?:artikel\s+)?\d+[a-z]*:[a-z0-9]+(?:\.[a-z0-9]+)*(?=$|[\s,;.])", re.I)  # "5:88a", "2:3.0a, eerste lid"


# Dutch-only fields live in subclasses so the shared schema (and every other
# jurisdiction's output) is unchanged.
@dataclass
class NlPoint(Point):
    # "table" for a table, "alinea" for an unnumbered text block between lists, "entry" for an item of a
    # bijlage that is only a citation of an article (Wft bijlagen 2 and 3), else ""
    type: str = ""
    status: str = ""  # "vervallen" when the whole item is an editorial "vervallen" note (BWB `redactie`)
    alias: str = ""  # the label this item shares with an earlier sibling the source numbers identically


@dataclass
class NlParagraph(Paragraph):
    status: str = ""  # "vervallen" when the whole lid is an editorial "vervallen" note
    alias: str = ""  # the plain label of a lid whose number the source prints twice (the umbrella of both)


@dataclass
class NlArticle(Article):
    subtitle: str = ""
    notes: list = field(default_factory=list)  # BWB editorial remarks (`opmerkingen-inhoud`), served verbatim


@dataclass
class NlAnnex(Annex):
    subtitle: str = ""
    notes: list = field(default_factory=list)


@dataclass
class NlAnnexPart(AnnexPart):
    uid: str = ""  # stable within the annex ("d3"); `parents` are the uids of the enclosing divisies
    parents: list = field(default_factory=list)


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
        self._twins = None
        self.annex_label = ""  # set while inside a bijlage: footnote numbers restart in each
        self.remarks = self._collect_remarks()
        self.document_notes = self.remarks.pop(root.find("wetgeving"), [])

    def _collect_remarks(self):
        """BWB's own editorial remarks (`meta-data > brondata > opmerkingen-inhoud`: "bevat overgangsrecht",
        "abusievelijk ...", "voorheen art. ..."), by the element they belong to. Each is served, never dropped;
        one that sits on an element this walker does not know how to serve fails loudly."""
        out = {}
        for meta in self.root.iter("meta-data"):
            found = [norm(" ".join(o.itertext())) for o in meta.iter("opmerkingen-inhoud")]
            if not found:
                continue
            owner = self.parent.get(meta)
            if owner is None or owner.tag not in ("artikel", "bijlage", "wetgeving", *STRUCTURE):
                raise NotImplementedError(
                    f"BWB remark on <{getattr(owner, 'tag', '?')}> near {self.where(owner) if owner is not None else 'root'}: "
                    f"{found[0][:60]!r}")
            out.setdefault(owner, []).extend(found)
        return out

    @staticmethod
    def repealed_leaf(el):
        """True for a lid / li whose whole text is one editorial `redactie` saying it has lapsed
        ("vervallen door verlettering;", "Vervallen.", "Door vernummering vervallen."): kept, never dropped, and
        marked `status` "vervallen" so it does not read as an operative item."""
        body = [c for c in el if c.tag not in SKIP and c.tag not in ("li.nr", "lidnr")]
        if len(body) != 1 or body[0].tag != "al":
            return False
        al = body[0]
        reds = [c for c in al if c.tag == "redactie"]
        if len(reds) != 1 or len(al) != 1 or (al.text or "").strip():
            return False
        return "vervallen" in norm("".join(reds[0].itertext())).lower() and norm(reds[0].tail or "") in ("", ".", ";", ",")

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
                self.footnotes.append({"id": f"noot-{len(self.footnotes) + 1}", "number": nr, "text": body,
                                       "label": f"noot {nr}" + (f", {self.annex_label}" if self.annex_label else "")})
                parts.append(f" [noot {nr}]")
            elif child.tag in INLINE:
                parts.append(self._raw(child))
            else:
                self.refuse(child, el)
            parts.append(child.tail or "")
        return "".join(parts)

    def heading(self, kop):
        """Title text of a kop (`titel`); the `subtitel` is `subheading`, kept apart."""
        if kop is None:
            return ""
        return " ".join(t for t in (self.text(c) for c in kop if c.tag == "titel") if t)

    def subheading(self, kop):
        if kop is None:
            return ""
        return " ".join(t for t in (self.text(c) for c in kop if c.tag == "subtitel") if t)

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
    @staticmethod
    def term_of(al):
        """The term a definition paragraph leads with: `<al><nadruk>aanbieden:</nadruk> degene ...`
        (colon inside or just after the emphasis). Used for the citation label only; no glossary is built."""
        if not len(al) or al[0].tag != "nadruk" or (al.text or "").strip():
            return ""
        term = norm("".join(al[0].itertext()))
        if term.endswith(":"):
            return term[:-1].rstrip()
        return term if norm(al[0].tail).startswith(":") else ""

    @staticmethod
    def bare_term(li):
        """A keyless list item whose first paragraph is one emphasised word group with no colon and no other text,
        followed by a list: Wft 3a:77 "afwikkelingsinstrument" (a, b, c, d)."""
        al = next((c for c in li if c.tag == "al"), None)
        return (al is not None and len(al) == 1 and al[0].tag == "nadruk" and not (al.text or "").strip()
                and not norm(al[0].tail) and any(c.tag == "lijst" for c in li))

    @staticmethod
    def caption_number(table):
        title = table.find("title")
        found = _CAPTION.match(norm("".join(title.itertext()))) if title is not None else None
        return found.group(1) if found else ""

    def block(self, kind, text="", term="", caption="", **kw):
        fields = dict(id="", key="", text=text, label="", type={"table": "table", "al": "alinea"}.get(kind, ""))
        point = NlPoint(**{**fields, **kw})
        point._kind, point._term, point._caption, point._lead = kind, term, caption, 0  # type: ignore[attr-defined]
        return point

    def flow(self, el, skip, finish=None):
        """(text, points, trailing_text, lead terms) of a lid / li. `finish` = (id_base, label,
        depth) to number the points now; a li leaves that to its parent, which knows the path."""
        lead, pending, points = [], [], []
        opened = False

        def flush():
            points.extend(self.block("al", text, term) for text, term in pending)
            pending.clear()

        for child in el:
            tag = child.tag
            if tag in SKIP or tag in skip:
                continue
            if tag in ("al", "tussenkop"):
                (pending if opened else lead).append((self.text(child), self.term_of(child) if tag == "al" else ""))
            elif tag == "lijst":
                flush()
                opened = True
                points.extend(self.list_points(child))
            elif tag == "table":
                flush()
                opened = True
                points.append(self.block("table", self.table_text(child), caption=self.caption_number(child)))
            elif tag == "plaatje":
                self.graphic(child, el)
            else:
                self.refuse(child, el)
        trailing = " ".join(text for text, _term in pending)
        if finish:
            self.finish_points(points, *finish, lead_count=len(lead))
        return " ".join(text for text, _term in lead), points, trailing, [term for _t, term in lead]

    def list_points(self, lijst):
        out = []
        for li in lijst:
            if li.tag in SKIP:
                continue
            if li.tag != "li":
                self.refuse(li, lijst)
            nr = li.find("li.nr")
            key = point_key(nr.text if nr is not None else "")
            text, subs, trailing, lead_terms = self.flow(li, {"li.nr"})
            term = next((t for t in lead_terms if t), "")
            if not key and not term and subs and self.bare_term(li):
                term = text  # `<al><nadruk>afwikkelingsinstrument</nadruk></al>` + a list: a definition without its colon
            # a keyless definition item is cited by its term
            point = self.block("li", text, term=term, key=key, sub_points=subs, trailing_text=trailing)
            point._lead = len(lead_terms)
            if self.repealed_leaf(li):
                point.status = "vervallen"
            out.append(point)
        return out

    def label_points(self, points, label, depth, lead_count=0, counters=None):
        """Labels for sibling points. The path is the parent's label, except after an
        unnumbered text block (`al`) that follows a list: what comes after it is cited
        through that block, so two lists of one lid never share labels. Counts that
        have no printed number (dashes, unmarked items, tables, blocks) are positions
        counted within the scope."""
        counters = {} if counters is None else counters
        scope, blocks = label, lead_count
        # Lists separated by an unnumbered text block ("al, lijst, al, lijst") are cited through that block
        # only where their markers would otherwise collide (1:5a: 1°, 2° twice). Where they do not (1:75a:
        # dashes, then a to h) the second list is cited as the lawyer does, by its own marker.
        segment, seen = 0, {}
        for point in points:
            if point._kind == "al":
                segment += 1
            elif point._kind == "li" and point.key and point.key not in labels.DASHES:
                seen.setdefault(point.key, set()).add(segment)
        through_blocks = any(len(segments) > 1 for segments in seen.values())
        for position, point in enumerate(points, 1):
            kind = point._kind

            def count(name):
                counters[scope, name] = counters.get((scope, name), 0) + 1
                return counters[scope, name]

            if kind == "al":
                blocks += 1
                point.label = labels.definition_label(label, point._term) if point._term else labels.alinea_label(label, blocks)
                if through_blocks or point._term:
                    scope = point.label
            elif kind == "table":
                n = count("table")
                point.label = labels.table_label(scope, point._caption or n)
            elif point.key in labels.DASHES:
                point.label = labels.point_label(scope, point.key, depth, count("dash"))
            elif not point.key:
                point.label = labels.definition_label(scope, point._term) if point._term else labels.unmarked_label(scope, count("unmarked"))
            else:
                point.label = labels.point_label(scope, point.key, depth, position)
                repeats = counters.get((scope, "key", point.key), 0) + 1
                counters[scope, "key", point.key] = repeats
                if repeats > 1:  # the source prints this marker twice in one list
                    point.alias = point.label  # the plain citation selects every item that carries the marker
                    point.label = labels.repeated_label(point.label, repeats)

    def finish_points(self, points, id_base, label, depth, lead_count=0, counters=None):
        """Assign ids and labels top-down once siblings are known."""
        keys = [p.key for p in points]
        for position, point in enumerate(points, 1):
            unique = point.key and keys.count(point.key) == 1
            key = "dash" if point.key in labels.DASHES else point.key  # ids stay ASCII where the marker is a dash
            point.id = f"{id_base}/{key}" if unique else f"{id_base}/{key or 'i'}{position}"
        self.label_points(points, label, depth, lead_count, counters)
        for point in points:
            self._relabel(point, depth)

    def _relabel(self, point, depth):
        if point.sub_points:
            self.finish_points(point.sub_points, point.id, point.label, depth + 1, point._lead)

    # -- articles -------------------------------------------------------------
    def twin_owner(self, number):
        """(occurs more than once?, the copy that keeps the plain id and label): when a number
        occurs twice (a repealed article and its re-inserted successor) the one in force does."""
        if self._twins is None:
            self._twins = {}
            for a in self.root.iter("artikel"):
                self._twins.setdefault(norm(a.findtext("kop/nr")), []).append(a)
        copies = self._twins.get(number, [])
        return len(copies) > 1, next((a for a in copies if a.get("status") == "goed"), None)

    def article(self, el):
        number = norm(el.findtext("kop/nr"))
        if not number:
            raise NotImplementedError(f"<artikel> without a number near {self.where(el)}")
        status = STATUS_TYPES.get(el.get("status", ""), "artikel")
        date = el.get("inwerking", "")
        twinned, owner = self.twin_owner(number)
        label = labels.article_label(number)
        if twinned and el is not owner:
            # same number twice: keyed by the toestand's own effective date, not a counter
            art_id = self.unique(f"artikel-{number}@{date or status}")
            label = labels.twin_label(label, status, date)
        else:
            art_id = self.unique(f"artikel-{number}")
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
                seen = sum(1 for p in paragraphs if p.number == lidnr)
                alias = ""
                if seen:  # the source prints this lid number twice
                    alias = lid_label  # the plain citation selects both leden
                    lid_label = labels.repeated_label(lid_label, seen + 1)
                text, points, trailing, _terms = self.flow(child, {"lidnr"}, finish=(lid_id, lid_label, 0))
                paragraphs.append(NlParagraph(id=lid_id, number=lidnr, text=text, points=points,
                                              trailing_text=trailing, label=lid_label, ordinal=len(paragraphs) + 1,
                                              status="vervallen" if self.repealed_leaf(child) else "", alias=alias))
                current = None
            elif tag in ("al", "tussenkop"):
                term = self.term_of(child) if tag == "al" else ""
                if current is not None and current.points and not term and self._closes_list(el, child):
                    # an article with no leden: the words that close a list ("waarbij een dochteronderneming ...
                    # eveneens wordt aangemerkt als ...") are that definition's trailing text, as in a lid
                    current.trailing_text = " ".join(t for t in (current.trailing_text, self.text(child)) if t)
                    continue
                current = self._loose(paragraphs, art_id, label)
                current.text = self.text(child)
                current._term = term  # type: ignore[attr-defined]
            elif tag in ("lijst", "table", "plaatje"):
                if tag == "plaatje":
                    self.graphic(child, el)
                    continue
                if current is None:
                    current = self._loose(paragraphs, art_id, label)
                if tag == "lijst":
                    current.points.extend(self.list_points(child))
                else:
                    current.points.append(self.block("table", self.table_text(child), caption=self.caption_number(child)))
            else:
                self.refuse(child, el)
        # An article with no leden is a run of unnumbered paragraphs. A definition is cited by its
        # term; the others by their place ("tweede alinea") only when there is more than one.
        loose = [p for p in paragraphs if not p.number]
        plain = [p for p in loose if not p._term]  # type: ignore[attr-defined]
        for place, p in enumerate(loose, 1):
            if p._term:  # type: ignore[attr-defined]
                p.label = labels.definition_label(label, p._term)  # type: ignore[attr-defined]
            elif len(plain) > 1:
                p.label = labels.alinea_label(label, place)
            self.finish_points(p.points, p.id, p.label, 0, lead_count=1)
        amendments = []
        if el.get("effect") in EFFECT_TYPES and el.get("bron"):
            amendments.append(Amendment(type=EFFECT_TYPES[el.get("effect")], ref=el.get("bron"),
                                        note=f"BWB effect '{el.get('effect')}', in werking {el.get('inwerking', '')}".strip()))
        kop = el.find("kop")
        return NlArticle(type=status, number=number, id=art_id, title=self.heading(kop), subtitle=self.subheading(kop),
                         notes=list(self.remarks.get(el, [])),
                         paragraphs=paragraphs, label=label, amendments=amendments,
                         in_force_from=date if status == "nog_niet_in_werking" else "",
                         ceases=date if status == "vervallen" else "")

    def _closes_list(self, article, al):
        """Does this `al` (after a list, in an article with no leden) only continue the sentence of that list?
        Yes when the article ends here or the next block opens a definition. Not when a list or any other text
        follows: then it opens a paragraph of its own, cited by place."""
        kids = [c for c in article if c.tag not in SKIP and c.tag != "kop"]
        following = kids[kids.index(al) + 1:]
        return not following or (following[0].tag == "al" and bool(self.term_of(following[0])))

    def _loose(self, paragraphs, art_id, label):
        ordinal = len(paragraphs) + 1
        p = NlParagraph(id=self.unique(f"{art_id}/p{ordinal}"), number="", text="", label=label, ordinal=ordinal)
        p._term = ""  # type: ignore[attr-defined]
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
                        "label": label, "title": self.heading(kop), "subtitle": self.subheading(kop),
                        "status": STATUS_TYPES.get(child.get("status", ""), "goed"),
                        "in_force_from": child.get("inwerking", "") if child.get("status") == "nogniet" else "",
                        "ceases": child.get("inwerking", "") if child.get("status") == "vervallen" else "",
                        "notes": list(self.remarks.get(child, [])),
                        "children": []}
                self.structure(child, articles, node["children"])
                # a live heading with no article beneath it (Wft § 3.3.7.4): the source's own, flagged, not hidden
                node["empty"] = node["status"] == "goed" and not any(True for _ in child.iter("artikel"))
                nodes.append(node)
            else:
                self.refuse(child, container)

    # -- annexes -------------------------------------------------------------------
    @staticmethod
    def derived_number(el):
        """The number BWB's own path gives an element whose kop prints none:
        /Bijlage_2 -> "2", /Divisie_1 -> "1"; a bare /Bijlage or /Divisie -> ""."""
        found = _VARIABLE_NUMBER.search(el.get("bwb-ng-variabel-deel", ""))
        return found.group(1) if found else ""

    def divisie_name(self, child):
        """(printed number, title, is a lead-in wrapper) of a divisie. The number is the printed `nr` of its kop,
        else the number its title begins with ("3.1. Persoonlijk"); never BWB's path counter, which is not printed
        anywhere and disagrees with the numbers the text itself uses. A wrapper is an unnumbered divisie whose title is
        an introductory phrase ("Overtreding van voorschriften, gesteld bij of krachtens artikel:") holding only
        further divisies: it is served, but is not repeated in the label of what it holds."""
        kop = child.find("kop")
        number = norm(kop.findtext("nr")) if kop is not None else ""
        title = self.heading(kop)
        if not number:
            found = _TITLE_NUMBER.match(title + " ")
            number = found.group(1) if found else ""
        content = any(c.tag in ("al", "lijst", "table", "tussenkop", "plaatje") for c in child)
        wrapper = (not number and title.endswith(":") and not content and any(c.tag == "divisie" for c in child))
        return number, title, wrapper

    def annex(self, el, index):
        kop = el.find("kop")
        nr = norm(kop.findtext("nr")) if kop is not None else ""
        number = nr or self.derived_number(el)  # "" for a single unnumbered bijlage (Wwft): label "bijlage"
        ann_id = self.unique(f"bijlage-{index}")
        label = f"bijlage {number}" if number else "bijlage"
        self.annex_label = label
        parts = []
        state = {"n": 0}
        used = {}

        def new_part(title, part_label, parents):
            if title:  # two divisies of one bijlage with the same name stay two citations
                used[part_label] = used.get(part_label, 0) + 1
                if used[part_label] > 1:
                    part_label = labels.repeated_label(part_label, used[part_label])
            part = NlAnnexPart(title=title or None, label=part_label, uid=f"d{len(parts) + 1}", parents=list(parents))
            part._id = f"{ann_id}/{part.uid}"  # type: ignore[attr-defined]
            parts.append(part)
            return part

        def add(part, point):
            state["n"] += 1
            point.id = f"{part._id}/b{state['n']}"  # type: ignore[attr-defined]
            part.items.append(point)
            return point

        def walk(container, part, part_label, base, chain):
            # one set of counters per container: prose after a nested divisie continues its numbering
            cs = {"scope": part_label, "blocks": 0, "tables": 0, "opened": False, "counts": {}, "entries": {}}
            als = [c for c in container if c.tag == "al"]
            # a titled divisie of nothing but article citations (the boete-bijlagen): each is an entry, cited under the heading
            entries = bool(part.title) and bool(als) and sum(
                1 for a in als if _ENTRY.match(norm("".join(a.itertext())))) * 5 >= len(als) * 4
            names = {id(c): self.divisie_name(c) for c in container if c.tag == "divisie"}
            bare = sum(1 for c in container if c.tag == "divisie" and not names[id(c)][0]
                       and (names[id(c)][2] or (not names[id(c)][1] and not self.derived_number(c))))
            seen_bare = 0
            for child in container:
                tag = child.tag
                if tag in SKIP or tag == "kop":
                    continue
                if tag in ("al", "tussenkop"):
                    text = self.text(child)
                    if entries and tag == "al" and _ENTRY.match(text):
                        entry = f"{part_label}, " + ("" if text.lower().startswith("artikel") else "artikel ") + text.rstrip(".")
                        point = self.block("al", text)
                        point.type = "entry"
                        cs["entries"][entry] = cs["entries"].get(entry, 0) + 1
                        point.label = entry
                        if cs["entries"][entry] > 1:  # the source lists this citation twice (Wft 4:39, 4:55)
                            point.alias = entry
                            point.label = labels.repeated_label(entry, cs["entries"][entry])
                        add(part, point)
                        continue
                    cs["blocks"] += 1
                    term = self.term_of(child) if tag == "al" else ""
                    point = self.block("al", text, term)
                    point.label = labels.definition_label(part_label, term) if term else labels.alinea_label(part_label, cs["blocks"])
                    if cs["opened"]:
                        cs["scope"] = point.label
                    add(part, point)
                elif tag == "table":
                    cs["opened"] = True
                    cs["tables"] += 1
                    point = self.block("table", self.table_text(child), caption=self.caption_number(child))
                    point.label = labels.table_label(cs["scope"], point._caption or cs["tables"])
                    add(part, point)
                elif tag == "plaatje":
                    self.graphic(child, container)
                elif tag == "lijst":
                    cs["opened"] = True
                    points = self.list_points(child)
                    for point in points:
                        add(part, point)
                    self.label_points(points, cs["scope"], 0, 0, cs["counts"])
                    for point in points:
                        self._relabel(point, 0)
                elif tag == "divisie":
                    dnr, dtitle, wrapper = names[id(child)]
                    dkop = child.find("kop")
                    derived = "" if (dnr or dtitle) else self.derived_number(child)
                    children_base = base
                    if dnr or derived:
                        dlabel = f"{base}, divisie {dnr or derived}"
                        children_base = dlabel
                    elif dtitle and not wrapper:
                        dlabel = f"{base}, {dtitle.rstrip(':').strip()}"
                        children_base = dlabel
                    else:
                        seen_bare += 1
                        # a divisie without a number or name is not a level a citation names: what it holds hangs
                        # from `base`, only its own text is "…, divisie"
                        dlabel = f"{part_label}, divisie" if bare == 1 else f"{part_label}, divisie (positie {seen_bare})"
                    subtitle = self.subheading(dkop)
                    sub = new_part(self.heading(dkop) + (f"\n{subtitle}" if subtitle else ""), dlabel, chain)
                    walk(child, sub, sub.label, children_base if sub.label == dlabel else sub.label, chain + [sub.uid])
                    part = new_part(None, part_label, chain)  # prose after a nested divisie continues the parent
                else:
                    self.refuse(child, container)

        walk(el, new_part(None, label, []), label, label, [])
        parts = [p for p in parts if p.items or p.title]
        title, subtitle = self.heading(kop), self.subheading(kop)
        self.annex_label = ""
        return NlAnnex(type="bijlage", roman=None, number=number, id=ann_id, title=title,
                       subtitle=subtitle, parts=parts, label=label, notes=list(self.remarks.get(el, []))), {
            "status": STATUS_TYPES.get(el.get("status", ""), "goed"), "printed_number": nr}

    def plain(self, el):
        """All text of `el` in order, meta-data skipped, no element policing (preamble, signatures)."""
        parts = [el.text or ""]
        for child in el:
            if child.tag not in SKIP:
                if child.tag in INLINE:
                    parts.append(self.plain(child))
                else:  # a block starts and ends a word, except before the punctuation that follows it
                    after = "" if (child.tail or "").lstrip()[:1] in (",", ".", ";", ":") else " "
                    parts.append(f" {self.plain(child)}{after}")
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
    pending = {}
    for el in root.iter("artikel"):
        if el.get("status") == "nogniet":
            key = (el.get("bron", ""), el.get("inwerking", ""))
            pending[key] = pending.get(key, 0) + 1
    return {
        "notes": list(w.document_notes),
        "pending_amendments": [{"bron": b, "in_force_from": d, "articles": n} for (b, d), n in sorted(pending.items())],
        "intitule": sections["intitule"],
        "preliminary": sections["aanhef"],
        "closing": sections["closing"],
        "structure": structure,
        "articles": [asdict(a) for a in articles],
        "annexes": [dict(asdict(a), **s) for a, s in zip(annexes, statuses)],
        "footnotes": w.footnotes,
        "graphics_omitted": w.graphics,
    }
