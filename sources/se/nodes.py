"""Walking a lagen.nu artifact tree.

Shared by the schema mapper (artifact.py) and the PDF cross-check
(verify_pdf.py) so both agree on what a node's text is — a disagreement
between them would make the verification meaningless.
"""


def node_text(node):
    """Concatenate a node's own text fragments.

    lagen.nu's `text` is a list mixing bare strings with citation objects
    ({"predicate": "dcterms:references", "text": ..., "uri": ...}); both carry
    printed text and both must be included, or every cross-reference reads as
    a gap in the prose.

    A `tabell`/`rad` node carries `cells` instead — flattened to " | "
    separated text, the same deliberate simplification sources/uk makes for
    schedule tables (see its README's known limitations).
    """
    parts = _fragments(node.get("text") or [])
    for row in node.get("cells") or []:
        # A cell is a string, a citation object, or a list mixing both — the
        # same shape as `text`. A citation object used to be joined as its
        # dict KEYS ("predicate text uri"), gibberish in 12 FFFS that hid the
        # printed reference.
        parts.append(" | ".join(" ".join(_fragments(cell)) for cell in row))
    return " ".join(p for p in parts if p)


# lagen.nu's PDF extraction turns an en dash into U+0BC5 (a Tamil vowel sign)
# in a few FFFS documents ("3\u0bc58 §§"); read it back as the dash it was.
_STRAY_DASH = str.maketrans("\u0bc5", "\u2013")


def _fragments(fragments):
    if isinstance(fragments, (str, dict)):
        fragments = [fragments]
    out = []
    for part in fragments:
        if isinstance(part, str):
            out.append(part.translate(_STRAY_DASH))
        elif isinstance(part, dict) and isinstance(part.get("text"), str):
            out.append(part["text"].translate(_STRAY_DASH))
    return out


def deep_text(node):
    """A node's own text followed by every descendant's, in reading order.

    For the places that carry a node as one flat unit (a top-level `lista`
    or `tabell` after the last provision, a transitional provision) —
    `node_text` alone reads only the container, and a lista's text lives in
    its `punkt` children.
    """
    if not isinstance(node, dict):
        return ""
    parts = [node_text(node)]
    for child in node.get("children") or []:
        parts.append(deep_text(child))
    return " ".join(p for p in parts if p)


def iter_nodes(node, page=None):
    """Walk the tree depth-first, carrying the nearest ancestor's page down.

    Only leaf-ish text nodes carry `page` reliably; a paragraf inherits it
    from the stycke it contains, so the inherited value is the fallback.
    """
    if isinstance(node, list):
        for item in node:
            yield from iter_nodes(item, page)
        return
    if not isinstance(node, dict):
        return
    page = node.get("page") if isinstance(node.get("page"), int) else page
    if node.get("text") or node.get("cells"):
        yield node, page
    for child in node.get("children") or []:
        yield from iter_nodes(child, page)
