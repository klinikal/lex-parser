---
source: "eu"
title: "EU legislation (EUR-Lex)"
jurisdiction_key: "eu"
language: "en"
authority: "official"
fetch: "playwright"
licence: "EU reuse policy (EUR-Lex)"
redistributable_fixtures: true
entry_point: "scripts/ingest_cli.py"
regen: "scripts/regen_eu_outputs.py"
gate: "none"
proves: "Parsed counts and text reconciled against committed oracle JSON and the Official Journal PDF text (verify loop, whole-document QA fan-out); generic invariants in tests."
does_not_prove: "Exact byte match to the authentic Official Journal text; embedded images (32024R1503 Article 5 formula) have no text."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["32024R1503 partial (formula image)", "generic use of a defined term can be tagged"]
caller_traps: ["browser fetch", "partial instrument", "zero definitions"]
skill: "eurlex-reg-parser-loop"
---

# EU legislation (EUR-Lex)

## Read this first

- **Fetching needs a real browser.** Plain `curl`/`urllib` meets an AWS WAF challenge (HTTP 202, empty body) and a spoofed User-Agent does not help; `fetch.py` drives Playwright (headless is fine).
- **`32024R1503` is `partial`.** Its Article 5 formula is an embedded image with no text alternative in the source: a content gap needing a product decision (accept or OCR), not a parser bug.
- **A missing Definitions article is a legitimate zero-definitions case** (secondary legislation inherits definitions from its parent regulation), not an error.
- **Defined-term tagging is generic.** A generic use of a defined word can be tagged; this is an accepted, documented limitation.
- **`common/query.py` is EU-only** and indexes top-level `output/*.json`, not `output/secondary/` or `output/uk/`. Bulk tasks should call `parse_recitals`/`parse_articles`/`parse_annexes` directly rather than `export.to_json()` if they do not need definitions tagging.
- `number` is a string; `Paragraph` and `Point` carry `trailing_text` for closing text after a point-list table.
- Tests use real-text fixtures verified against the PDF; `tests/test_guards.py` is the one deliberate synthetic exception.

## What the source is

Self-contained source module: parser code, docs, and tests all live
under this one folder (`sources/eu/`).

Converts EUR-Lex regulations/directives (ELI HTML schema) into the
shared JSON schema defined in `common/schema.py`, at
article/paragraph/sub-point granularity. See
[`docs/architecture.md`](../../docs/architecture.md) for the full
design write-up (schema-first walking, the three annex shapes, the
verify-against-PDF loop, defined-terms tagging) — this file only
covers what's specific to running/testing this folder.

## Fetch and versions

### Consolidated texts
A consolidated text is an Official Journal act with its later amendments
folded in, published by EUR-Lex under its own CELEX: sector `0`, the act's
number, and the date that version took effect (`02015L0849-20240709`).
`resolve`, `ingest` and the gateway accept that CELEX, its
`legal-content` URL and the dated ELI URL
(`/eli/dir/2015/849/2024-07-09`). A statutory reference such as
"Directive (EU) 2015/849" always means the original (`32015L0849`); a
consolidated version is only ever reached by naming it.

What is different about the text, and what `consolidated.py` does about it:

- **Different markup, separate walker.** Nested `grid-list` points instead
  of flat tables, `no-parag` paragraph numbers, no article titles. Anything
  the walker does not recognise raises. EUR-Lex's older, markup-light
  consolidated versions (no `art_N` ids) are refused by `fetch` rather than
  parsed to a partial document.
- **No recitals.** A consolidated text omits the preamble.
- **Letter-suffixed articles** (`18a`, `57b`) keep their printed number in
  `number`, `id` (`art_18a`) and `label`; paragraph ids are `018a.001`.
- **Repeated letter runs** inside one point (MiFID II Article 4(1)(1) prints
  two separate (a)/(b) lists) keep the first run's ids; each later run's
  colliding ids gain a `.grpN` suffix (`.grp1.point_a`), as top-level runs do.
- **Unnumbered paragraphs** (a definitions article prints none) get `number`
  `""`, so point (1) is cited `Article 3(1)`, not `Article 3(1)(1)`.
- **Amendment markers (▼B, ▼M1, ...)** are not text of the law and are in
  no text field. Each says which instrument the text after it comes from
  and covers everything up to the next marker. A node whose own text starts
  under a ▼Mn marker carries one `Amendment` (`addition` for inserted,
  `substitution` for replaced, `ref` = the amending act's CELEX, `note` =
  e.g. "Text inserted by Directive (EU) 2018/843 (marker ▼M1)"); text under
  ▼B (the original act) carries none. The marker stamps the node where it
  starts, so a paragraph whose later points were inserted is not itself
  marked. A "deleted" marker is always followed at once by a "replaced"
  one (deleted words are not printed) and is not recorded separately.
- **No titles, so the Definitions article is found by its lead sentence**
  ("the following definitions apply"); `extract_definitions(articles,
  lead_text=...)`.
- Chapter and section headings are not carried (as for Official Journal
  texts).

Which version: the latest that still reads as the act in force when the
amending act you care about applied. For Directive 2015/849 that is
`02015L0849-20240709` (includes Directive 2018/843, "5MLD", and 2019/2177).
`02015L0849-20241230` also folds in Regulation 2023/1113, which replaced
"virtual currencies" and "custodian wallet providers" with "crypto-asset
service providers"; it parses with the same code if wanted.

### Entry point
`.venv/bin/python scripts/ingest_cli.py "<EUR-Lex URL, CELEX number, or statutory reference>"`
lives at the top-level `scripts/` as a thin CLI wrapper. See
`sources.eu.ingest.ingest()` for the importable form.

### Fetch checks
Both files must pass their check before they are cached: the HTML carries `id="art_"` articles and its closing `</html>`, the PDF its `%PDF` header and `%%EOF` trailer, so a page or download cut short is refused (`FetchUnavailable`). A cached file that fails is refused with a hint to delete it. A `FetchBlocked` (WAF challenge or outage page) is retried once after 5 s; a 404 never is. `ingest` writes `output/ondemand/<celex>.json` atomically; a failed re-parse leaves the existing file as it was (there is no gate, `gate: none`).

## Mapping to the shared schema

n/a as a separate section: the shared schema is defined in `common/schema.py`; EU labels are `Article 5(1)(a)`.

## Verification gate

n/a as a separate section: the verification method is described in the sections below.

## Documents tested against

| Instrument | Reference | Notes |
|---|---|---|
| MiCA | CELEX 32023R1114 | validated |
| DORA | (EU) 2022/2554 | validated |
| GDPR | (EU) 2016/679 | validated |
| PSD2 | (EU) 2015/2366 | validated |
| MiCA secondary legislation | 37 Delegated and Implementing Regulations under `output/secondary/` | `32024R1503` is `partial` |

## Known limits and not modelled

### Gate blind spots (original-act walkers)
There is no runtime gate (`gate: "none"`); the checks are the tests. The oracle JSON fixtures are
parser-derived, so they could not see text the walker never reached: MiCA Art 6(3) and 51(3) lost
their mandatory statement (a wrapper `<div>`) until 2026-12. Two guards now exist: the original-act
walkers (`points.iter_blocks`) descend into wrapper `<div>`s and raise on any other element that
carries text, and `test_no_source_paragraph_text_is_silently_dropped` checks every source `<p>` of a
paragraph or annex against the output. That test compares letters and digits only (no order, no
duplicates), skips keys and `ANNEX` labels, and skips consolidated texts (their walker raises).
Data tables and their captions (`oj-ti-tbl`) in annex bodies are not served; a caption is kept (as part `trailing_text`) only when its table is emitted as items, and a caption with no table raises.
The source-to-output text test is in the `documents` tier.

### Known limitation
**Fetching EUR-Lex pages needs a real browser.** Plain `curl`/`urllib`
is blocked by an AWS WAF challenge, and a spoofed User-Agent does not
help. `fetch.py` drives Playwright (headless is fine), which solves the
challenge and returns the document.

## Licence

EUR-Lex texts are reused under the EU's reuse policy; `source_documents/` captures are never committed.

## Tests

To un-skip the tests that need real documents, fetch MiCA, DORA, GDPR, PSD2 and the MiCA Level 2 acts with `scripts/ingest_cli.py` for each (Playwright needed), then run `scripts/regen_eu_outputs.py`.

### Dev
`.venv/bin/python -m pytest sources/eu/tests/ -v`

Real fixtures (`source_documents/*.html`, `output/*.json`) are
gitignored — see the root README's Quick start for how to fetch one.
Without them, most of `sources/eu/tests/` skip cleanly rather than
failing.

## Adding a document

n/a as a separate section: the loop is the skill named above.

## Files

- `core.py` — schema-first walker for recitals/articles/paragraphs (ID-keyed, not generic recursion)
- `points.py` — recursive table-walker for lettered/numbered/dash-bulleted sub-points (no native id in the ELI schema); nests to at least 3 levels (letter → roman numeral → dash bullet)
- `annexes.py` — walker for Annexes (3 distinct shapes: Parts+items, literal data table, infringement lists)
- `consolidated.py` — walker for EUR-Lex *consolidated* texts (CELEX `0YYYYLNNNN-YYYYMMDD`), a different HTML dialect from the Official Journal text; see "Consolidated texts" below
- `definitions.py` — defined-terms glossary *extraction* only (usage tagging lives in `common/tagging.py`, shared with `sources/uk/`)
- `export.py` — dumps full parsed output (recitals/articles/annexes/definitions) to JSON
- `resolve.py`/`fetch.py`/`ingest.py` — on-demand ingest entry point (reference/URL/CELEX → CELEX → fetch via Playwright → parse)
- `tests/` — real-text fixtures verified against the actual Official Journal PDF (not synthetic HTML) — `test_guards.py` is the one deliberate exception (small hand-built synthetic snippets for error-path and guard-rail behaviour). `test_generic_invariants.py` runs generic structural sanity checks against whatever's in `source_documents/` — collects zero tests and passes trivially until you fetch something.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
