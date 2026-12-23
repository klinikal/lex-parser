"""The gate for a Swedish document mapped from lagen.nu: `check_se_document(artifact, units)`."""

import json
from collections import Counter
from pathlib import Path

from common.invariants import _clean

# --- Sweden -----------------------------------------------------------------
#
# sources/se maps a THIRD PARTY's tree (lagen.nu) onto the schema, and the
# gateway adapter flattens that again. That two-step gap can hide silent
# content loss — text present in the source,
# absent from what `get`/`search` serve, with every count still reconciling —
# and verify_pdf.py cannot see it: it checks lagen.nu's artifact, not our
# mapping of it. This check closes the gap at the only place it can be
# closed: source tree in, served units out.

# lagen.nu's own editorial notes ("Har upphävts genom ..."), not the
# instrument's text. Excluded by name so the exclusion is visible, not by a
# type filter buried in a walker — that is how the first loss hid.
SE_UNCHECKED_TYPES = frozenset({"redaktionell"})


# Documents that still serve the same provision label twice outside the one
# legitimate case (a pending-amendment twin, carrying `in_force_from`/`ceases`).
# Each is a lagen.nu misparse that is NOT a list-item fragment (those are
# folded by sources/se/artifact.py, issue #23). The JSON file pins, per
# document, each duplicated label and how many times it is served; any new
# label, or a higher count, fails. Shrink it as they are fixed.
SE_KNOWN_DUPLICATE_LABELS = json.loads(
    (Path(__file__).with_name("se_known_duplicate_labels.json")).read_text(encoding="utf-8")
)


def check_se_document(artifact, units) -> list[str]:
    """Every text-bearing node in the lagen.nu tree must appear in what the
    gateway serves for the document. Containment, not counts: the second
    loss was 1M characters that existed in the export under a key the
    adapter never read, which any count of the export would have passed.

    `units` is `gateway.adapters.se.provisions(document_id)`. Empty == proved,
    within what this looks for: it cannot see reordering or duplication of
    text, and `grafik` nodes (no text) are counted by the mapper, not here.

    It also requires every served id to be unique and built from something:
    provisions with no source id once gave their children ids such as
    `NoneS1`, shared by every such unit in the document (issue #19), so an id
    lookup could return the wrong provision while every text check passed.
    """
    from sources.se.nodes import iter_nodes, node_text

    served = _clean(
        " ".join(
            str(u.get(key) or "") for u in (units or []) for key in ("text", "label", "title")
        )
    )
    problems = []
    id_counts = Counter(str(u.get("id")) for u in units or [])
    for unit_id, count in id_counts.items():
        if unit_id == "" or "None" in unit_id:
            problems.append(f"id {unit_id!r} is built from a missing source id")
        if count > 1:
            problems.append(f"id {unit_id!r} is shared by {count} units")
    # One label, one provision. A repeat is a misparse that serves a fragment
    # as a provision of its own (issue #23: list items read as a new paragraf).
    # A pending-amendment twin legitimately repeats its label and carries the
    # date that tells the two apart, so units with a date are exempt.
    for u in units or []:
        # A repealed stub is cited by its printed number; a list position
        # standing in for it (number "353" on "13 kap.") is not that number.
        if u.get("type") == "upphavd" and str(u.get("number") or "") not in str(u.get("label") or ""):
            problems.append(f"repealed stub {u.get('label')!r} has number {u.get('number')!r}")
        for key in ("label", "number"):
            if "None" in str(u.get(key) or ""):
                problems.append(f"{key} {u.get(key)!r} is built from a missing source value")
                break
    label_counts = Counter(
        u.get("label")
        for u in units or []
        if u.get("type") == "paragraf" and not u.get("in_force_from") and not u.get("ceases")
    )
    repeated = {label: n for label, n in label_counts.items() if n > 1}
    document_id = (artifact.get("uri") or "").replace("https://lagen.nu/", "")
    known = SE_KNOWN_DUPLICATE_LABELS.get(document_id, {})
    unknown = {label: n for label, n in repeated.items() if n > known.get(label, 0)}
    if unknown:
        problems.append(
            f"{len(unknown)} provision labels are served more often than the known "
            f"duplicates allow (or are new): {dict(sorted(unknown.items())[:5])}"
        )
    # Transitional provisions ride on `amendments`, not `structure` — a walk
    # of the tree alone would never notice them dropped.
    roots = [artifact.get("structure") or []]
    roots.extend(a.get("content") or [] for a in artifact.get("amendments") or [])
    for node, _page in iter_nodes(roots):
        if node.get("type") in SE_UNCHECKED_TYPES:
            continue
        text = _clean(node_text(node))
        if text and text not in served:
            problems.append(
                f"unserved {node.get('type')!r} text (id={node.get('id')}, "
                f"{len(text)} chars): {text[:80]!r}"
            )
    if not units and problems:
        problems.insert(0, "document serves NO units at all")
    return problems
