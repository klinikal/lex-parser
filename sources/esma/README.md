---
source: "guidance"
issuer: "esma"
title: "ESMA guidelines, opinions and statements (PDF only)"
jurisdiction_key: "esma"
language: "en"
authority: "publisher-guidance"
fetch: "urllib"
licence: "ESMA legal notice (disclaimer must travel with every transformed output)"
redistributable_fixtures: true
entry_point: "scripts/ingest_guidance.py"
regen: "scripts/regen_guidance_outputs.py"
gate: "common/invariants.py::check_guidance_document"
proves: "Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page."
does_not_prove: "That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline."
verbs: ["get", "search", "validate", "ingest"]
status: "validated"
limits: ["PDF only", "opt-in closing blocks per document"]
caller_traps: ["guidance"]
skill: "none"
---

# sources/esma — ESMA guidelines (PDF only)

## Read this first

- **Disclaimer.** ESMA's licence requires its disclaimer on transformed republication; it is in every output (the `licence` block) and the gateway adds it to `result.warnings` of every `get`, `search` and `validate` answer that returns an ESMA provision. Keep it when serving or quoting.
- **Opinions and statements** are ingested as `doc_type: opinion` with `legal_weight: non_binding`; check the weight before treating one as a rule.
- **Tagged PDFs are read by position** (`PdfLayout(positional_footnotes=True, tables="tagged" | "geometry")`); one served unit per table row. Closing paragraphs after a list (`block_starts`, `closing_blocks`) are opt-in per document (2922, 1039, 2032, 3172 only) and the gate fails any unit that runs across the start of such a block.
- **Every new document must also pass** the independent poppler check; `scripts/ingest_guidance.py` runs it.
- Guidance has no `define`; parent headings are served units (`h-<n>`).

## What the source is

Guidance from the European Securities and Markets Authority, ingested the same way as
`sources/eba` (registry → scheme → fetch → ingest, gate before write) and sharing
`common/narrative*`.


    .venv/bin/python scripts/ingest_guidance_cli.py ESMA35-43-3448     # fetch, parse, gate, write
    .venv/bin/python -m gateway.cli get "ESMA35-43-3448, paragraph 19(b)"
    .venv/bin/python -m gateway.cli get "ESMA35-43-3448, section 2.3, row 1"
    .venv/bin/python scripts/diff_guidance_vs_poppler.py esma35-43-3448   # independent comparison

Output: `output/guidance/esma/<slug>.json` (regenerable, never hand-edited). Source PDF cache:
`source_documents/esma/<slug>.pdf`.

### What the PDF is, and what the layout relies on
The PDF is a tagged Word export. `common/narrative_pdf.py` reads it **by position** (opt-in:
`PdfLayout(positional_footnotes=True, tables="tagged")`; EBA's layouts keep the text rules and
their outputs are unchanged):

* **Page numbers** are the PDF's own `/Artifact` page-number text, checked against the page.
* **Footnotes**: no type size is written down. The body size, the footnote-text size and the
  line pitch are read off the document (`_typography`). A marker is a number set smaller than
  the footnote text; it is the body-side marker above the last body line and the footnote's own
  number below it. Every number must pair exactly once, run 1..N in order across pages, and
  have text; a footnote that runs onto the next page is attached to its number.
* **Tables** (2.1 legislative references, 2.2 abbreviations, 2.3 definitions): one served
  unit per row of the PDF's structure tree (`common/pdf_tags.py`), an unnumbered paragraph
  `s2.3.r1` labelled `section 2.3, row 1`, cells in print order joined by `" | "`. A row
  that continues on the next page is one row. Definition-table rows also make `definitions`
  (term, text, citation_id). The tree's rows are re-derived from text positions and must agree.
* **Headings** that the PDF sets in a bold or italic face must be exactly the headings in
  `scheme.py`.
* **Bullets** have no printed key: served as points numbered by position, labelled
  `paragraph 59 bullet 2`.

## Fetch and versions

n/a as a separate section: fetch is `sources/esma/fetch.py`; no versions beyond the document reference.

## Mapping to the shared schema

### Parent headings are units (`title_unit_levels`)
A heading that opens with its first sub-section ("5.2 Guideline 2") or a chapter with no paragraph of its own is an `Article` only if its level is in the scheme's `title_unit_levels`. Every ESMA scheme with such headings declares all its levels. Parent headings are served as units with ids `h-<n>`, so existing ids never move: positional ids (`s-<ordinal>`) are numbered over the body units only (pinned by `tests/test_parent_headings.py`). The sections check also fails a heading the PDF's outline or contents names that no unit carries.

### Two ways to get table rows
* `tables="tagged"`: the PDF's structure tree has one `TR` per row; each is
  re-derived from text positions and must agree (order of cells and rows too).
* `tables="geometry"`: for a PDF whose tree tags a table by COLUMN (one cell
  holds every term, another every definition), so the tree says which cell a piece of text is in
  and text positions say where the rows are: a row is a run of baselines no further apart than
  1.5 lines of the table's own type size, a page-top run with no first column continues the row
  before, and a row's columns must start on one baseline. Table text is left out of the
  footnote-size derivation (those tables are 9pt, footnotes 8pt, body 11pt).

`geometry` also reads columns from where text starts (not the tree's cell index, which this PDF
gets wrong at page breaks), joins a row's lines with a word wrapped at its hyphen closed up
("crypto -" / "asset." is "crypto-asset."), and treats a row whose first column is empty as the
continuation of the row before (a second paragraph of the description, or the top of the next
page). A column-heading row is declared in the layout (`table_headers`) and counted, never served.

`table_rows_gapless`: rows set line after line cannot be counted by
position. The tree's rows are kept, and checked for what position can show (each row starts with
its cells level, rows and cells run in page order), and the layout's `table_row_counts` (read off
the PDF) is what notices a row merged or split in the tree.
`NumberingScheme.emphasised_prose` declares italic lines that are prose ("Relevant legislation: ...");
they are served as text and do not become part of the heading above them.

In `geometry` mode a gap cluster is also split where the tree starts a new row at a baseline that
has text in the first column, so a tight abbreviations list gets its rows without being declared gapless.

`untagged_tables`: a PDF with no table tags at all. Each declared heading
("2.1 Legislative references") opens a two-column table read from text positions: the second column's
left edge splits the cells, each line that starts in the first column starts a row. A wrapped
first-column line would be read as a new row, so this is for glossary-style tables only; the layout's
`table_row_counts` is what checks it.

A footnote number set on a heading is larger than a body footnote number (10.5pt on 16pt type): it is
taken as a marker when it stands raised beside, and clearly smaller than, the text before it.

`inline_footnote_markers`: footnote references set as plain digits in the body's
own type ("MEV 5 strategies") instead of superscripts. A footer number with no small body-side partner
takes the one operand on the page that is exactly that number in the middle of a line; a number that
opens a line is a paragraph number and never taken; none or several still fail. Heading wraps in a
PDF that sets headings in bold or italic continue only onto lines that are bold or italic, so unnumbered
text under a heading (chapters 1-3 of that document) is not swallowed into its title.

Where a row sits among the body lines of a page is read from its position, not from the order of the
operands in the content stream: a Word export can write a table after the text below it
(for example a definitions table that follows the next heading in the stream).

### Declared, gated settings of a `geometry` layout and a scheme
* `table_row_counts` and `table_header_row_count` are required with `tables="geometry"`: rows come
  from spacing, so the count read off the PDF is what tells a merged or split row from a real one,
  and a dropped column-heading row is counted, never silent.
* `empty_first_column_continues` is opt-in: a row with no first column carries on the row above it.
  Off, such a row stops the extraction.
* A column's left edge is learned per table (or taken from the table it continues on the next
  page), never shared by every table that has the same number of columns.
* `NumberingScheme.keep_spaced_dashes` lists each of the author's own spaced dashes ("not - to");
  the gate requires the body's spaced dashes to be exactly that list. `wrapped_hyphen_rules` turns
  on the two extra tidy rules ("regional - or country", "non- EU") for the schemes that need them
  only, so no other publisher's output moves.

### Declared settings
* `table_rows_gapless` is a tuple of table ordinals, not a flag, and needs
  `table_row_counts`; a test merges and splits a row in the structure tree itself and the declared
  count fails.
* `line_start_only` points are judged by position in the gate: a body line of a unit's own stretch
  that opens with the marker means a point was merged into it (a mutation test).
* `emphasised_prose` lists one entry per printed occurrence and the gate counts them: one more or
  fewer fails; an undeclared bold line is still read as a heading.
* `poppler_bagged_headings` is the only place the comparison may take a
  heading out as an unordered bag of words; a test runs the script for the documents that use it.
* `moved_number_window` is pinned by tests: a window just below the measured distance fails.
* `keep_spaced_dashes` is gated by a mutation test (one dash undeclared, one declared but absent).
* The word-set test ("every served word is a word poppler reads") is a vocabulary check, not an independent one: it cannot see order, repeats or glued/split known words.

### Closing paragraphs after a list of points (`block_starts`, `blank_line_blocks`, `closing_blocks`)
A block of text that starts back at the paragraph's own indent after a list of points (a closing paragraph, or
an introduction that refers back to an earlier point and has its own bullets) would be glued to the last
point, because the extracted lines carry no indent. Two settings, both **off by default and opted in per
document** (so every other document's output is unchanged):

* `PdfLayout.block_starts=True`: the extraction records, from text positions, the body lines that start such a
  block. A block start is a line that is not a list item or a paragraph number, begins at the paragraph indent
  (read from the document's own numbered paragraphs), comes while a list is open, and either follows a list
  line directly or is set apart by more than a line of space; the first line of a page follows the last of the
  page before. The count is recorded in the extraction block as `excluded.closing_blocks`.
* `NumberingScheme.closing_blocks=True`: the splitter opens each recorded block as its own unnumbered paragraph
  of the article, id `<article>.u<k>` (k counts across the document), with its own bullets as points. Its label
  carries a per-article ordinal, `section 5.2 (unnumbered paragraph 3)`, and its bullets
  `section 5.2 (unnumbered paragraph 3) bullet 1`, so no two share a citation. Documents without the setting keep
  the plain `(unnumbered paragraph)` label.
* The gate rule that goes with it, for every document that records block starts: a unit whose text runs across
  the start of such a block fails ("two source blocks in one unit"), so each served unit is one source block.
  Tested by merging a closing paragraph back into the last point (`test_esma_2922.py`).

Citing a closing paragraph through the gateway is not supported yet: `gateway/adapters/guidance.py` resolves
`paragraph N(a)`, `paragraph N bullet K` and `section X, row K`, not `section X (unnumbered paragraph K)`.

`PdfLayout.blank_line_blocks` (with `block_starts`) also records a line set apart from the one above
by more than a line of space that is not a list item, a paragraph number or a heading, wherever it sits, so a chapter that holds several paragraphs set apart by blank lines gets one unnumbered paragraph for each. `excluded.closing_blocks` counts the block starts recorded; the splitter acts only where a list is open or an unnumbered paragraph is.

The detector reads lines, not y-bands (a baseline is well under a line of leading apart), recognises a symbol-font
bullet ("\x00x") as a list marker, and matches a block to the first line it renders. An unnumbered paragraph
whose article label repeats (a heading such as "Supporting guidelines" set under every guideline) says which
numbered paragraph it follows: `Supporting guidelines (unnumbered paragraph 2 after paragraph 26)`, so its label,
and its bullets', stay unique. The rule is in the splitter and in the gate, and applies only to `closing_blocks`
documents. The detector is applied to every ESMA document (EBA reads lines without positions and is out
of its scope).

Which documents opt in, and why, is written beside each document's layout in its `scheme_<n>.py`. Scanning the positional documents with the detector found no unit crossing a block start in the others, so they do not opt in; scan a new document the same way before adding it.

## Verification gate

The gate is the shared `check_guidance_document` (`common/invariants.py`; see `common/README.md`), run before anything is written, plus the poppler word-order comparison and the sections-against-the-PDF check. ESMA-specific settings the gate relies on (tagged tables, geometry, closing blocks) are declared per document and described under Mapping.

## Documents tested against

Documents tested against (one module each under `documents/`, auto-discovered; this table is kept in step with the registry). Notes on why a document declares what it does are comments beside its `LAYOUT` and `SCHEME` in `scheme_<n>.py`:

| reference | title | status |
|---|---|---|
| ESMA35-1872330276-2030 | Guidelines on situations in which a third-country firm is deemed to solicit clients established or ... | In force (guidelines) |
| ESMA35-1872330276-2031 | Guidelines on certain aspects of the suitability requirements and format of the periodic statement for ... | In force (guidelines) |
| ESMA35-1872330276-2032 | Guidelines on the procedures and policies, including the rights of clients, in the context of transfer ... | In force (guidelines) |
| ESMA35-24871704-2922 | Guidelines for the criteria on the assessment of knowledge and competence under MiCA | In force (guidelines) |
| ESMA35-36-1952 | Guidelines on certain aspects of the MiFID II compliance function requirements | In force (guidelines) |
| ESMA35-43-3006 | Guidelines on certain aspects of the MiFID II appropriateness and execution-only requirements | In force (guidelines) |
| ESMA35-43-3172 | Guidelines on certain aspects of the MiFID II suitability requirements | In force; replaces ESMA35-43-1163 |
| ESMA35-43-3448 | Guidelines on MiFID II product governance requirements | In force (guidelines) |
| ESMA65-294529287-4737 | Guidelines on outsourcing to cloud service providers (revised) | In force (guidelines) |
| ESMA75-113276571-1631 | ESMA Statement on MiCA Transitional Measures | Non-binding (statement, opinion or briefing) |
| ESMA75-113276571-1710 | Public Statement: ESMA calls on unauthorised crypto-asset service providers to wind down orderly, while ... | Non-binding (statement, opinion or briefing) |
| ESMA75-113276571-1742 | Opinion on the provision of crypto asset services in relation to non-MiCA-compliant asset-referenced ... | Non-binding (statement, opinion or briefing) |
| ESMA75-223375936-6099 | Public Statement on the provision of certain crypto-asset services in relation to non-MiCA compliant ARTs ... | Non-binding (statement, opinion or briefing) |
| ESMA75-223375936-6132 | Guidelines on the specification of Union standards for the maintenance of systems and security access ... | In force (guidelines) |
| ESMA75-453128700-1039 | Guidelines on supervisory practices for competent authorities to prevent and detect market abuse under the ... | In force (guidelines) |
| ESMA75-453128700-1048 | Opinion to support the convergent application of MiCA | Non-binding (statement, opinion or briefing) |
| ESMA75-453128700-1263 | Supervisory Briefing: Authorisation of CASPs under MiCA | Non-binding (statement, opinion or briefing) |
| ESMA75-453128700-1396 | ESMA Statement on MiCA Transitional Measures | Non-binding (statement, opinion or briefing) |
| ESMA75453128700-1323 | Guidelines on the conditions and criteria for the qualification of crypto-assets as financial instruments | In force (guidelines) |

## Known limits and not modelled

### Known limits
* A PDF without a structure tree cannot have tagged tables (the layout fails loudly); an
  untagged table would need a geometry-only mode, a design change.
* Tables 2.1–2.3 are two columns (term | text). A table with a matrix meaning is refused by
  the gate (`scheme.tables`).
* Footnote *text* is excluded and counted, not served.
* `applies_from` and `compliance_deadline` are often inferred from the text ("six months after publication"); `dates_basis` in the registry says so.
* Adding a document: Each document is one module in `documents/` (`<slug_with_underscores>.py` defining `DOCUMENT = GuidanceDocument(...)`; copy the nearest sibling), auto-discovered by `documents/__init__.py`, so adding one edits no shared line; the record and licence live in `documents/_model.py`.

## Licence

ESMA's [legal notice](https://www.esma.europa.eu/about-esma/legal-notice-and-data-protection)
authorises reproduction of the ESMA Library provided the source is
acknowledged, and requires this statement on material that is transformed and republished:

> This document has been drafted using material downloaded from ESMA’s website.
> ESMA does not endorse this publication and in no way is liable for copyright or other
> intellectual property rights infringements nor for any damages caused to third parties
> through this publication.

It is in every output's `document.licence.disclaimer`, and applies to the committed
`poppler-*` derivatives under `tests/fixtures/`. The fixture PDF is ESMA's own file, unmodified.

## Tests

Default tier: one representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), the mutation nets and the contract tests. `-m documents` runs every registered document's whole-document checks and the per-document modules; run it after any change to guidance parsing, because the independent poppler word-order check needs poppler, which CI does not install. A test needing a PDF you have not placed skips cleanly.

## Adding a document

n/a as a separate section: the loop is the same as for EBA: add a `documents/` module and a scheme, then run `scripts/ingest_guidance.py <ref>`.

## Files

- `export.py`: PDF -> the JSON written under output/guidance/esma/ (pure, no network, no clock).
- `fetch.py`: Download an ESMA guideline PDF and cache it under source_documents/esma/.
- `ingest.py`: Public entry point: resolve an ESMA reference, fetch, parse, check, write. A failed ingest (download, gate or any exception) keeps the previously served file and reports `kept_existing`; a parse that fails the gate goes to `_failed/` (never served).
- `scheme.py`: How ESMA35-43-3448 prints its structure — the declarations only.
- `scheme_1039.py`: How ESMA75-453128700-1039 (supervisory practices against market abuse under MiCA) prints its structure.
- `scheme_1048.py`: How ESMA75-453128700-1048 (Opinion to support the convergent application of MiCA: broker models) prints its st
- `scheme_1263.py`: How ESMA75-453128700-1263 (Supervisory Briefing: Authorisation of CASPs under MiCA, 31 January 2025) prints it
- `scheme_1323.py`: How ESMA75453128700-1323 (qualification of crypto-assets as financial instruments) prints its structure.
- `scheme_1396.py`: How ESMA75-453128700-1396 (ESMA Statement on MiCA Transitional Measures, 2024-12-17) prints its structure.
- `scheme_1631.py`: How ESMA75-113276571-1631 (ESMA Statement on MiCA Transitional Measures (end of transitional periods), 2025-12
- `scheme_1710.py`: How ESMA75-113276571-1710 (Public Statement: ESMA calls on unauthorised crypto-asset service providers to wind
- `scheme_1742.py`: How ESMA75-113276571-1742 (Opinion on services in relation to non-MiCA-compliant ARTs/EMTs) prints its structu
- `scheme_1952.py`: How ESMA35-36-1952 (MiFID II compliance function guidelines, 6 April 2021) prints its structure.
- `scheme_2030.py`: How ESMA35-1872330276-2030 (reverse solicitation under MiCA) prints its structure.
- `scheme_2031.py`: How ESMA35-1872330276-2031 (suitability and periodic statement under MiCA) prints its structure.
- `scheme_2032.py`: How ESMA35-1872330276-2032 (transfer services for crypto-assets under MiCA) prints its structure.
- `scheme_2922.py`: How ESMA35-24871704-2922 (knowledge and competence under MiCA) prints its structure.
- `scheme_3006.py`: How ESMA35-43-3006 (MiFID II appropriateness and execution-only guidelines, 12 April 2022) prints its structur
- `scheme_3172.py`: How ESMA35-43-3172 (MiFID II suitability guidelines, 3 April 2023) prints its structure.
- `scheme_4737.py`: How ESMA65-294529287-4737 (revised guidelines on outsourcing to cloud service providers, 30 September 2025) pr
- `scheme_6099.py`: How ESMA75-223375936-6099 (public statement on non-MiCA-compliant ARTs and EMTs, 17 January 2025) prints its s
- `scheme_6132.py`: How ESMA75-223375936-6132 (systems and security access protocols under MiCA) prints its structure.
- `section_variants.py`: Titles an ESMA document's contents page words differently from its printed heading (independent title -> print

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
