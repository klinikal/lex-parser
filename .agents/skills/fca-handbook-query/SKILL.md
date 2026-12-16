---
name: fca-handbook-query
description: Use this whenever answering a question about FCA Handbook rules or guidance (COBS, PRIN, SYSC, or any other sourcebook) — citation lookups ("what does COBS 4.12A.1 say"), thematic questions ("what does the Handbook say about restricted mass market investments"), or verifying a citation/quote an agent produced before treating it as fact. Trigger on "what does [COBS/PRIN/SYSC ...] say", "FCA rule on", "Handbook provision", "cite the FCA rule for", or any factual question about FCA Handbook content. Any chapter can be looked up with an API key; the default crawl scope is COBS 4 and all of CASS (sources/fca/scope.py). A citation outside the cached chapters goes live to the API via lookup/validate; the gateway returns not_cached until it is ingested. FCA guidance PDFs (FG/PS/CP) are a different source.
---

# Querying the FCA Handbook API

`sources/fca/` is a self-contained client for the live FCA Handbook API (`https://api.handbook.fca.org.uk`) — not a parser like `sources.eu`/`sources.uk`, since this API already returns structured JSON. Full reference: `sources/fca/README.md`.

Get an API key from the FCA and put it in `.env` as `FCA_HANDBOOK_API_TOKEN` (see `.env.example`); with it you can look up and cache any part of the Handbook. Without it, every call below raises `FcaAuthError`. This module reads the Handbook API only; FCA guidance PDFs (FG/PS/CP) are the separate `sources/fca_guidance/` source.

## Three operations, not one generic tool

**1. Citation lookup — you know the exact provision.** One API call (or a free cache hit), no tree walk needed — `chapter_id` is derivable from the citation itself.

```bash
.venv/bin/python sources/fca/scripts/lookup.py "COBS 4.12A.1"
```

Or from Python: `sources.fca.lookup.lookup("COBS 4.12A.1")` — pass `timeline_date="YYYY-MM-DD"` for a point-in-time version (always fetched live, never cached — see the README's "Cache and dated lookups" section for why).

**2. Thematic search — you don't know the exact citation.** Full-text search (SQLite FTS5) over whatever's currently crawled and cached.

```python
from sources.fca.query import search
search("restricted mass market investments", "high-risk investments")  # multiple queries OR'd — do query expansion yourself, same contract as common/query.py
```

Only searches what's been crawled; the default crawl scope is COBS 4 and all of CASS (see `sources/fca/scope.py`). If search comes back empty for a citation you'd expect to exist, the chapter probably isn't crawled yet: fall back to citation lookup (which crawls-and-caches on demand) or `sources.fca.crawl.crawl_chapter("cobs<N>")` to pull a whole chapter first.

**3. Validate a citation/quote before treating it as fact.** Use this before marking an FCA Handbook claim `[verified]` in any downstream note or answer.

```python
from sources.fca.validate import check_citation
check_citation("COBS 4.12A.1", quote="require that any financial promotion relating to a restricted mass market investment includes a prescribed form of risk warning")
# -> {"citation": ..., "exists": True, "quote_found": True, "provision": {...}}
```

`exists=False` means the citation genuinely doesn't resolve (a real API failure — auth, rate limit, server error — raises instead of silently reporting `False`, so a `False` here is trustworthy). `quote_found` is a normalized-whitespace substring check on the HTML-stripped, entity-decoded provision text — not fuzzy, so a paraphrase correctly fails; only a near-verbatim quote passes.

## How to decide which to use

1. Exact citation known (e.g. from a cross-reference in another provision, or the user named it)? → **lookup**.
2. Thematic/conceptual question, no citation in hand? → **search**, with query expansion done by you first (think about FCA drafting vocabulary — e.g. "risk warning" and "financial promotion" are terms of art, not just the user's phrasing).
3. About to assert a citation or quote as fact? → **validate**, always, before the claim ships.

## Output shape

`lookup` and the items inside `search`'s results carry `ProvisionName`, `ProvisionType` (Rule/Guidance), `Content` (HTML), `SectionName`, `ChapterName`, `SourcebookName`, `HandbookTreeHierarchy` — cite `ProvisionName` (e.g. "COBS 4.12A.1"), it's the real Handbook citation, not an internal id.

## Scope and limits

- Only Handbook provisions (`get_latest_handbook_provisions`) are built — Technical Standards and Glossary exist on the API but aren't wired up yet.
- The default crawl scope is COBS 4 and all of CASS; widen it in `scope.py`. A citation in any other chapter still works via `lookup` or `check_citation` (they fetch and cache that one chapter on demand, one API call). `search` only covers what is already cached. The gateway never fetches on `get`/`validate`: it returns `not_cached` with the hint to run `ingest`.
- A full-Handbook mirror is a documented, not-yet-run playbook (`sources/fca/README.md`'s "Full Handbook mirror" section) — don't casually trigger it; it's ~8+ minutes of deliberate crawling.
