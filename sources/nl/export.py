"""Assemble a parsed BWB toestand into the shared JSON shape.

Top-level keys are a superset of the UK/Sweden shape (`recitals` and
`definitions` always empty, see below) plus the Dutch-specific `structure`,
`closing`, `footnotes` and `graphics_omitted`.

`definitions` is empty on purpose and the adapter omits `define`. The Wft (art.
1:1), the Wwft and the Besluiten define terms as `al`/`li` text led by an
italic term (`<nadruk type="cur">aanbieder:</nadruk> degene die ...`). The same
italic markup is used for emphasis elsewhere and no element says "this is a
definition", so a glossary would have to be guessed. Omitted, not invented, as
for Sweden.

Dutch is canonical: `document.language` is "nl" and nothing is translated.
"""

import json
import sys
from pathlib import Path

from common.atomic import write_text_atomic
from sources.nl import bwb, scope


def document_metadata(root, meta=None):
    wetgeving = root.find("wetgeving")
    bwbr = root.get("bwb-id")
    w = bwb.Walker(root)
    title = norm_title = w.text(wetgeving.find("citeertitel")) if wetgeving.find("citeertitel") is not None else ""
    names = {i[0]: i for i in scope.INSTRUMENTS}.get(bwbr)
    meta = meta or {}
    served = {
        "valid_from": root.get("inwerkingtreding", ""),
        "geldigheidsdatum": meta.get("requested_geldigheidsdatum", ""),
        "zichtdatum": meta.get("zichtdatum", ""),
        "geldigheid_start": meta.get("geldigheid_start", ""),
        "geldigheid_eind": meta.get("geldigheid_eind", ""),
        "zicht_start": meta.get("zicht_start", ""),
        "zicht_eind": meta.get("zicht_eind", ""),
        "toestand_id": meta.get("toestand_id", ""),
        "toestand_url": meta.get("toestand_url", ""),
        "dated_request": bool(meta.get("dated_request")),
    }
    geld = served["geldigheidsdatum"]
    return {
        "id": bwbr,
        "bwbr": bwbr,
        "title": norm_title or title,
        "abbreviations": list(names[2]) if names else [],
        "language": "nl",
        "kind": wetgeving.get("soort", ""),
        # the page of THIS toestand, dated (the undated address shows a different text next month)
        "source_url": f"https://wetten.overheid.nl/{bwbr}"
                      + (f"/{geld if served['dated_request'] and geld else served['geldigheid_start'] or served['valid_from']}"
                         if (served["dated_request"] and geld) or served["geldigheid_start"] or served["valid_from"] else ""),
        "toestand": served,
        "authority": {
            "official": True,
            "authentic": False,
            "note": (
                "Consolidated text from the Basis Wettenbestand (BWB) of the Dutch government. "
                "The authentic text is the one published in the Staatsblad / Staatscourant; "
                "BWB consolidates it and may lag or contain errors."
            ),
        },
        "translations": [],
        "licence": (
            "Dutch legislation is excluded from copyright (Auteurswet art. 11); BWB is published "
            "by the government as open data."
        ),
    }


def to_json(xml_path, meta_path=None):
    xml_path = Path(xml_path)
    meta = None
    sidecar = Path(meta_path) if meta_path else xml_path.with_suffix(".meta.json")
    if sidecar.exists():
        meta = json.loads(sidecar.read_text(encoding="utf-8"))
    root = bwb.load(xml_path)
    parsed = bwb.parse(root)
    return {
        "document": document_metadata(root, meta),
        "intitule": parsed["intitule"],
        "notes": parsed["notes"],
        "pending_amendments": parsed["pending_amendments"],
        "preliminary": parsed["preliminary"],
        "recitals": [],
        "structure": parsed["structure"],
        "articles": parsed["articles"],
        "annexes": parsed["annexes"],
        "closing": parsed["closing"],
        "footnotes": parsed["footnotes"],
        "graphics_omitted": parsed["graphics_omitted"],
        "definitions": [],
    }


if __name__ == "__main__":
    out = json.dumps(to_json(sys.argv[1]), indent=2, ensure_ascii=False)
    if len(sys.argv) > 2:
        write_text_atomic(sys.argv[2], out)
    else:
        print(out)
