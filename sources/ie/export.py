"""Assemble a parsed Irish document into the shared JSON shape (Acts here; S.I.s in sihtml)."""

import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

from common.atomic import write_text_atomic
from common.tagging import tag_usages
from sources.ie import xmlact
from sources.ie.definitions import extract_definitions
from sources.ie.text import STRAY_GT_RE

LICENCE = (
    "Oireachtas (Open Data) PSI Licence, which incorporates the Creative Commons Attribution 4.0 "
    "licence (CC BY 4.0). Source: Houses of the Oireachtas / Irish Statute Book."
)
REVISED_NOTICE = (
    "Revised Acts are an administrative consolidation prepared by the Law Reform Commission. "
    "They are not authoritative: the Law Reform Commission gives no guarantee of accuracy or "
    "currency, and the official text of an Act is the text as enacted."
)

_FILE_RE = re.compile(r"^(?P<kind>act|si)-(?P<year>\d{4})-(?P<number>\d+)\.(?P<version>enacted|revised|made)\.(?P<ext>xml|html)$")


def source_name(path) -> dict:
    match = _FILE_RE.match(Path(path).name)
    if not match:
        raise ValueError(f"{Path(path).name!r} is not a cached Irish source file (act-YYYY-N.revised.xml, si-YYYY-N.made.html ...)")
    return match.groupdict()


def _iso(raw):
    raw = (raw or "").strip()
    return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}" if re.fullmatch(r"\d{8}", raw) else raw


def act_metadata(root, name, path) -> dict:
    meta = root.find("metadata")
    text = lambda tag: xmlact.tidy("".join(meta.find(tag).itertext())) if meta is not None and meta.find(tag) is not None else ""
    version = name["version"]
    year, number = name["year"], name["number"]
    host = "revisedacts.lawreform.ie" if version == "revised" else "www.irishstatutebook.ie"
    eli_version = "revised" if version == "revised" else "enacted"
    return {
        "jurisdiction": "IE",
        "id": f"act/{year}/{number}",
        "title": text("title"),
        "type": "Act",
        "document_main_type": "Act",
        "number": number,
        "year": year,
        "made": _iso(text("dateofenactment")),
        "version": "revised" if version == "revised" else "as_made",
        "updated_to": xmlact.updated_to(path) if version == "revised" else None,
        "authoritative": version != "revised",
        "language": "en",
        "source_url": f"https://{host}/eli/{year}/act/{number}/{eli_version}/en/xml",
        "source_format": "xml",
        "licence": LICENCE,
        "notice": REVISED_NOTICE if version == "revised" else None,
    }


DECORATIVE_GRAPHICS = {"harp.jpg"}  # the State harp on the cover and first page: a logo, no text


def graphics_of(root, slug) -> dict:
    """Every <graphic> of the source, accounted for: logos, pictures of text filled from the PDF
    (declared in sources.ie.source_defects) and pictures whose content is not served (omitted)."""
    from sources.ie import source_defects

    fills = source_defects.image_fills(slug)
    hrefs = [g.get("href") or "" for g in root.iter("graphic")]
    return {
        "decorative": sum(h in DECORATIVE_GRAPHICS for h in hrefs),
        "filled_from_pdf": [h for h in hrefs if h in fills],
        "omitted": [h for h in hrefs if h not in fills and h not in DECORATIVE_GRAPHICS],
    }


def _act_notes(root, walker) -> dict:
    notes = {"warnings": walker.warnings, "gaps": walker.gaps, "graphics": graphics_of(root, walker.slug)}
    from sources.ie import source_defects

    if source_defects.image_fills(walker.slug):
        notes["source_repairs"] = [
            {"rule": "image_text_from_pdf", "was": d["was"], "now": d["now"], "where": d["where"]}
            for d in source_defects.defects_of(walker.slug, "image_text_from_pdf")
        ]
    disagreements = walker.changes.disagreements
    if disagreements:
        # Advisory: the LRC's marker type and its own f-note disagree; the note's verb is used.
        notes["amendment_type_disagreements"] = {
            "count": len(disagreements),
            "rule": "type follows the f-note's leading verb; the change marker's type is the fallback",
            "ids": {i: {"marker": m, "note": n} for i, (m, n) in sorted(disagreements.items())},
        }
    stray = sum(
        len(STRAY_GT_RE.findall(t)) for el in root.iter() for t in (el.text, el.tail) if t
    )
    if stray:
        notes["source_artefacts"] = {"stray_gt_removed": stray}
    return notes


def act_to_json(path) -> dict:
    path = Path(path)
    name = source_name(path)
    root = xmlact.load(path)
    walker = xmlact.parse(root, f"act-{name['year']}-{name['number']}")
    definitions = extract_definitions(walker.articles, walker.annexes)
    _, articles, annexes = tag_usages([], walker.articles, walker.annexes, definitions)
    return {
        "document": act_metadata(root, name, path),
        "preliminary": xmlact.front_text(root),
        "recitals": [],
        "articles": [asdict(a) for a in articles],
        "annexes": [asdict(a) for a in annexes],
        "definitions": [asdict(d) for d in definitions],
        "explanatory_notes": [],
        "structure": walker.structure,
        "footnotes": walker.footnotes,
        "parse_notes": _act_notes(root, walker),
    }


def to_json(path, pdf_text=None) -> dict:
    """Dispatch on the cached file's kind. `pdf_text` is an S.I.'s PDF text, where it is not the
    .pdf beside the HTML."""
    name = source_name(path)
    if name["ext"] == "xml":
        return act_to_json(path)
    from sources.ie.sihtml import si_to_json

    return si_to_json(path, pdf_text)


if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else None
    text = json.dumps(to_json(sys.argv[1]), indent=2, ensure_ascii=False)
    if out:
        write_text_atomic(out, text)
    else:
        print(text)
