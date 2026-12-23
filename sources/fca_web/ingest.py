"""Fetch, parse, check, write one FCA web page. A page that fails the check goes to `_failed/`, never to the served folder.

    .venv/bin/python -m sources.fca_web.ingest all [--force]
"""

import json
import sys
import urllib.request
from datetime import datetime, timezone

from common import guidance_tags
from common.atomic import kept_existing, write_gated_json, write_json_atomic, write_text_atomic
from common.fetching import with_retry
from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.fca_web.check import problems
from sources.fca_web.documents import DOCUMENTS, LICENCE, UnresolvableReference, WebDocument, resolve
from sources.fca_web.parse import parse, text_sha256

# These pages say what the FCA found or expects; none makes a rule or is issued as formal guidance.
LEGAL_WEIGHT = "non_binding"
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


def build(html: str, doc: WebDocument, retrieved_at: str | None = None) -> dict:
    page = parse(html)
    dates = page["dates"]
    return {
        "document": {
            "issuer": "FCA", "reference": doc.reference, "title": page["title"], "doc_type": doc.doc_type,
            "legal_weight": LEGAL_WEIGHT, "language": "en", "tags": guidance_tags.as_block(doc.tags),
            "version": f"last updated {dates['modified']}",
            "lifecycle": {
                "status": "published", "status_as_of": (retrieved_at or "")[:10] or None,
                "published": dates["created"], "published_precision": "day",
                "published_source": "the page's own creation stamp, which can be some days before it went live",
                "last_updated": dates["modified"], "page_updates": dates["updates"],
                "supersedes": [], "superseded_by": [],
            },
            "source_url": doc.url, "landing_url": doc.url, "retrieved_at": retrieved_at,
            # of the served text: the raw page differs on every fetch
            "text_sha256": text_sha256(page), "licence": dict(LICENCE),
        },
        "articles": page["articles"], "footnotes": {}, "extraction": page["extraction"],
    }


def ingest(reference: str, force: bool = False) -> dict:
    try:
        doc = resolve(reference)
    except UnresolvableReference as error:
        return {"status": "error", "id": None, "path": None, "error": str(error)}
    source = SOURCE_DIR / "fca_web" / f"{doc.slug}.html"
    meta = source.with_suffix(".meta.json")
    target = OUTPUT_DIR / "guidance" / "fca_web" / f"{doc.slug}.json"
    try:
        if force or not source.exists():
            request = urllib.request.Request(doc.url, headers={"User-Agent": _USER_AGENT})

            def download():
                with urllib.request.urlopen(request, timeout=60) as response:
                    return response.read().decode("utf-8")

            html = with_retry(download)
            parse(html)  # an error or consent page is refused before it is cached
            write_text_atomic(source, html)
            write_json_atomic(meta, {"source_url": doc.url, "retrieved_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ")}, trailing_newline=True)
        html = source.read_text(encoding="utf-8")
        data = build(html, doc, json.loads(meta.read_text())["retrieved_at"] if meta.exists() else None)
        found = problems(html, data)
        written = write_gated_json(target.parent, doc.slug, data, found)
        if found:
            return {"status": "incomplete", "id": doc.slug, "path": str(written), "error": "; ".join(found),
                    **kept_existing(target.parent, doc.slug)}
    except Exception as error:
        return {"status": "error", "id": doc.slug, "path": None, "error": f"{type(error).__name__}: {error}"}
    return {"status": "ok", "id": doc.slug, "path": str(target), "error": None}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--force"]
    results = [ingest(r, "--force" in sys.argv) for r in (DOCUMENTS if args == ["all"] else args)]
    for r in results:
        print(r["status"], r["id"], r["error"] or "")
    sys.exit(any(r["status"] != "ok" for r in results))
