"""How many committed guidance documents pass the blocking bar with the DEFAULT scheme alone.

    .venv/bin/python scripts/measure_default_scheme.py [--markdown]

For every registered EBA, ESMA and FCA document, in its committed fixture PDF: replace the document's scheme with
`common.default_scheme.default_scheme` (and drop its pinned paragraph count), keep its declared PDF layout, rebuild,
and run the blocking checks of `scripts/ingest_guidance.py` (gate, poppler order, top-level sections, metadata).
Nothing is written. JMLSG is not measured: its layout is not one the shared gate reads (scripts/ingest_guidance.py does not
support it either), so it has no blocking bar to measure against. For each document that does not pass it names the first failure, so the list of what still
needs a declaration is read off the result.
"""

import argparse
import dataclasses
import sys
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.default_scheme import default_scheme  # noqa: E402
from scripts import ingest_guidance as ig  # noqa: E402

# Gate problems about WHERE a paragraph or point starts, not about words or sections. The re-scope (2026-11-22) makes
# placement best effort, so a second tier sets exactly these aside; everything else the gate says still counts.
PLACEMENT = ("opens like a marker but was not accepted", "contains the marker-shaped token", "contains the bullet",
             "runs across the start of a closing block",
             # a figure hangs on its caption's paragraph or heading, and the default scheme derives fewer headings
             "its caption is not found in any served paragraph or heading")

ISSUERS = (("eba", "sources.eba"), ("esma", "sources.esma"), ("fca", "sources.fca_guidance"))


def fixture_pdf(package: str, slug: str) -> Path:
    base = Path(import_module(package).__file__).parent / "tests"
    key = slug.replace("fca-", "").replace("-", "").lower()
    pdfs = sorted(base.rglob("*.pdf"))
    named = [p for p in pdfs if p.stem.replace("-", "").lower() == key]
    if named or len(pdfs) != 1:
        return named[0]
    return pdfs[0]  # a publisher with one committed document


def measure(issuer: str, package: str, slug: str, doc) -> dict:
    pdf = fixture_pdf(package, slug)
    row = {"issuer": issuer, "slug": slug, "reference": doc.reference, "status": {}, "first": None}
    try:
        extract = import_module(package + (".extract" if (Path(import_module(package).__file__).parent / "extract.py").exists() else ".export"))
        body = extract.extract_body(pdf, doc.layout)
        scheme = default_scheme(pdf, body, doc.layout)
        row["headings_derived"] = len(scheme.literal_headings)
        trial = dataclasses.replace(doc, scheme=scheme, numbered_paragraphs=None)
        data, body = import_module(package + ".export").build(pdf, trial, None)
        row["counts"] = ig._counts(data)
        checks = [ig._gate(trial, data, body), ig._poppler(issuer, trial, pdf, data, body),
                  ig._sections(issuer, trial, pdf, body), ig._metadata(trial, data, pdf)]
        row["status"] = {c.name: c.status for c in checks}
        gate = checks[0]
        rest = [p for p in gate.detail if not any(k in p for k in PLACEMENT)]
        row["placement_only"] = gate.status == ig.FAIL and not rest
        row["gate_other"] = rest[:1]
        row["placement_problems"] = len(gate.detail) - len(rest)
        bad = [c for c in checks if c.status == ig.FAIL]
        if bad:
            row["first"] = f"{bad[0].name}: {(bad[0].detail[0] if bad[0].detail else bad[0].summary)[:160]}"
    except Exception as error:  # the default could not even parse it: that is the result
        row["status"] = {"build": ig.FAIL}
        row["first"] = f"build: {type(error).__name__}: {str(error)[:160]}"
    row["pass"] = bool(row["status"]) and ig.FAIL not in row["status"].values()
    others = {k: v for k, v in row["status"].items() if k != "gate"}
    # words + sections + metadata hold, and the gate's only complaints are about placement
    row["pass_best_effort"] = row["pass"] or (bool(others) and "build" not in others and ig.FAIL not in others.values()
                                              and row.get("placement_only", False))
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("only", nargs="*", help="measure only the documents whose slug contains one of these")
    args = ap.parse_args(argv)
    rows = []
    for issuer, package in ISSUERS:
        for slug, doc in import_module(package + ".documents").DOCUMENTS.items():
            if (args.only and not any(o in slug for o in args.only)) or doc.layout is None:
                continue  # a registered document with no layout has no committed PDF to measure
            rows.append(measure(issuer, package, slug, doc))
            r = rows[-1]
            tier = "PASS" if r["pass"] else ("BEST-EFFORT" if r["pass_best_effort"] else "FAIL")
            print(f"{tier:11} {slug:28} {r['status']}  {r['first'] or ''}", flush=True)
    n = sum(r["pass"] for r in rows)
    b = sum(r["pass_best_effort"] for r in rows)
    print(f"\nDEFAULT SCHEME ALONE: {n} of {len(rows)} documents pass the blocking bar as it stands;"
          f" {b} of {len(rows)} when only paragraph/point placement is set aside")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
