"""One command: a guidance reference in, a checked output and a one-page report out.

    .venv/bin/python scripts/ingest_guidance.py "EBA/GL/2022/15" [--report report.md] [--pdf FILE] [--force]

Resolves the publisher through each publisher's own registry, fetches the PDF (or takes `--pdf`), parses it,
and runs the checks below. The output JSON is written ONLY if no blocking check fails, by the same writer a plain
`scripts/ingest_guidance_cli.py` run uses, so the file is byte-identical to that run's. The report is always written.

BLOCKING (any FAIL stops the output and exits 1)
  gate       common/invariants.py::check_guidance_document: numbering, two-way containment, ids, exclusions
  poppler    every served word, in order, against poppler's reading of the same pages (the committed ordered
             comparison, scripts/diff_guidance_vs_poppler.py; for FCA, whose extractor IS poppler, the page-by-page
             reading-order check instead)
  sections   the parse's top-level sections equal the PDF's own outline or contents page (common/sections.py), and every
             heading that list names, at any level, is carried by a served unit (not only seen by the parse),
             or, where the PDF has neither, the document's `declared_sections` (read off the printed headings by a
             person). No source, or a source with 0 entries compared, is NOT PROVED (exit 1), never PASS
  metadata   the document block is complete and its sha256 is the PDF's
ADVISORY (never a failure)
  landing    where units start against poppler's lines, undeclared lists (common/landing.py)

Needs `pdftotext` (poppler). If it is missing the poppler check FAILS (it did not run); it is never skipped.
"""

import argparse
import contextlib
import hashlib
import io
import re
import sys
import warnings
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.invariants import check_guidance_document  # noqa: E402
from common.landing import LandingWarning, align, check_landing, read_reference, served_stream  # noqa: E402
from common.paths import OUTPUT_DIR  # noqa: E402
from common.sections import check_document_sections  # noqa: E402
from sources.fca_guidance import documents as fca_documents  # noqa: E402
from gateway.adapters.guidance import PUBLISHERS, _publisher  # noqa: E402

PASS, FAIL, WARN, NOT_PROVED = "PASS", "FAIL", "WARN", "NOT PROVED"


@dataclass
class Check:
    name: str
    status: str
    summary: str
    detail: list[str] = field(default_factory=list)
    blocking: bool = True


@dataclass
class Result:
    ok: bool
    ref: str
    slug: str | None
    checks: list[Check]
    output: str | None
    counts: dict
    report: str


def _package(issuer):
    return PUBLISHERS[issuer][0].rsplit(".", 1)[0]


def _gate(doc, data, body, issuer=None):
    # JMLSG's layout carries no footnote/furniture declarations of the kind the layout-aware checks read: its writer
    # (sources.jmlsg.ingest) runs the gate without one, and so does this
    problems = check_guidance_document(body, data, doc.scheme, None if issuer == "jmlsg" else doc.layout, doc.numbered_paragraphs)
    return Check("gate", FAIL if problems else PASS, f"{len(problems)} problem(s)" if problems else "no problem", problems)


def _poppler(issuer, doc, pdf, data, body):
    import shutil

    if shutil.which("pdftotext") is None:
        return Check("poppler", FAIL, "pdftotext is not installed: the check did not run")
    if issuer == "fca":
        from sources.fca_guidance.tests.order_check import order_problems

        bad = order_problems(body, doc, pdf)
        declared = set(doc.layout.block_order_pages)  # figure pages whose boxes are read whole: declared, so expected
        unexpected = {p: w for p, w in bad.items() if p not in declared}
        stale = sorted(declared - set(bad))
        detail = [f"page {p}: {words}" for p, words in sorted(unexpected.items())]
        detail += [f"declared block_order_page {p} now reads in order: remove the declaration" for p in stale]
        return Check("poppler", FAIL if detail else PASS,
                     f"{len(detail)} page(s) differ from poppler's -layout reading order" if detail else
                     f"every page in poppler's -layout reading order ({len(declared)} declared figure page(s))", detail)
    if issuer == "jmlsg":
        from sources.jmlsg.order_check import order_problems

        bad = order_problems(body, doc, pdf)
        declared = set(doc.layout.cell_order_pages) | set(body.cell_read_pages)  # table and figure pages poppler orders differently: declared, or read by cell
        unexpected = {p: w for p, w in bad.items() if p not in declared}
        stale = sorted(set(doc.layout.cell_order_pages) - set(bad))
        detail = [f"page {p}: {words}" for p, words in sorted(unexpected.items())]
        detail += [f"declared cell_order_page {p} now reads in order: remove the declaration" for p in stale]
        return Check("poppler", FAIL if detail else PASS,
                     f"{len(detail)} page(s) differ from poppler's -layout reading order" if detail else
                     f"every page in poppler's -layout reading order ({len(declared)} declared table/figure page(s))", detail)
    from scripts import diff_guidance_vs_poppler as diff

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = diff.compare(doc, issuer, pdf, data)
    lines = [l for l in out.getvalue().splitlines() if l.strip()]
    summary = next((l.strip() for l in reversed(lines) if l.startswith("SUMMARY")), "")
    return Check("poppler", FAIL if rc else PASS, summary or ("unexplained differences" if rc else "agrees word for word, in order"),
                 [l for l in lines if l.startswith(("[", "table", "paragraph number", "  "))][:30] if rc else [])


def _sections(issuer, doc, pdf, body):
    variants = None
    if issuer == "fca":
        from sources.fca_guidance.section_variants import SECTION_TITLE_VARIANTS

        variants = SECTION_TITLE_VARIANTS.get(doc.slug)
    if issuer in ("esma", "eba"):
        import importlib

        variants = importlib.import_module(f"sources.{issuer}.section_variants").SECTION_TITLE_VARIANTS.get(doc.slug)
    unlisted = ()
    if issuer == "jmlsg":
        from sources.jmlsg.section_variants import SECTION_TITLE_VARIANTS, UNLISTED

        variants, unlisted = SECTION_TITLE_VARIANTS.get(doc.slug), UNLISTED.get(doc.slug, ())
    res = check_document_sections(pdf, body, doc.scheme, doc.layout.first_page, doc.layout.last_page, variants, unlisted,
                                  getattr(doc, "declared_sections", ()))
    if res.problems:
        return Check("sections", FAIL, f"{len(res.problems)} section(s) differ from the PDF's {res.source}", res.problems)
    if res.source is None and res.unreadable:
        return Check("sections", NOT_PROVED, "the PDF's outline or contents page could not be read: NOT PROVED", res.unreadable)
    if res.source is None:
        return Check("sections", NOT_PROVED, "the PDF has no outline or contents page to compare against: NOT PROVED")
    if res.compared == 0:  # a source was found but nothing was compared against it: that proves nothing
        return Check("sections", NOT_PROVED, f"the PDF's {res.source} was found but 0 sections were compared: NOT PROVED")
    if res.unreadable:  # a source was found, but part of the read failed: said, not failed
        print(f"WARNING sections: {len(res.unreadable)} read error(s): {res.unreadable[:3]}", file=sys.stderr)
    return Check("sections", PASS, f"{res.compared} top-level entries of the PDF's {res.source} are headings of the parse, in order, and "
                                   f"every listed heading the parse found, at any level, is carried by a served unit")


_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")


def _metadata(doc, data, pdf):
    d = data.get("document") or {}
    problems = []
    for key in ("issuer", "reference", "title", "doc_type", "legal_weight", "language", "version", "source_url",
                "landing_url", "sha256", "text_sha256"):
        if not d.get(key):
            problems.append(f"document.{key} is empty")
    life = d.get("lifecycle") or {}
    for key in ("status", "status_as_of", "published"):
        if not life.get(key):
            problems.append(f"document.lifecycle.{key} is empty")
    for key in ("status_as_of", "published", "applies_from"):
        if life.get(key) and not _DATE.match(str(life[key])):
            problems.append(f"document.lifecycle.{key} {life[key]!r} is not an ISO date")
    if not (d.get("licence") or {}).get("terms"):
        problems.append("document.licence.terms is empty")
    if d.get("sha256") != hashlib.sha256(Path(pdf).read_bytes()).hexdigest():
        problems.append("document.sha256 is not the sha256 of the PDF parsed")
    return Check("metadata", FAIL if problems else PASS, f"{len(problems)} problem(s)" if problems else "document block complete", problems)


def _landing(issuer, doc, pdf, data):
    import shutil
    import subprocess

    if shutil.which("pdftotext") is None:
        return Check("landing", WARN, "pdftotext is not installed: not run", blocking=False)
    lay = doc.layout
    mode = ["-layout"] if issuer in ("esma", "fca") else []
    if issuer == "eba":
        # EBA's reference is poppler's plain reading, which the committed fixtures hold with the declared exclusions
        # removed; the live raw text is used here, so extras in the reference (headings, footnotes) are tolerated
        pass
    raw = subprocess.run(["pdftotext", *mode, "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    markers = lay.block_markers if issuer == "esma" else ()
    ref = read_reference(raw, markers)
    served, units = served_stream(data, bullet_digit_keys=issuer == "esma", drop=("|", *markers) if issuer == "esma" else ())
    options = fca_documents.landing_options(doc.slug) if issuer == "fca" else {}
    result = check_landing(served, units, ref, block_gaps=issuer == "esma", at=align(served, ref), **options)
    n = len(result.problems)
    return Check("landing", WARN if n else PASS,
                 f"{n} warning(s); {result.starts_checked} of {result.units} unit starts located" if n else
                 f"{result.starts_checked} of {result.units} unit starts located, no warning", result.problems, blocking=False)


def _counts(data):
    arts = data.get("articles") or []
    paras = [p for a in arts for p in a.get("paragraphs", [])]

    def points(ps):
        return sum(1 + points(q.get("sub_points") or []) for q in ps)

    return {"sections": len(arts), "paragraphs": len(paras), "points": sum(points(p.get("points") or []) for p in paras)}


def render(ref, doc, checks, output, counts, retrieved_at) -> str:
    failed = [c for c in checks if c.blocking and c.status == FAIL]
    unproved = [c for c in checks if c.status == NOT_PROVED]
    verdict = "FAIL" if failed else ("PASS (" + ", ".join(f"{c.name} NOT PROVED" for c in unproved) + ")" if unproved else "PASS")
    lines = [f"# Guidance ingest report: {doc.reference if doc else ref}", "",
             f"**Result: {verdict}**" + (f"  ·  output: `{output}`" if output else "  ·  no output written"), "",
             f"{doc.title if doc else ''}".strip(), "",
             "| check | kind | result | |", "|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c.name} | {'blocking' if c.blocking else 'advisory'} | {c.status} | {c.summary} |")
    if counts:
        lines += ["", f"Counts: {counts['sections']} sections, {counts['paragraphs']} paragraphs, {counts['points']} points."]
    for c in checks:
        if c.detail:
            lines += ["", f"## {c.name}: {'every item' if len(c.detail) <= 25 else 'first 25 of ' + str(len(c.detail))}", ""]
            lines += [f"- {d[:300]}" for d in c.detail[:25]]
    return "\n".join(lines) + "\n"


def run(ref, *, pdf=None, out_dir=None, report=None, force=False) -> Result:
    found = _publisher(ref.split(",", 1)[0].strip())
    checks: list[Check] = []
    if found is None:
        text = render(ref, None, [Check("resolve", FAIL, "no publisher registers this reference")], None, None, None)
        if report:
            Path(report).write_text(text, encoding="utf-8")
        return Result(False, ref, None, [Check("resolve", FAIL, "no publisher registers this reference")], None, {}, text)
    issuer, doc = found
    pkg = _package(issuer)
    fetch_mod, export_mod, ingest_mod = (import_module(f"{pkg}.{m}") for m in ("fetch", "export", "ingest"))
    out_dir = Path(out_dir) if out_dir else OUTPUT_DIR / "guidance" / issuer
    target = out_dir / f"{doc.slug}.json"
    retrieved_at, data, body, output, counts = None, None, None, None, {}
    try:
        if pdf is None:
            pdf = fetch_mod.fetch(doc, force=force)
            retrieved_at = fetch_mod.read_meta(doc).get("retrieved_at")
        pdf = Path(pdf)
        data, body = export_mod.build(pdf, doc, retrieved_at)
        counts = _counts(data)
        for make in (lambda: _gate(doc, data, body, issuer), lambda: _poppler(issuer, doc, pdf, data, body),
                     lambda: _sections(issuer, doc, pdf, body), lambda: _metadata(doc, data, pdf)):
            try:
                checks.append(make())
            except Exception as error:  # a check that crashed did not pass
                checks.append(Check("check", FAIL, f"{type(error).__name__}: {error}"))
        try:
            checks.append(_landing(issuer, doc, pdf, data))
        except Exception as error:
            checks.append(Check("landing", WARN, f"did not run: {type(error).__name__}: {error}", blocking=False))
    except Exception as error:
        checks.append(Check("fetch/parse", FAIL, f"{type(error).__name__}: {error}"))
    ok = not any(c.blocking and c.status == FAIL for c in checks)
    if ok:
        written = ingest_mod.write_output(doc, pdf, out_dir, retrieved_at)
        if written["status"] == "ok":
            output = written["path"]
        else:
            ok = False
            checks.append(Check("write", FAIL, written["status"], [written["error"] or ""]))
    else:
        from sources.eba.ingest import _remove

        _remove(target)  # as every ingest: a failed run leaves no previous output standing
    text = render(ref, doc, checks, output, counts, retrieved_at)
    if report:
        Path(report).write_text(text, encoding="utf-8")
    return Result(ok, ref, doc.slug, checks, output, counts, text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("reference")
    ap.add_argument("--report", default="report.md")
    ap.add_argument("--pdf", help="parse this PDF instead of fetching (no network)")
    ap.add_argument("--out-dir", help="write the output JSON here instead of output/guidance/<publisher>/")
    ap.add_argument("--force", action="store_true", help="fetch again even if the PDF is cached")
    args = ap.parse_args(argv)
    result = run(args.reference, pdf=args.pdf, out_dir=args.out_dir, report=args.report, force=args.force)
    print(result.report)
    # a check that could not prove what it checks is not a pass: exit non-zero (the output is still written)
    return 0 if result.ok and not any(c.status == NOT_PROVED for c in result.checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
