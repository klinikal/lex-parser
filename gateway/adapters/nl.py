"""Dutch adapter: cached BWB (wetten.overheid.nl) output -> flat provisions.

Reads only, shaped like the Swedish adapter, and for the same reasons:

`define` is absent. The Wft and its Besluiten define terms ("In deze wet wordt
verstaan onder: ..."), but BWB marks a defined term up with the same italic
element used for emphasis, so a glossary here would be guessed.

document_id is the BWBR id ("BWBR0020368"); a point-in-time toestand is its own
document, "BWBR0020368@2025-01-01", and documents() lists the current text only.

Every unit carries `region` (intitule | aanhef | body | annex | footnote |
closing), which common/invariants.py::check_nl_document uses to compare each
region of the source with what is served. Units of a repealed or not-yet-in-force
article carry `status` (and `in_force_from`): check it before quoting as current law.
"""

import json

from common.paths import OUTPUT_DIR
from gateway.schema import mark_descendants, provision
from sources.nl.resolve import UnresolvableReference
from sources.nl.resolve import resolve as nl_resolve

NAME = "nl"
CAPABILITIES = frozenset({"get", "search", "validate", "ingest"})

NL_OUTPUT_DIR = OUTPUT_DIR / "nl"


def _path_for(document_id):
    return NL_OUTPUT_DIR / f"{document_id}.json"


def documents():
    if not NL_OUTPUT_DIR.exists():
        return []
    return sorted(p.stem for p in NL_OUTPUT_DIR.glob("*.json") if "@" not in p.stem)


def resolve(ref):
    try:
        _bwbr, slug, pin = nl_resolve(ref)
    except UnresolvableReference:
        return None
    return slug, pin


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


class _Builder:
    def __init__(self, document_id, url):
        self.document_id, self.url, self.out = document_id, url, []

    def unit(self, region, node_id, label, text, **extra):
        self.out.append(provision("nl", self.document_id, node_id, label, text, self.url, region=region, **extra))

    def node(self, region, node, children, extra):
        """A paragraph/point: lead, descendants, then closing words (statute order)."""
        label = node.get("label") or node["id"]
        text, trailing = node.get("text", ""), node.get("trailing_text", "")
        start = len(self.out)
        if not children:
            joined = " ".join(t for t in (text, trailing) if t)
            if joined:
                self.unit(region, node["id"], label, joined, **extra)
            return
        if text:
            self.unit(region, node["id"], label, text, **extra)
        for child in children:
            self.node(region, child, child.get("sub_points", []), extra)
        if trailing:
            self.unit(region, f"{node['id']}/closing", label, trailing, **extra)
        mark_descendants(self.out, start, node)


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id)


def _status(node):
    kind = node.get("type") if node.get("type") in ("vervallen", "nog_niet_in_werking") else node.get("status")
    extra = {}
    if kind in ("vervallen", "nog_niet_in_werking"):
        extra["status"] = kind
    if node.get("in_force_from"):
        extra["in_force_from"] = node["in_force_from"]
    if node.get("ceases"):
        extra["ceases"] = node["ceases"]
    return extra


def _heading(node):
    """Title, then the subtitle on its own line (the two are separate fields in the output)."""
    return "\n".join(t for t in (node.get("title"), node.get("subtitle")) if t)


def _build(data, document_id):
    b = _Builder(document_id, (data.get("document") or {}).get("source_url"))
    if data.get("intitule"):
        b.unit("intitule", "intitule", "Intitulé", data["intitule"])
    if data.get("preliminary"):
        b.unit("aanhef", "preliminary", "Aanhef", data["preliminary"])
    articles = {a["id"]: a for a in data.get("articles", [])}

    def article(art):
        extra = _status(art)
        start = len(b.out)
        if art.get("title") or art.get("subtitle"):
            b.unit("body", art["id"], art["label"], _heading(art), **extra)
        for paragraph in art.get("paragraphs", []):
            b.node("body", paragraph, paragraph.get("points", []), extra)
        mark_descendants(b.out, start, art)

    def walk(nodes):
        for item in nodes:
            if "article" in item:
                article(articles[item["article"]])
                continue
            start = len(b.out)
            if item.get("title") or item.get("subtitle"):
                b.unit("body", item["id"], item["label"], _heading(item), **_status(item))
            walk(item["children"])
            mark_descendants(b.out, start, item)

    walk(data.get("structure", []))
    for annex in data.get("annexes", []):
        extra = _status(annex)
        start = len(b.out)
        if annex.get("title") or annex.get("subtitle"):
            b.unit("annex", annex["id"], annex["label"], _heading(annex), **extra)
        for n, part in enumerate(annex.get("parts", []), 1):
            if part.get("title"):
                b.unit("annex", f"{annex['id']}/part{n}", part.get("label") or annex["label"], part["title"], **extra)
            for item in part.get("items", []):
                b.node("annex", item, item.get("sub_points", []), extra)
        mark_descendants(b.out, start, annex)
    for note in data.get("footnotes", []):
        b.unit("footnote", note["id"], note.get("label") or f"noot {note['number']}", note["text"])
    if data.get("closing"):
        b.unit("closing", "closing", "Slotformulering", data["closing"])
    return b.out


def ingest(ref, force=False):
    """Delegates to the Dutch entry point (network: SRU + repository, no browser)."""
    from sources.nl.ingest import ingest as nl_ingest

    return nl_ingest(ref, force=force)
