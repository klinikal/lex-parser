"""Dutch adapter: cached BWB (wetten.overheid.nl) output -> flat provisions.

Reads only, shaped like the Swedish adapter, and for the same reasons:

`define` is absent. The Wft and its Besluiten define terms ("In deze wet wordt
verstaan onder: ..."), but BWB marks a defined term up with the same italic
element used for emphasis, so a glossary here would be guessed.

document_id is the BWBR id ("BWBR0020368"); a point-in-time toestand is its own
document, "BWBR0020368@2025-01-01", and documents() lists the current text only.

Every unit carries `region` (intitule | aanhef | body | annex | footnote |
closing), which sources/nl/invariants.py::check_nl_document uses to compare each
region of the source with what is served. Units of a repealed or not-yet-in-force
article carry `status` (and `in_force_from`): check it before quoting as current law.

Every unit also carries `kind` (heading | text | table | entry | continuation | footnote);
`notes` (BWB's own editorial remarks, on every unit of the article they belong to) and
`caveats` (ours) when there are any; and a `url` that is a dated juriconnect link to its
article. `resolve` accepts a citation however it is typed (sources/nl/labels.py::fold) and
maps it to the label the parser emitted. `warnings(document_id)` and `describe_units` say
what a reader must know before treating the text as current: the consolidation date, how
many articles are repealed or not yet in force, and whether a returned provision is law in
force (`validate` returns `in_force`).
"""

import json
from functools import lru_cache

from common.paths import OUTPUT_DIR
from gateway.schema import place, provision
from sources.nl import labels
from sources.nl.resolve import UnresolvableReference
from sources.nl.resolve import resolve as nl_resolve

NAME = "nl"
LAYERS = ("legislation",)  # what every document of this source is (gateway/README.md, "Layers")
CAPABILITIES = frozenset({"get", "search", "validate", "ingest"})
# Dutch compounds ("cryptoactivadienstverlener") are one word: a search term also matches words that begin with it
# (gateway/verbs.py::search reads this), and a defined term equal to the query comes first.
SEARCH_PREFIX = True

NL_OUTPUT_DIR = OUTPUT_DIR / "nl"

AS_ENACTED = ("As enacted: BWB keeps the original wording of the title, preamble and closing formula; they are not "
              "updated by later amendments, so their date and signatories can be years older than the consolidated text.")
EMPTY_HEADING = ("The source prints this heading with no article beneath it (a defect of the BWB text, declared in "
                 "sources/nl/source_defects.py).")
_STATUSES = ("vervallen", "nog_niet_in_werking")


def _path_for(document_id):
    return NL_OUTPUT_DIR / f"{document_id}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(NL_OUTPUT_DIR.glob("*.json")) if NL_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


def documents():
    if not NL_OUTPUT_DIR.exists():
        return []
    return sorted(p.stem for p in NL_OUTPUT_DIR.glob("*.json") if "@" not in p.stem)


@lru_cache(maxsize=8)
def _label_index_for(path, mtime_ns):
    """{folded label: [labels]} of one cached document (see sources/nl/labels.py::fold)."""
    data = json.loads(open(path, encoding="utf-8").read())
    index = {}
    for unit in _build(data, data["document"]["id"]):
        found = index.setdefault(labels.fold(unit["label"]), [])
        if unit["label"] not in found:
            found.append(unit["label"])
        for ref in unit.get("ancestor_refs", ()):
            folded = labels.fold(ref)
            if folded not in index:
                index[folded] = [ref]
    return index


def _label_index(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return _label_index_for(str(path), path.stat().st_mtime_ns)


def resolve(ref):
    try:
        _bwbr, slug, pin = nl_resolve(ref)
    except UnresolvableReference:
        return None
    if pin:
        # What a person types ("artikel 3A:93", "onderdeel b", "onder bank", "Hoofdstuk 3.2") is looked up among the
        # labels of the cached document by their folded form, so every label the parser serves can be typed back.
        index = _label_index(slug)
        if index is not None:
            found = index.get(labels.fold(pin))
            if found:
                pin = found[0]
    return slug, pin


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _dated(data):
    """The date the page and the article links are asked for: the requested day of a point-in-time toestand, else
    the day the served toestand starts."""
    t = (data.get("document") or {}).get("toestand") or {}
    return (t.get("geldigheidsdatum") if t.get("dated_request") else "") or t.get("geldigheid_start") or t.get("valid_from") or ""


def _article_url(data, number, lid=""):
    """Juriconnect link to one article of this toestand (wetten.overheid.nl resolves it; the site refuses scripted
    clients, so it was not fetched from here)."""
    doc, date = data.get("document") or {}, _dated(data)
    if not doc.get("bwbr") or not number:
        return doc.get("source_url")
    return (f"https://wetten.overheid.nl/jci1.3:c:{doc['bwbr']}&artikel={number}"
            + (f"&lid={lid}" if lid else "") + (f"&g={date}" if date else ""))


class _Builder:
    def __init__(self, document_id, url):
        self.document_id, self.url, self.out = document_id, url, []

    def unit(self, region, node_id, label, text, kind="text", url=None, **extra):
        self.out.append(provision("nl", self.document_id, node_id, label, text, url or self.url, region=region, kind=kind, **extra))

    def node(self, region, node, children, extra, url=None):
        """A paragraph/point: lead, descendants, then closing words (statute order)."""
        label = node.get("label") or node["id"]
        text, trailing = node.get("text", ""), node.get("trailing_text", "")
        kind = {"table": "table", "entry": "entry"}.get(node.get("type"), "text")
        if node.get("status") in _STATUSES:  # a lid / item that is only an editorial "vervallen" note
            extra = {**extra, "status": node["status"]}
        start = len(self.out)
        if not children:
            joined = " ".join(t for t in (text, trailing) if t)
            if joined:
                self.unit(region, node["id"], label, joined, kind=kind, url=url, **extra)
        else:
            if text:
                self.unit(region, node["id"], label, text, kind=kind, url=url, **extra)
            for child in children:
                self.node(region, child, child.get("sub_points", []), extra, url)
            if trailing:
                self.unit(region, f"{node['id']}/closing", label, trailing, kind="continuation", url=url, **extra)
            # tree membership; a node whose number the source prints twice is also reachable by the plain citation
            refs = [ref for ref in (node.get("id"), node.get("label")) if ref]
            for unit in self.out[start:]:
                unit.setdefault("ancestor_refs", []).extend(refs)
        if node.get("alias"):
            for unit in self.out[start:]:
                unit.setdefault("ancestor_refs", []).append(node["alias"])


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id)


def _status(node):
    kind = node.get("type") if node.get("type") in _STATUSES else node.get("status")
    extra = {}
    if kind in _STATUSES:
        extra["status"] = kind
    if node.get("in_force_from"):
        extra["in_force_from"] = node["in_force_from"]
    if node.get("ceases"):
        extra["ceases"] = node["ceases"]
    return extra


def _heading(node):
    """Title, then the subtitle on its own line (the two are separate fields in the output)."""
    return "\n".join(t for t in (node.get("title"), node.get("subtitle")) if t)


def _refs(unit_refs, start, out):
    for unit in out[start:]:
        unit.setdefault("ancestor_refs", []).extend(unit_refs)


def _build(data, document_id):
    b = _Builder(document_id, (data.get("document") or {}).get("source_url"))
    if data.get("intitule"):
        b.unit("intitule", "intitule", "Intitulé", data["intitule"], caveats=[AS_ENACTED])
    if data.get("preliminary"):
        b.unit("aanhef", "preliminary", "Aanhef", data["preliminary"], caveats=[AS_ENACTED])
    articles = {a["id"]: a for a in data.get("articles", [])}

    def article(art, within):
        extra = _status(art)
        if art.get("notes"):
            extra["notes"] = list(art["notes"])
        start = len(b.out)
        link = _article_url(data, art.get("number"))
        if art.get("title") or art.get("subtitle"):
            b.unit("body", art["id"], art["label"], _heading(art), kind="heading", url=link, **extra)
        for paragraph in art.get("paragraphs", []):
            b.node("body", paragraph, paragraph.get("points", []), extra,
                   _article_url(data, art.get("number"), paragraph.get("number", "")) if paragraph.get("number") else link)
        refs = [ref for ref in (art.get("id"), art.get("label")) if ref]
        _refs(refs, start, b.out)
        place(b.out[start:], _heading(art), within)

    def walk(nodes, within=()):
        for item in nodes:
            if "article" in item:
                article(articles[item["article"]], within)
                continue
            start = len(b.out)
            if item.get("title") or item.get("subtitle"):
                extra = _status(item)
                if item.get("notes"):
                    extra["notes"] = list(item["notes"])
                if item.get("empty"):
                    extra["caveats"] = [EMPTY_HEADING]
                b.unit("body", item["id"], item["label"], _heading(item), kind="heading", **extra)
                place(b.out[start:], _heading(item), within)
            walk(item["children"], (*within, item["label"]))
            _refs([r for r in (item.get("id"), item.get("label")) if r], start, b.out)

    walk(data.get("structure", []))
    for annex in data.get("annexes", []):
        extra = _status(annex)
        start = len(b.out)
        parts = annex.get("parts", [])
        titled = {p["uid"]: (f"{annex['id']}/part{n}", p.get("label") or annex["label"])
                  for n, p in enumerate(parts, 1) if p.get("title") and p.get("uid")}
        if annex.get("title") or annex.get("subtitle"):
            head = dict(extra)
            if annex.get("notes"):
                head["notes"] = list(annex["notes"])
            b.unit("annex", annex["id"], annex["label"], _heading(annex), kind="heading", **head)
        for n, part in enumerate(parts, 1):
            mark = len(b.out)
            if part.get("title"):
                b.unit("annex", f"{annex['id']}/part{n}", part.get("label") or annex["label"], part["title"], kind="heading", **extra)
            for item in part.get("items", []):
                b.node("annex", item, item.get("sub_points", []), extra)
            # the divisies a unit sits in (and its own, if it has a heading): an entry of a bijlage is read under them
            chain = [titled[uid] for uid in part.get("parents", []) if uid in titled]
            if part.get("uid") in titled:
                chain.append(titled[part["uid"]])
            _refs([r for pair in chain for r in pair], mark, b.out)
        _refs([r for r in (annex.get("id"), annex.get("label")) if r], start, b.out)
        place(b.out[start:], _heading(annex), [annex["label"]])
    for note in data.get("footnotes", []):
        b.unit("footnote", note["id"], note.get("label") or f"noot {note['number']}", note["text"], kind="footnote")
    if data.get("closing"):
        b.unit("closing", "closing", "Slotformulering", data["closing"], caveats=[AS_ENACTED])
    return b.out


def warnings(document_id):
    """What a reader must know before treating this text as the law in force today."""
    data = document(document_id)
    if data is None:
        return []
    doc = data["document"]
    toestand = doc.get("toestand") or {}
    out = [
        f"BWB consolidation (toestand valid from {toestand.get('geldigheid_start') or toestand.get('valid_from')}"
        f"{', point in time ' + toestand['geldigheidsdatum'] if toestand.get('dated_request') else ''}); "
        "not the authentic text (that is the Staatsblad / Staatscourant publication)."
    ]
    arts = data.get("articles", [])
    repealed = sum(1 for a in arts if a.get("type") == "vervallen")
    pending = [a for a in arts if a.get("type") == "nog_niet_in_werking"]
    if repealed or pending:
        out.append(
            f"{repealed} repealed (vervallen) and {len(pending)} not-yet-in-force articles are kept in the text: "
            "read each unit's `status` (and `ceases` / `in_force_from`) before quoting it as current law; "
            "a repealed article exists as a stub, a citation to it is not a citation to law in force."
        )
    amending = data.get("pending_amendments") or []
    if amending:
        acts = "; ".join(f"{p['bron'] or '?'} (in force {p['in_force_from'] or 'no date'}, adds {p['articles']} article(s))" for p in amending)
        out.append(
            f"Amending acts already published but not in force: {acts}. The toestand marks only the articles such an act "
            "adds; an in-force article it will change is served as current text with no marker (wetten.overheid.nl shows "
            "'Toekomstige wijziging(en) voorzien' on those): check the site before relying on an article."
        )
    count = (sum(len(a.get("notes", [])) for a in arts) + len(data.get("notes") or [])
             + sum(len(n.get("notes", [])) for n in _walk_nodes(data.get("structure", [])))
             + sum(len(a.get("notes", [])) for a in data.get("annexes", [])))
    if count:
        out.append(f"{count} BWB editorial remarks (transitional law, 'abusievelijk', 'voorheen art.') are served in `notes` "
                   "on the units they belong to.")
    out.append(AS_ENACTED)
    return out


def _walk_nodes(nodes):
    for n in nodes:
        if "article" not in n:
            yield n
            yield from _walk_nodes(n["children"])


@lru_cache(maxsize=8)
def _toestand_for(path, mtime_ns):
    data = json.loads(open(path, encoding="utf-8").read())
    return _dated(data)


def describe_units(document_id, units):
    """What `validate` / `get` add about the units they return: whether the provision is law in force (a repealed
    article still "exists" as a stub), which toestand answered, and that a number the source prints twice returned both."""
    out = {}
    if not units:
        return out
    path = _path_for(document_id)
    if path.exists():
        out["toestand"] = _toestand_for(str(path), path.stat().st_mtime_ns)
    counts = {}
    for unit in units:
        key = unit.get("status") or "in_force"
        counts[key] = counts.get(key, 0) + 1
    bad = {k: v for k, v in counts.items() if k != "in_force"}
    out["in_force"] = not bad if len(counts) == 1 else None
    notes = []
    if bad:
        out["status"] = next(iter(bad)) if len(counts) == 1 else "mixed"
        out["status_counts"] = counts
        dates = {unit.get("ceases") or unit.get("in_force_from") for unit in units if unit.get("status")}
        dates -= {None, ""}
        if len(dates) == 1:
            out["status_date"] = next(iter(dates))
        notes.append(
            f"{sum(bad.values())} of {len(units)} returned unit(s) are {' / '.join(sorted(bad))}: not law in force today "
            "(`status`, `ceases`, `in_force_from` on each unit)."
        )
    if any("(herhaald nummer" in unit["label"] for unit in units):
        notes.append("The source prints one of these numbers twice (labelled `(herhaald nummer, 2e)`): the plain citation "
                     "returns every item that carries it; check which one you mean.")
    if any(unit.get("notes") for unit in units):
        notes.append("BWB attaches editorial remarks to this text (`notes`): transitional law, a correction, or an earlier number.")
    if notes:
        out["warnings"] = notes
    return out


def ingest(ref, force=False):
    """Delegates to the Dutch entry point (network: SRU + repository, no browser)."""
    from sources.nl.ingest import ingest as nl_ingest

    return nl_ingest(ref, force=force)
