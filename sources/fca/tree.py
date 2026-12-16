"""Fetch the full Handbook tree and extract one sourcebook's chapter list.

Only used for crawling/discovery (finding every chapter in a sourcebook,
or as a fallback if a derived chapter_id 404s) — never for a single
citation lookup, which derives its chapter_id directly (see citation.py).
"""

from sources.fca.fetch import post_json


def fetch_tree(timeline_date: str | None = None) -> dict:
    """The full nested Handbook tree (blocks -> sourcebook -> chapter -> section)."""
    body = {"timeline_date": timeline_date} if timeline_date else {}
    return post_json("/get_all_handbook_tree", body)


def _walk(nodes, node_type, predicate):
    for node in nodes:
        if node.get("type") == node_type and predicate(node):
            yield node
        yield from _walk(node.get("parts") or [], node_type, predicate)


def chapter_ids_for_sourcebook(
    sourcebook_name: str, tree: dict | None = None, timeline_date: str | None = None
) -> list[str]:
    """('COBS') -> ['cobs1', 'cobs2', ..., 'cobs9a', ...]

    Matches a sourcebook node by its `contains` field (the short code,
    e.g. "COBS") rather than `name` (the full title) — `contains` is the
    stable short identifier the tree uses at every level.
    """
    tree = tree if tree is not None else fetch_tree(timeline_date=timeline_date)
    sourcebook_upper = sourcebook_name.upper()

    chapter_ids = []
    for sourcebook_node in _walk(
        tree.get("tree", []), "sourcebook", lambda n: n.get("contains") == sourcebook_upper
    ):
        for chapter_node in _walk(sourcebook_node.get("parts") or [], "chapter", lambda n: True):
            chapter_ids.append(chapter_node["entityId"])
    return chapter_ids


def find_chapter_id_by_name(citation_prefix: str, tree: dict | None = None) -> str | None:
    """Fallback for when a derived chapter_id 404s: walk the tree for a
    chapter node whose name starts with e.g. 'COBS 9A'."""
    tree = tree if tree is not None else fetch_tree()
    target = citation_prefix.strip().upper()
    for node in _walk(
        tree.get("tree", []), "chapter", lambda n: n.get("name", "").upper().startswith(target)
    ):
        return node["entityId"]
    # chapter nodes can nest under other chapter nodes' parts in this tree shape;
    # _walk already recurses into every node's parts regardless of type, so a
    # second pass isn't needed.
    return None
