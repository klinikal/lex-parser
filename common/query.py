"""Query tool for parsed EUR-Lex regulation JSON — three distinct lookups,
not one generic "search", because they carry different confidence levels
and shouldn't be blended:

  define <term>          -- exact glossary lookup (Definition.term/aliases).
                             Near-100% precision, no ranking.
  usages <term>          -- every citation where a defined term is actually
                             used, backed directly by the already-verified
                             terms_used field. Also exact, not fuzzy.
  search <query> [...]   -- full-text search (SQLite FTS5) across every
                             EU gateway unit in top-level output files, for
                             anything that isn't a known defined term (e.g.
                             "safeguarding"). Takes MULTIPLE query strings on
                             purpose: query expansion is the caller's job
                             (an agent expanding "safeguarding" into
                             "safeguarding", "segregation of client funds",
                             "custody", ...), not this tool's — it just ORs
                             whatever it's given and ranks/dedupes hits.

Loads every output/*.json file fresh on each run rather than maintaining a
persistent index — the corpus is small enough (a few MB) that rebuilding an
in-memory FTS5 index per invocation costs a fraction of a second, and it
means the query tool can never serve a stale answer against a regenerated
JSON output file.
"""

import argparse
import json
import sqlite3
import sys

from common.paths import OUTPUT_DIR
from gateway.adapters import eu


def _load_all_regulations():
    """regulation slug -> parsed JSON dict, for every top-level *.json in output/."""
    regs = {}
    for path in sorted(OUTPUT_DIR.glob("*.json")):
        regs[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return regs


def _groups(data):
    for recital in data.get("recitals", []):
        yield "recitals", recital, None, "Recital"
    for article in data.get("articles", []):
        yield "articles", article, article["number"], article["title"]
    for annex in data.get("annexes", []):
        yield "annexes", annex, None, annex["title"]


def _tagged_nodes(node):
    # A tag covers both the lead and the closing text of its original node.
    if node.get("terms_used"):
        yield node
    for key in ("paragraphs", "points", "sub_points", "parts", "items"):
        for child in node.get(key, []):
            yield from _tagged_nodes(child)


def _iter_citable_units(regs):
    """Join gateway units to the containing article or annex by exact field owner."""
    for reg, data in regs.items():
        units, owners = eu._build(data, reg, None)
        metadata = {}
        for key, group, number, title in _groups(data):
            for where, _ in eu._fields({key: [group]}):
                if where in owners:
                    metadata[owners[where]] = number, title
        for unit in units:
            number, title = metadata[unit["id"]]
            yield reg, unit["id"], number, title, unit["text"]


def _build_fts_index(regs):
    con = sqlite3.connect(":memory:")
    con.execute(
        """
        CREATE VIRTUAL TABLE units USING fts5(
            regulation UNINDEXED,
            citation_id UNINDEXED,
            article_number UNINDEXED,
            article_title UNINDEXED,
            text
        )
        """
    )
    con.executemany(
        "INSERT INTO units (regulation, citation_id, article_number, article_title, text) "
        "VALUES (?, ?, ?, ?, ?)",
        _iter_citable_units(regs),
    )
    return con


def define(term, regulation=None):
    """Exact glossary lookup — matches a term or any of its aliases."""
    regs = _load_all_regulations()
    term_l = term.lower()
    results = []
    for reg, data in regs.items():
        if regulation and reg != regulation:
            continue
        for d in data.get("definitions", []):
            if d["term"].lower() == term_l or term_l in (a.lower() for a in d["aliases"]):
                results.append({"regulation": reg, **d})
    return results


def usages(term, regulation=None):
    """Every citation where a defined term is actually used, from the
    already-verified terms_used tagging — not a fresh text search.
    """
    regs = _load_all_regulations()
    term_l = term.lower()
    results = []
    for reg, data in regs.items():
        if regulation and reg != regulation:
            continue
        for _, group, number, title in _groups(data):
            for node in _tagged_nodes(group):
                if any(tu["term"].lower() == term_l for tu in node["terms_used"]):
                    results.append({
                        "regulation": reg,
                        "citation_id": node["id"],
                        "article_number": number,
                        "article_title": title,
                    })
    return results


def search(queries, regulation=None, limit=20):
    """Full-text search across every citable unit's text. `queries` is a
    list — the caller (an agent doing query expansion) supplies candidate
    phrasings; this just ORs them and ranks/dedupes.
    """
    regs = _load_all_regulations()
    con = _build_fts_index(regs)
    # Escape embedded double quotes (FTS5's own quoting rule: "" inside a
    # quoted phrase) — otherwise a query containing a literal " produces
    # malformed FTS5 syntax and raises, rather than just not matching.
    match_expr = " OR ".join(f'"{q.replace(chr(34), chr(34) * 2)}"' for q in queries)
    sql = (
        "SELECT regulation, citation_id, article_number, article_title, "
        "snippet(units, 4, '**', '**', '...', 12) "
        "FROM units WHERE units MATCH ?"
    )
    params = [match_expr]
    if regulation:
        sql += " AND regulation = ?"
        params.append(regulation)
    sql += " ORDER BY rank LIMIT ?"
    params.append(limit)
    rows = con.execute(sql, params).fetchall()
    return [
        {
            "regulation": row[0],
            "citation_id": row[1],
            "article_number": row[2],
            "article_title": row[3],
            "snippet": row[4],
        }
        for row in rows
    ]


def _main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_define = sub.add_parser("define", help="exact glossary lookup")
    p_define.add_argument("term")
    p_define.add_argument("--regulation", help="restrict to one regulation slug, e.g. mica")

    p_usages = sub.add_parser("usages", help="every citation using a defined term")
    p_usages.add_argument("term")
    p_usages.add_argument("--regulation", help="restrict to one regulation slug, e.g. mica")

    p_search = sub.add_parser("search", help="full-text search (pass multiple queries for OR)")
    p_search.add_argument("queries", nargs="+")
    p_search.add_argument("--regulation", help="restrict to one regulation slug, e.g. mica")
    p_search.add_argument("--limit", type=int, default=20)

    args = parser.parse_args()

    if args.command == "define":
        result = define(args.term, regulation=args.regulation)
    elif args.command == "usages":
        result = usages(args.term, regulation=args.regulation)
    elif args.command == "search":
        result = search(args.queries, regulation=args.regulation, limit=args.limit)
    else:
        parser.error(f"unknown command {args.command!r}")

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(_main())
