---
name: eurlex-query
description: Use this whenever answering a question about the content of a parsed EU regulation (MiCA/DORA/GDPR/PSD2, or any future one added to output/*.json) — "how is X defined", "where is Y used", "tell me about Z", citation lookups, or any question that should be answered from the actual regulation text rather than general knowledge. Trigger on "how is [term] defined", "what does [regulation] say about", "where is [term] used", "find the article about", "cite the provision on", or any factual question about MiCA/DORA/GDPR/PSD2 content. For a UK statutory instrument (output/uk/), read its JSON directly — this tool doesn't index that directory.
---

# Querying Parsed EUR-Lex Regulations

`common/query.py` is a CLI query tool over every `output/*.json` file. It has three distinct commands with different confidence levels — use the right one, don't default to `search` for everything.

It indexes the top-level EU regulation outputs only — not `output/secondary/` (37 MiCA Level 2 instruments) and not `output/uk/` (the three UK statutory instruments: Payment Services Regulations 2017, Electronic Money Regulations 2011, Money Laundering Regulations 2017). For a UK document, read its JSON directly instead of going through this tool.

> **Citing provisions.** Read the `label` field. The dataclass names
> (`Article`, `Paragraph`, `Point`, `Annex`) are EUR-Lex-flavoured and are *not* the legally correct words for
> UK material — what this codebase calls an `Article` is a *regulation* in a
> UK statutory instrument and a *section* in a UK Act. `label` carries the
> correct citation for every jurisdiction (`"regulation 5(1)(a)"`,
> `"section 21(2)"`, `"Article 5(1)(a)"`). Never build a citation from the
> class name.

## Three commands, not one generic search

**1. `define <term>` — glossary lookup.** Use for "how is X defined" questions. Matches the canonical term or any alias (e.g. "DLT" resolves to "distributed ledger technology"); an exact match wins, and a variant, short-form or typo match says so in `result.matched`. Near-100% precision — if it returns a result, that's the actual legal definition with its citation.

```bash
.venv/bin/python -m common.query define crypto-asset
.venv/bin/python -m common.query define DLT --regulation mica
```

**2. `usages <term>` — every citation where a defined term is actually used.** Use for "where is X used" / "which articles mention Y" questions about a *known defined term*. Backed by the already-verified `terms_used` tagging (stemmed, self-reference-excluded) — not a fresh text search, so it's exact, not fuzzy.

```bash
.venv/bin/python -m common.query usages consent --regulation gdpr
```

**3. `search <query> [<query> ...] --limit N` — full-text search (SQLite FTS5).** Use for thematic/conceptual questions where the answer isn't a single defined term — e.g. "tell me about safeguarding". **Do the query expansion yourself before calling this** — pass multiple candidate phrasings as separate arguments, not just the user's literal words. The tool ORs whatever it's given and ranks/dedupes; it does no expansion on its own.

```bash
# Bad: only searches the literal word "safeguarding", misses articles that
# use different vocabulary for the same concept.
.venv/bin/python -m common.query search "safeguarding" --regulation mica

# Good: expand into related EU-financial-regulation vocabulary first.
.venv/bin/python -m common.query search "safeguarding" "segregation of client funds" "custody" "protection of client assets" --regulation mica --limit 10
```

## How to decide which command to use

1. Is the question "how is X defined"? → `define`. If it returns nothing, the term isn't in this regulation's own glossary (try without `--regulation` to check other loaded regulations, or fall back to `search`).
2. Is the question about where a *known* defined term is used? → `usages`.
3. Everything else (thematic, "tell me about", "what does the regulation say about") → `search`, with query expansion done by you first. Think about what vocabulary the *regulation itself* would actually use, not just the user's phrasing — EU legislative drafting has its own conventions (e.g. GDPR says "processing", not "handling"; MiCA says "crypto-asset service provider", not "exchange").

## Output

All three commands print JSON to stdout: a list of `{regulation, citation_id, article_number, article_title, ...}` objects (plus `snippet` for `search`, plus the full definition fields for `define`). `citation_id` is the stable citation string (e.g. `003.001.point_5` = Article 3, paragraph 1, point 5) — use it to look up the full text in the corresponding `output/<regulation>.json` if you need more than the snippet.

## Scope and limits

- Only searches regulations that have an `output/<name>.json` file. Check `output/*.json` if unsure what's loaded.
- `define`/`usages` only work for regulations that have their own "Definitions" article — some short delegated/implementing acts don't; `search` still works regardless.
- This loads and re-indexes everything fresh on every invocation (a few dozen ms) — there's no persistent index to go stale, but also nothing to reuse across calls within one session; that's fine at the current corpus size.
- No semantic/vector search. If `search` with reasonable query expansion still doesn't surface something, say so rather than guessing — don't synthesize an answer the regulation doesn't actually contain.
