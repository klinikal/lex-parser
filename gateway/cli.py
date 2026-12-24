"""One CLI over the gateway, replacing the three per-source entry-point
scripts (scripts/ingest_cli.py, scripts/ingest_uk_cli.py,
sources/fca/scripts/lookup.py — all of which keep working; this is
additive).

JSON envelope on stdout for every outcome, success or failure. Exit code
is 0 only when status is "ok", so a shell caller can branch on the exit
code alone — the same convention scripts/ingest_cli.py already uses.

    .venv/bin/python -m gateway.cli get "COBS 4.12A.1"
    .venv/bin/python -m gateway.cli search safeguarding custody --limit 5
"""

import argparse
import json
import sys

from gateway import index, verbs


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="gateway",
        description=(
            "Gateway to primary legal text: EU, UK, Swedish, Dutch, Irish, Canadian and "
            "Australian legislation, the FCA Handbook, FFFS rules, and regulator guidance "
            "(EBA, ESMA, FCA, JMLSG)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_get = sub.add_parser("get", help="fetch cached provisions for a reference")
    p_get.add_argument("ref")
    p_get.add_argument("--source", help="skip auto-detection (eu, uk, guidance, fca, se, ca, au, ie, nl)")
    p_get.add_argument(
        "--granularity",
        choices=("provision", "document"),
        default="provision",
        help="'document' also returns the rich tree where the source has one",
    )
    p_get.add_argument(
        "--limit",
        type=int,
        default=None,
        help="0 returns everything; N returns N. Omit and an oversized "
        "document is gated with status 'too_large' rather than truncated.",
    )
    p_get.add_argument("--offset", type=int, default=0, help="skip this many provisions")
    p_get.add_argument("--jurisdiction", action="append", help="choose between acts that share a name (uk, ie, ...); repeatable")
    p_get.add_argument(
        "--provision",
        help="narrow to one provision by citation id or printed label, "
        "e.g. --provision 006.001 or --provision 'Article 6(1)'",
    )

    p_search = sub.add_parser("search", help="full-text search across every cached source")
    p_search.add_argument("queries", nargs="+", help="multiple queries are ORed; expansion is yours to do")
    p_search.add_argument("--source", action="append", help="one source; repeat it to search several")
    p_search.add_argument("--limit", type=int, default=verbs.defaults.LIMIT)
    p_search.add_argument("--document", action="append", help="one reference, as get takes it; repeat it to search several documents only")
    p_search.add_argument("--jurisdiction", action="append", help="a jurisdiction name or short code (uk, eu, se, ...); repeatable")
    p_search.add_argument("--issuer", action="append", help="a guidance publisher (eba, esma, fca, jmlsg); repeatable")

    for facet in ("instrument", "firm_type", "topic"):
        p_search.add_argument(f"--{facet.replace('_', '-')}", dest=facet, action="append",
                              help=f"a guidance {facet.replace('_', ' ')} tag (see `catalogue`); repeatable")
    p_search.add_argument("--layer", action="append", help="legislation, rules or guidance; repeatable")
    p_search.add_argument("--mode", choices=verbs.MODES, help="'auto': a citation, else the exact phrase, else every word, else the prefix match, else a citation inside the "
                          "question, a spelling correction, a ranked looser match; result.answered_by says which. Default: today's search.")

    p_cat = sub.add_parser("catalogue", help="what guidance is held: reference, title, about, tags, and the tag vocabulary")
    for facet in ("instrument", "firm_type", "topic"):
        p_cat.add_argument(f"--{facet.replace('_', '-')}", dest=facet, action="append", help=f"filter by {facet.replace('_', ' ')} tag; repeatable")

    p_define = sub.add_parser("define", help="glossary lookup: exact term first, then variants, short or long forms and typos (result.matched says which)")
    p_define.add_argument("term")
    p_define.add_argument("--source")
    p_define.add_argument("--document", action="append", help="one whole-document reference; repeatable")
    p_define.add_argument("--jurisdiction", action="append", help="a jurisdiction name or short code; repeatable")

    p_validate = sub.add_parser("validate", help="check a citation exists, and optionally a quote")
    p_validate.add_argument("citation")
    p_validate.add_argument("--quote")
    p_validate.add_argument("--source")
    p_validate.add_argument("--jurisdiction", action="append", help="choose between acts that share a name (uk, ie, ...); repeatable")
    p_validate.add_argument(
        "--provision",
        help="the provision the quote is claimed to come from (id or label). "
        "Without it an EU/UK quote is checked against the WHOLE document, "
        "and result.scope says which check ran.",
    )

    p_ingest = sub.add_parser(
        "ingest",
        help="fetch and cache (network for eu/uk/fca, may be slow; se reads the local mirror)",
    )
    p_ingest.add_argument("ref")
    p_ingest.add_argument("--source")
    p_ingest.add_argument("--force", action="store_true")

    p_reindex = sub.add_parser(
        "reindex", help="bring the index (output/.index/lex.sqlite) up to date with output/; it is rebuilt on demand anyway"
    )
    p_reindex.add_argument("--full", action="store_true", help="drop the index and rebuild it from nothing")

    p_sources = sub.add_parser("sources", help="which sources exist and which verbs each answers")
    p_sources.add_argument("--source", help="also list this source's documents with their facts")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)

    if args.command == "get":
        result = verbs.get(
            args.ref,
            source=args.source,
            granularity=args.granularity,
            limit=args.limit,
            offset=args.offset,
            provision=args.provision,
            jurisdiction=args.jurisdiction,
        )
    elif args.command == "search":
        source = args.source[0] if args.source and len(args.source) == 1 else args.source
        result = verbs.search(
            args.queries, source=source, limit=args.limit,
            document=args.document, jurisdiction=args.jurisdiction, issuer=args.issuer, layer=args.layer, mode=args.mode,
            instrument=args.instrument, firm_type=args.firm_type, topic=args.topic,
        )
    elif args.command == "catalogue":
        result = verbs.catalogue(instrument=args.instrument, firm_type=args.firm_type, topic=args.topic)
    elif args.command == "define":
        result = verbs.define(args.term, source=args.source, document=args.document, jurisdiction=args.jurisdiction)
    elif args.command == "validate":
        result = verbs.validate(
            args.citation, quote=args.quote, source=args.source, provision=args.provision, jurisdiction=args.jurisdiction
        )
    elif args.command == "ingest":
        result = verbs.ingest(args.ref, source=args.source, force=args.force)
    elif args.command == "reindex":
        result = index.reindex(full=args.full)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["indexed"] else 1
    else:
        result = verbs.list_sources(args.source)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["status"] == "ok":
        return 0
    if result["status"] == "partial":
        skipped = len((result.get("result") or {}).get("skipped") or [])
        print(
            f"partial: {skipped} document(s) not read, see result.skipped",
            file=sys.stderr,
        )
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
