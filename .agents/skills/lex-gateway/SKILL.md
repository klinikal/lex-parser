---
name: lex-gateway
description: Use this whenever a question could be answered by EU legislation, UK legislation, the FCA Handbook, Swedish law or regulator guidance (EBA, ESMA, FCA, JMLSG) and you don't want to pick the source yourself — citation lookups across jurisdictions, a search that should span several sources at once, or verifying a citation/quote before treating it as fact. Trigger on "look up [reference]" without a named source, "search across everything for", "what does the law/Handbook say about", or any question spanning more than one source. For a question already scoped to one source's own content (a known EU regulation's glossary, a UK instrument's usages, a specific FCA chapter), the older per-source skills (eurlex-query, fca-handbook-query) are more precise — see "Which tool" below.
---

# The lex gateway

`gateway/` is one interface over every source this repo knows about — EU
legislation (`sources.eu`), UK legislation (`sources.uk`), the FCA Handbook (`sources/fca`), Swedish
legislation (`sources/se`), and regulator guidance from EBA (`sources/eba`), ESMA (`sources/esma`), the FCA's non-Handbook FG/PS/CP (`sources/fca_guidance`) and JMLSG (`sources/jmlsg`). Five verbs, one JSON envelope, one CLI. Full
reference: `gateway/README.md`.

```bash
.venv/bin/python -m gateway.cli <verb> ...
```

Before relying on a source's answer, read its "Caller traps" stub in `CLAUDE.md` (for example Swedish twin provisions, Canadian and Dutch `status`, Irish `as_made`). One row per source, with authority, gate and status: `docs/sources.md`.

## Which tool: gateway vs. the older per-source skills

- **Don't know (or don't care) which source has the answer** — a
  citation with no named jurisdiction, or a question that should search
  EU + UK + FCA + Sweden + guidance at once → **this skill**, `gateway.cli`.
- **Already scoped to one source and want its deepest/most specific
  tooling** — EU-specific `define`/`usages` against a known
  regulation's own glossary, or FCA chapter-crawling/full-Handbook-mirror
  operations → the `eurlex-query` or `fca-handbook-query` skills
  instead. Those wrap `common/query.py` and `sources/fca/` directly and
  expose operations the gateway doesn't (e.g. `usages`, or crawling a
  whole sourcebook) — the gateway's `search` only spans what's already
  cached, it doesn't fetch.
- Either way, a citation/quote you're about to assert as fact should go
  through `gateway.cli validate` (or `sources.fca.validate.check_citation`)
  before it ships.

## The five verbs

```bash
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114"            # cache-only read, source auto-detected
# An EU CELEX or official citation reaches the cached act under any id ("mica"), via the `celex`
# each parsed EU document records; older outputs without it need `scripts/regen_eu_outputs.py`.
# An EU short name is case-insensitive (`MiCA` reaches `mica`) unless two cached ids differ only by case.
# A UK title is exact (`Financial Services and Markets Act 2000`, `The Payment Services Regulations 2017` reach the cached act), ignoring case and a leading "The"; never a prefix, never when another cached document shares it (sources that record a title; not EU or FCA).
# A `provision` folds case and a leading abbreviation when no exact match exists: `art 59`/`art. 59` reach `Article 59`, `s 21` `section 21`, `reg 5` `regulation 5`; only if exactly one label folds to it (never `Article 5(1)` -> `Article 5`); not Swedish, Dutch or guidance.
# UK instruments are cited as written too: `SI 2026/1219`, `S.I. 2026/1219`, `SI 2026 No. 1219` reach `uksi/2026/1219` (`SSI`, `WSI`, `SR` their own series; not held is `not_cached`). A bare number in `provision` (get, validate; not search) is the instrument's own kind (article, regulation, section, rule), never a schedule; `ambiguous` if two kinds hold it.
# An FCA section or chapter citation (`BCOBS 2.3`, `SYSC 8.1`, `BCOBS 2`) returns the rules inside it in reading order; a section the chapter lacks is `not_found`, with the sections it holds in the hint.
.venv/bin/python -m gateway.cli get "EBA/GL/2022/15, paragraph 14"       # guidance and its points (EBA)
.venv/bin/python -m gateway.cli get "ESMA35-43-3448, paragraph 19(b)"    # ESMA
.venv/bin/python -m gateway.cli get "PS25/12, paragraph 2.1"             # FCA guidance (FG/PS/CP)
.venv/bin/python -m gateway.cli get "JMLSG Part I, paragraph 5.3.12"     # JMLSG
.venv/bin/python -m gateway.cli get "COBS 4.12A.1" --source fca
.venv/bin/python -m gateway.cli search safeguarding custody --limit 20     # spans EU + UK + FCA + Sweden + guidance at once
.venv/bin/python -m gateway.cli search "data transfer" --document gdpr    # inside one document (repeatable)
.venv/bin/python -m gateway.cli search custody --jurisdiction uk           # one jurisdiction: uk, eu, se, nl, ie, ca, au or its name
.venv/bin/python -m gateway.cli search custody --jurisdiction uk --issuer jmlsg   # guidance publisher: eba, esma, fca, jmlsg
.venv/bin/python -m gateway.cli define crypto-asset                        # glossary lookup: exact first, then stated variants and short forms
.venv/bin/python -m gateway.cli validate "mica" --quote "..."              # citation + quote check before asserting as fact
.venv/bin/python -m gateway.cli ingest "Regulation (EU) 2019/2088"         # fetch + parse + cache — the ONLY verb with side effects
.venv/bin/python -m gateway.cli sources                                    # capability discovery: which source answers which verb, how much is cached
```

`get`'s `--limit`/`--offset`: **omitting `--limit` on an oversized
document gates the result (`status: "too_large"`, no provisions
returned) rather than truncating it.** `--limit 0` is the explicit
override for "give me everything"; `--limit N --offset M` pages.
Don't assume a bare `get` gives you a usable partial answer — check
`status` first.

## The envelope contract

Every verb returns exactly these seven keys, always, and never raises:

```json
{"status": "...", "source": "...", "provisions": [], "document": null, "result": null, "error": null, "hint": null}
```

`status` is one of `ok`, `partial`, `not_cached`, `not_found`,
`too_large`, `blocked`, `unsupported`, `not_run`, `error`. The two easiest to
misread as failures when they aren't:

- **`partial`** — a `search`/`define` found hits but some documents were
  unreadable (listed in `result.skipped`). Use the hits, but do not treat
  them as exhaustive.

- **`unsupported`** — the source genuinely doesn't offer that verb
  (FCA has no `define`). Not an error; don't retry, check `sources`
  instead.
- **`not_run`** — a `search` refused before it ran because every query was only common words (the, and, of, to, a, in, or, for, is, with). Nothing was looked for, so it is not `not_found`. `hint` says what to do; `result.ignored_terms` and `result.ignored_queries` name them.
- **`not_cached`** — resolved fine, just not fetched yet. `hint` names
  the exact `ingest` call to run.

Only `status: "error"` (and, for `ingest`, `blocked`) represents an
actual failure. Exit code is `0` for `ok`, `2` for `partial` (a degraded success: use the hits, not as exhaustive; see `result.skipped`) and `1` for everything else.

## Scope and limits

- Guidance results carry `legal_weight`, `lifecycle_status`, title and
  references. Parent headings are units too (article id `h-<n>`, served as `h-<n>-title`; reach them with `get <doc> --limit 0` or `search`). Ids are stable citations. `resolved_document` means a cited division could only be matched
  to the act, not its pinpoint; `resolved` with no label cites the act itself.
  The status is as of the cached document metadata, not a live check. Guidance
  has no `define`.
- The gateway's `search`/`get` only cover what's already cached under
  `output/`. Nothing is fetched except via `ingest`.
- `search` narrows by `--document`, `--jurisdiction`, `--issuer` and `--layer` (repeatable; MCP `document`, `jurisdiction`, `issuer`, `layer`, one value or a list; layer is `legislation`, `rules` or `guidance`, and every provision carries its `layer`). They intersect with each other and with `--source`, apply before `--limit`, and never widen: an unresolvable document is `not_found`, an uncached one `not_cached`, an unknown jurisdiction or issuer `error`. Prefer `--document gdpr` to "search EU and filter afterwards". Over MCP, `search` requires `jurisdiction` (one, several or `"all"`) unless `document` is given, e.g. `jurisdiction="uk", layer="rules"` or `jurisdiction="all", layer="guidance", issuer="eba"`; the CLI and verb default to everything. FCA Handbook rules, guidance and evidential provisions all come back, labelled in `provision_type`; none is filtered. `result.scope` lists the sources, jurisdictions, issuers and documents searched, and the counts are inside it. Every `search` also counts the whole matched set (not just the page): `result.total`, `result.capped` and `result.facets` (`layer`, `jurisdiction`, `issuer` as value to count, and `documents`, the ten with most hits), e.g. `"layer": {"guidance": 292, "rules": 191, "legislation": 55}` tells you to add `layer="rules"`; `capped` is true only when an internal cap (500,000) cut the count, and `facets` is then null. Each hit also carries `heading` (its own heading, `null` if the source gives none) and `within` (labels of the divisions it stands in, outermost first, `[]` if none), e.g. `"heading": "Wholesale client money", "within": ["Chapter 7", "Part 7.8", "Division 2"]`; `result.not_searched` lists what is in scope but not held (`{"source": "fca", "reason": "not_cached", ...}`: only some FCA Handbook chapters are cached), so an empty answer is not proof that no rule exists. It is not `result.skipped` (held but unreadable).
- `search --limit 0` lists no hits but answers `ok` with `result.total` and `result.facets` when anything matches: the way to ask "how many, and where" (zero matches stays `not_found`; `get --limit 0` still means all). `--document` also takes an FCA chapter (`cass13`, `COBS 4`; uncached is `not_cached`). `get "MiCA Article 59"` (act and provision side by side) returns that provision, `not_found` if the act lacks it, never the whole act.
- `search --mode auto` (MCP `mode="auto"`) lets the gateway read the query: a query that is a citation (`"COBS 4.12A.1"`, `"Wft 3:17a"`) is answered as one (the provision and what sits beneath it, in document order); else the exact phrase; only if nothing holds it, every word in any order; only if nothing holds those, the prefix match where a source has it (Dutch). `result.answered_by` names the leg (`citation`, `phrase`, `all_words`, `prefix`, or `null`), `result.legs` lists `{name, ran, matched}` for each, each hit has `match_kind`, and `total`/`facets` describe the answering leg. A citation is a reference that resolves to a provision (`COBS 4.12A.1`, `Wft 3:17a`, `JMLSG Part I, paragraph 5.3.12`) or an act and a provision side by side (`MiCA Article 59`, `Article 59 mica`, `mica art 59`, `Financial Services and Markets Act 2000 s 21`); an act alone is not one, and a list mixing citations with words skips the citation leg. Filters apply inside every leg: a citation outside them is searched as words, not answered. Example: `"money client"` with no phrase held gives `answered_by: "all_words"`. Without `mode`, search is unchanged.
- A `search` made only of common words (the, and, of, to, a, in, or, for, is, with; the list is `gateway/common_words.py`, meant to be extended) is not run (`status: "not_run"`). Add a distinctive word or quote an exact phrase of two or more words. `"the"` is refused; `"duty of care"` is searched exactly; `"\"shall not\""` (in quotes) is searched as written. In a query list the usable queries run and `result.ignored_queries` lists the rest; in `mode="auto"` the all-words leg leaves common words out and lists them in `result.ignored_terms`. `validate` is unaffected.
- FCA chapters are cached on demand: `get`/`validate` on an uncached FCA citation return `not_cached` with a hint to run `ingest` (needs `FCA_HANDBOOK_API_TOKEN`; any chapter works), and `search` covers cached chapters only. Default crawl scope: COBS 4 and all of CASS (`sources/fca/scope.py`). Detection claims only codes in `sources/fca/sourcebooks.py` (so `PSD2` and `FSMA 2000` are not FCA); an explicit `--source fca` accepts any code. FCA guidance PDFs (FG/PS/CP) are the separate `guidance` source.
- FCA has no `define` (no glossary endpoint built) and no tier-2
  `document` tree (the API returns a flat provision list, not a
  hierarchy) — both are permanent properties of that source, not gaps.
  FCA `url`s are chapter-level only, never section-level.
- `validate` on an EU/UK reference checks the quote against the WHOLE
  document unless you pass `--provision` (which takes a citation id
  `006.001` or a printed label `"Article 6(1)"`). Always pass it when
  verifying a specific citation: without it, text lifted from another
  article will still "verify". Read `result.scope` — `"provision"` is a
  real check, `"document"` only means the text appears somewhere in
  that document. FCA citations resolve to a provision on their own and
  are always `"provision"` scope.
- A bare provision reference with no document context (`"Article 3(1)"`
  alone, no regulation named) returns `not_found` — nothing to search
  in. That is a malformed request, not a fabricated citation.
- `ingest --force` only genuinely re-fetches for UK. EU's
  `sources.eu.ingest.ingest()` takes no force parameter and always
  returns the cached result if one exists; FCA's `crawl_chapter()` (which `ingest` calls)
  always re-fetches regardless of the flag. `--force` is a safe no-op
  for both, not a working override.
- Full detail on the envelope, the two-tier model, and the current
  per-source capability table: `gateway/README.md`.
