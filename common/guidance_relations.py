"""Topic groups: guidance papers that are about the same specific subject, listed side by side.

`guidance_topic_groups.json` holds named groups (a subject, a neutral one-line description, member papers). It says
nothing about which paper replaces, amends or outranks another: a reader sees the few papers on a subject with
their dates and types and decides which matters. A paper may be in several groups. The existing `lifecycle` fields
are not touched. `document_keys(slug)` returns the one `related` key a publisher export adds to its document block.

`pending` holds the details of papers a group names that no registry holds yet (FCA web pages, whose reader is not merged),
copied from the page. Once a registry holds the paper its entry must be deleted, and `problems` says so.
"""

import functools
import json
from pathlib import Path

PATH = Path(__file__).with_name("guidance_topic_groups.json")


@functools.cache
def _file() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def _date(doc) -> str:
    return doc.published[:7] if getattr(doc, "published_precision", "day") == "month" else doc.published


@functools.cache
def _papers() -> dict[str, dict]:
    """slug -> {reference, title, document, doc_type, date} for every paper a group may name."""
    from common.guidance_tags import registries
    out = {}
    for docs in registries().values():
        for slug, d in docs.items():
            out[slug] = {"reference": d.reference, "title": d.title, "document": slug,
                         "doc_type": getattr(d, "doc_type", "guideline"), "date": _date(d)}
    for slug, e in _file()["pending"].items():
        out.setdefault(slug, {"reference": e["reference"], "title": e["title"], "document": slug,
                              "doc_type": e["doc_type"], "date": e["date"]})
    return out


def problems() -> list[str]:
    f, found, papers, ids = _file(), [], _papers(), set()
    from common.guidance_tags import registries
    held = {s for docs in registries().values() for s in docs}
    found += [f"pending: {s} is held now; delete its entry" for s in f["pending"] if s in held]
    for g in f["groups"]:
        if g["id"] in ids:
            found.append(f"group {g['id']}: duplicate id")
        ids.add(g["id"])
        m = g["members"]
        if len(m) < 2 or len(set(m)) != len(m):
            found.append(f"group {g['id']}: needs two or more different members")
        found += [f"group {g['id']}: unknown paper {x!r}" for x in m if x not in papers]
        if not g.get("name", "").strip() or not g.get("about", "").strip():
            found.append(f"group {g['id']}: needs a name and a one-line about")
    used = {x for g in f["groups"] for x in g["members"]}
    found += [f"pending: {s} is in no group" for s in f["pending"] if s not in used]
    return found


def document_keys(slug: str) -> dict:
    """{"related": [{group, about, papers: [the other members, newest first]}]} or {} when the paper is in no group."""
    papers, related = _papers(), []
    for g in sorted(_file()["groups"], key=lambda g: g["name"]):
        if slug in g["members"]:
            others = sorted((papers[m] for m in g["members"] if m != slug), key=lambda p: p["reference"])
            others.sort(key=lambda p: p["date"], reverse=True)
            related.append({"group": g["name"], "about": g["about"], "papers": others})
    return {"related": related} if related else {}
