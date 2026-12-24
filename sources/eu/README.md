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
gate: "sources/eu/invariants.py::check_eu_document"
proves: "The ordered word sequence of every recital, article and annex in the source HTML equals what is served, in both directions, with footnote bodies, list markers, data-table captions and the page frame declared and counted, and each point equal to its own source row; unit ids, counts and heading numbers agree; unique ids."
does_not_prove: "Exact byte match to the authentic Official Journal text; the text of images (32024R1503 Article 5 formula); where an annex data table sat among its prose; the Official Journal PDF."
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
- `number` is a string; `Paragraph` and `Point` carry `trailing_text` for closing text after a point-list table. Text printed BETWEEN two lists of one paragraph or point ("provided that:", "However, ...") is its `interstitial` (`after` = the last point above it): the adapter serves it as its own unit `<owner id>.cont_<n>` (`kind` `continuation`, label "<owner label>, continued"), in print order, never as a point's text.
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
Both files must pass their check before they are cached: the HTML carries `id="art_"` articles and its closing `</html>`, the PDF its `%PDF` header and `%%EOF` trailer, so a page or download cut short is refused (`FetchUnavailable`). A cached file that fails is refused with a hint to delete it. A `FetchBlocked` (WAF challenge or outage page) is retried once after 5 s; a 404 never is. `ingest` checks the parse against its source (`invariants.py`) and then writes `output/ondemand/<celex>.json` atomically; a parse that fails the check is written to `output/ondemand/_failed/<celex>.json` (status `gate_failed`, `kept_existing` says whether an earlier file is still served) and the served file is left as it was. The same gate-first write is used by `scripts/regen_eu_outputs.py` and `scripts/batch_parse_secondary.py`.

## Mapping to the shared schema

n/a as a separate section: the shared schema is defined in `common/schema.py`; EU labels are `Article 5(1)(a)`.

Annex items (original acts) are labelled from what the document prints: `Annex I, Part A, point 1`, `Annex I, SECTION B, point (1)(b)`, `Annex V, point 30`, `Annex, point (a)`. The parts are the annex, the heading(s) and the point as printed. The heading is the part's own printed title ("Part A: <long title>" is cited as "Part A") preceded by any "Part X"/"Section X" heading in the run of heading-only parts straight before it; a heading that is wholly a parenthesised cross-reference is left out. A point number is the printed key (`1.` shown as `1`, `(a)` or `a.` shown as `(a)`, nested keys appended: `point 10(a)`); the key cell as printed is kept on the point as `marker` (annex items only). A dash item prints no number: it is `..., unnumbered item (position N)`, N its place in its list, and its `bullet_N` id counter is never shown as a point number. The middle segment of an item id (`.003`) is the ordinal of a heading group and is never shown. Consolidated texts (`consolidated.py`) do not build these labels yet.

## Verification gate

`sources/eu/invariants.py::check_eu_document(source_html, document)` runs on every parse, original acts and consolidated texts, before anything is written. It reads the source HTML with its own dumb reader (it shares no code with `core.py`, `points.py`, `annexes.py` or `consolidated.py`): every element's text in document order, whatever its tag. Each unit boundary the source gives structurally is checked too: every served point must equal the words of its own source row (the point table), and a numbered paragraph's lead, the text between two of its lists and its closing text must be the source's blocks at those positions, so text attached to the neighbouring unit fails. Per recital, article and annex it compares that word sequence with the served one (title, paragraphs, points, sub-points, trailing text, annex parts, data tables), in order, both directions; units must come in source order; ids are unique; the printed "Article N" / "ANNEX X" heading matches the served number. The report (`source_check` in the JSON) gives the words compared and each declared exclusion with its word count.

Declared exclusions, found structurally and counted (a declared one that is not in the source fails): footnote bodies (`oj-note`, `footnote`); amendment markers (`modref`); list markers, paragraph numbers and unit headings (checked against `key`, `number`, `id`); a list marker's key cell (a bullet dash, a form tick box; elsewhere a dash, a box or a slash is a word like any other and is compared; the parser's " / " between the rows of an article data table is reproduced, not dropped) and quotation marks round quoted text, trimmed from both sides; captions of annex data tables; the page frame (header, title, preamble, chapter and section headings, signature), where only known classes are accepted and any text between two articles or two recitals that is not a heading fails; frame text under the generic classes (`oj-normal`, `p`, `table`, `norm`, `normal`) is a named exclusion, `page frame text under generic classes`, counted per document (`frame_words_by_class`): in the three base acts it is the preamble formulae, the closing formula ("This Regulation shall be binding in its entirety...") and the "Done at ..." line, none of it served; images (only `32024R1503`, by declaration). The scratch tier `-m documents` runs the gate over every cached document.

What a clean run does not prove: **where an annex data table sat among its prose** (data tables are served as `data_table` at the end, so the data and the prose are each compared in order but not against each other); **the order of an annex's loose prose against its item lists** (a part keeps lead-in and closing sentences together in `trailing_text`, so the two are compared as separate ordered lanes); **text inside another act's quoted amending text** (its point rows are not compared one by one, only as part of the enclosing unit's words); **consolidated texts** (they mark lists with classes, not point tables, so only the word sequence is compared, not point rows or paragraph blocks); **the position of a heading printed before a bold annex title** ("SECTION 1" / "PART A" is served as the first part's title, after the annex title, and the gate moves it the same way); **annex item labels** (the gate rebuilds each expected label from the source's headings and key cells and compares: it does not judge whether the chosen headings are the best citation, and an item with no printed heading is cited by annex alone); **the closing formula and signature of an act**, which are the frame and not served; a lone "(a)" or "1." printed inside running prose is treated as a marker on both sides; the text of images; the wording inside footnotes; quotation marks; that the Official Journal PDF says the same (the gate reads the HTML, which EUR-Lex derives from it).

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
The runtime gate (see "Verification gate") closed the gap the oracle JSON fixtures could not see (they are
parser-derived, so they could not see text the walker never reached: MiCA Art 6(3) and 51(3) lost their
mandatory statement, and Art 144(1) and 145(1) their quoted amending paragraph, each in a wrapper `<div>`).
The gate's own blind spots are listed there. Data tables in annex bodies are served as `data_table`; their
captions (`oj-ti-tbl`) are a declared exclusion, and a caption with no table raises. A text between two list
runs ("provided that:", "However, ...") is the owner's `interstitial`, served as a `.cont_<n>` continuation unit (a second one on the same owner is labelled "..., continued 2"; several source paragraphs between the same two lists are joined into one). The consolidated walker serves the same situation differently, as a `.grp` unit (the consolidated PSD2 copy); the two shapes are not unified.
The whole-corpus run is in the `documents` tier; the committed fixtures run the gate in the default tier.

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
