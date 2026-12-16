"""Full-text search over whatever's cached under output/fca/.

Deliberately separate from common/query.py.
common/query.py's FTS iterator assumes the EU/UK recital/article/
paragraph/point tree; FCA's cache is a flat per-chapter provision list,
a different enough shape that bending one iterator to cover both isn't
worth the risk to the well-tested existing tool for a single pilot
sourcebook. Same "rebuild in-memory per call, never stale" reasoning:
the corpus is small and this can never serve an answer against a
regenerated cache file that's since changed.
"""

import html
import json
import re
import sqlite3

from sources.fca.crawl import FCA_CACHE_DIR

_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(html_text: str) -> str:
    """Strip tags and decode entities (&amp;, &nbsp;, etc.) — a genuine
    plain-text quote containing an entity-decoded character (e.g. "&")
    must still substring-match against this output, not just the raw
    entity spelling."""
    without_tags = _TAG_RE.sub(" ", html_text or "")
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def _iter_cached_provisions():
    for path in sorted(FCA_CACHE_DIR.glob("*/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for p in data.get("provision", []):
            yield (
                p.get("ProvisionName"),
                p.get("ProvisionType"),
                p.get("SourcebookName"),
                p.get("ChapterName"),
                p.get("SectionName"),
                strip_html(p.get("Content", "")),
            )


def _build_fts_index():
    con = sqlite3.connect(":memory:")
    con.execute(
        """
        CREATE VIRTUAL TABLE units USING fts5(
            provision_name UNINDEXED,
            provision_type UNINDEXED,
            sourcebook UNINDEXED,
            chapter UNINDEXED,
            section UNINDEXED,
            text
        )
        """
    )
    con.executemany(
        "INSERT INTO units (provision_name, provision_type, sourcebook, chapter, section, text) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        list(_iter_cached_provisions()),
    )
    return con


def search(*queries: str, limit: int = 20) -> list[dict]:
    """Full-text search across every cached provision's text. Takes
    multiple query strings (query expansion is the caller's job, same
    contract as common/query.py.search) and ORs them, ranked by FTS5
    relevance."""
    if not queries:
        return []
    con = _build_fts_index()
    # Embedded double quotes must be escaped (doubled) inside an FTS5
    # quoted phrase, same fix as common/query.py — an unescaped `"` in
    # the query produces invalid FTS5 syntax and raises OperationalError.
    match_expr = " OR ".join(f'"{q.replace(chr(34), chr(34) * 2)}"' for q in queries)
    rows = con.execute(
        "SELECT provision_name, provision_type, sourcebook, chapter, section, "
        "snippet(units, 5, '[', ']', '...', 20) "
        "FROM units WHERE units MATCH ? ORDER BY rank LIMIT ?",
        (match_expr, limit),
    ).fetchall()
    return [
        {
            "provision_name": r[0],
            "provision_type": r[1],
            "sourcebook": r[2],
            "chapter": r[3],
            "section": r[4],
            "snippet": r[5],
        }
        for r in rows
    ]
