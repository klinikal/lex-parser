# EU legislation (EUR-Lex)

Self-contained source module: parser code, docs, and tests all live
under this one folder (`sources/eu/`).

Converts EUR-Lex regulations/directives (ELI HTML schema) into the
shared JSON schema defined in `common/schema.py`, at
article/paragraph/sub-point granularity. See
[`docs/architecture.md`](../../docs/architecture.md) for the full
design write-up (schema-first walking, the three annex shapes, the
verify-against-PDF loop, defined-terms tagging) — this file only
covers what's specific to running/testing this folder.

## Files

- `core.py` — schema-first walker for recitals/articles/paragraphs (ID-keyed, not generic recursion)
- `points.py` — recursive table-walker for lettered/numbered/dash-bulleted sub-points (no native id in the ELI schema); nests to at least 3 levels (letter → roman numeral → dash bullet)
- `annexes.py` — walker for Annexes (3 distinct shapes: Parts+items, literal data table, infringement lists)
- `consolidated.py` — walker for EUR-Lex *consolidated* texts (CELEX `0YYYYLNNNN-YYYYMMDD`), a different HTML dialect from the Official Journal text; see "Consolidated texts" below
- `definitions.py` — defined-terms glossary *extraction* only (usage tagging lives in `common/tagging.py`, shared with `sources/uk/`)
- `export.py` — dumps full parsed output (recitals/articles/annexes/definitions) to JSON
- `resolve.py`/`fetch.py`/`ingest.py` — on-demand ingest entry point (reference/URL/CELEX → CELEX → fetch via Playwright → parse)
- `tests/` — real-text fixtures verified against the actual Official Journal PDF (not synthetic HTML) — `test_guards.py` is the one deliberate exception (small hand-built synthetic snippets for error-path and guard-rail behaviour). `test_generic_invariants.py` runs generic structural sanity checks against whatever's in `source_documents/` — collects zero tests and passes trivially until you fetch something.

## Consolidated texts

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

## Entry point

`.venv/bin/python scripts/ingest_cli.py "<EUR-Lex URL, CELEX number, or statutory reference>"`
lives at the top-level `scripts/` as a thin CLI wrapper. See
`sources.eu.ingest.ingest()` for the importable form.

## Dev

`.venv/bin/python -m pytest sources/eu/tests/ -v`

Real fixtures (`source_documents/*.html`, `output/*.json`) are
gitignored — see the root README's Quick start for how to fetch one.
Without them, most of `sources/eu/tests/` skip cleanly rather than
failing.

## Known limitation

**Fetching EUR-Lex pages needs a real browser.** Plain `curl`/`urllib`
is blocked by an AWS WAF challenge, and a spoofed User-Agent does not
help. `fetch.py` drives Playwright (headless is fine), which solves the
challenge and returns the document.
