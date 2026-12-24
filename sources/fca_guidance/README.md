---
source: "guidance"
issuer: "fca"
title: "FCA non-Handbook guidance (FG, PS, CP; PDF only)"
jurisdiction_key: "fca"
language: "en"
authority: "publisher-guidance"
fetch: "urllib"
licence: "FCA copyright notice: redistribution barred, fixtures not committed"
redistributable_fixtures: false
entry_point: "scripts/ingest_guidance.py"
regen: "scripts/regen_guidance_outputs.py"
gate: "common/invariants.py::check_guidance_document"
proves: "Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page."
does_not_prove: "That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline."
verbs: ["get", "search", "validate", "ingest"]
status: "validated"
limits: ["licence bars redistribution", "needs poppler"]
caller_traps: ["guidance", "licence"]
skill: "none"
---

# FCA guidance (`sources/fca_guidance/`)

## Read this first

- **Licence bars redistribution.** The FCA's notice bars circulating the material or storing it in a retrieval system without permission, and bars modifying it. No FCA PDF or text derived from one is committed; you fetch the PDFs yourself (`sources/fca_guidance/tests/fixtures/README.md` lists URL and sha256) and you are responsible for the FCA's terms. Tests skip when a PDF is absent.
- **Needs poppler** (`pdftotext`, `pdftohtml`), not pypdf, because pypdf cannot read the FCA's inter-word spaces. CI does not install poppler, so those tests are in the `documents` tier.
- **Separate from the Handbook** (`sources/fca/`).
- **Not modelled and the limits of a clean run** are in the sections below; read "What a clean run does not prove" before relying on a unit boundary.
- Guidance has no `define`; parent headings are served units (`h-<n>`).

## What the source is

FCA non-Handbook guidance that exists only as a PDF: finalised guidance (`FGyy/nn`), policy statements (`PSyy/nn`), consultation papers (`CPyy/nn`). Separate from `sources/fca/` (the Handbook API client). Built on the shared narrative layer (`common/narrative.py`, `common/invariants.py::check_guidance_document`) but NOT on `common/narrative_pdf.py`: see "Why poppler".


Notes on each document (lifecycle, what is declared, the poppler check) are in `documents/<slug>.md` beside its registry module. Reasons for a declaration in the Approach Document scheme are comments in `scheme.py`.


```
.venv/bin/python -m sources.fca_guidance.scripts.ingest "fca-payments-approach"    # fetch, parse, gate, write
.venv/bin/python -m sources.fca_guidance.scripts.regen              # rebuild from cached PDFs, no network
```

Output `output/guidance/fca/fca-payments-approach.json` (gitignored, regenerable); source PDF + `.meta.json` in `source_documents/fca_guidance/`. Needs **`pdftotext` and `pdftohtml` (poppler-utils)** on PATH, in CI too; a missing tool fails the run with "install poppler-utils", never a partial parse.

## Fetch and versions

### Why poppler, not pypdf
FCA's InDesign PDFs print every inter-word space as a glyph carrying `/ActualText <0020>`, which pypdf does not decode: pypdf returns "ThePSRs2017containconductofbusinessrules" for many lines. Poppler honours ActualText. Two tools, because neither gives both things needed:

- `pdftotext -bbox-layout`: every word with its box, in poppler's reading order. Spacing is right.
- `pdftohtml -xml`: every text run with its font. Spacing is wrong, the font is what tells a sub-heading from a paragraph that starts with the same words (both sit at the same indent). Joined to the words by position, never by text.

pypdf stays as the **independent reader** in the tests (it drops the spaces but not the letters).

## Mapping to the shared schema

### Per-document layout opt-ins

Declared on each document's `Layout` in `extract.py` (see its comments): bold read from the `pdftohtml` markup, regular-weight headings, `block_order_pages` (landscape diagram tables read in block order, not row order), heading keys that are a colour or `(colour, italic)` pair, and declared response boxes and footnotes. A document opts in only where its PDF needs it; the blocking gate and the poppler check still apply.

### What `extract.py` does, all counted
- running head (two lines) and page number: one of each per page, checked. The head is removed BY POSITION (everything above the body band), whatever its label says ("Chapter 7", "Annex 1"); the declared title must be on every page's head.
- footnotes: recognised by type size (about 0.65 of body text), in the block at the foot of the page. Their numbers and texts are separate lines in poppler's order, so a text goes to the nearest number above it. Each footnote's marker in the body must be found exactly once. Served in a top-level `footnotes` map, not in the text. The count is declared in the layout and equals the PDF's own `FCA_Footnote` tags.
- headings: bold, in the heading colours, at a declared size → level. Counts equal the PDF's tag tree. A lone chapter number is joined to its title. Bold "Q1:" labels and black bold emphasis are not headings.
- paragraph numbers: poppler prints "1.3" and "1.4" together, then both texts; a margin marker is joined to the text on its row.
- tables: a page with three or more rows of two or more cells is re-read by ROW and the cells joined by " | " (pages listed in `extraction.table_pages`). A question box (a label such as "Q5:", "Question 3:" or "a." beside its text) is one sentence, not two cells, and is joined by a space. Poppler reads a matrix column by column, which detaches every "Yes"/"No" from its row.
- a tab comes out of poppler as U+0007: treated as whitespace.

### Mapping (no new schema fields)
Chapter = `Article` (type `chapter`, label "Chapter 8") when it has paragraphs of its own; every other heading = `Article` (type `section`, label = its printed title, id `s-<ordinal>`: sub-headings repeat across chapters, so a slug id would collide). Numbered paragraph = `Paragraph`, number "8.98", label "paragraph 8.98", numbering restarts per chapter (`scope`). `a.`/`(a)`/`i.` = `Point`. Bullets (`•`, `–`) stay in the paragraph text, in order. An ancestor heading (Part I, a chapter title above a sub-heading) is a node, an `Article` with no paragraphs, only if its level is in the scheme's `title_unit_levels`; each scheme declares every level it prints. Existing ids do not move: positional ids (`s-<ordinal>`) are numbered over the body units only and the new title units take their own ids (`h-<n>`; pinned by `tests/test_parent_headings.py`).

### Common-layer changes (additive, off by default; EBA outputs byte-identical)
- `split` reads `body.heading_levels` (line → level): typographic headings classified by the extractor.
- `split` reads `body.no_marker_lines`: table cells and figure labels that open like a marker are text.
- `NumberingScheme.positional_heading_ids`, `scan_ignore`, `inert_marker_ok` (see the scheme docstrings), and the gate's new check that an inert line is never exactly the next marker.

### Spacing
The gate compares with whitespace removed, so it has two more checks. (1) Every served unit's text must be, character for character, a stretch of the body lines it came from, joined and tidied as the splitter joins them: a word split ("Princip les") or glued ("outin") after extraction fails (`check_guidance_document`, with mutation tests). (2) A word cut in two by the PDF's kerning is proposed from the document's own vocabulary (`common.narrative_pdf.repair_split_words`): a candidate must be reviewed into `word_repairs` or `not_splits`, or the run fails. Neither can see a split that poppler itself makes in a word the document never prints joined.

### Extractor generalisations for the Word-export template documents (FG26/3, FG26/4, FG25/3)
Each is off, or a no-op, unless a document declares it:

- `footer_band` is shifted by the page's height, as `page_number_band` already was: the footer of a landscape A4 table page (595pt high) sits at y 585, not 810.
- `FcaLayout.row_ids_inert` (default off): on a page re-read by row, a row that opens with a number-shaped cell (or an id alone on its line) is a table row, not a numbered paragraph, so a reporting template's field ids ("1.01", "3.10") are not read as paragraph markers.
- A word the PDF sets in two runs ("Mech" + "anisms", a kerning cut in a heading) is carried by those runs together when they sit side by side and cover it end to end: no single run covers it, so without this the heading would read as body text.
- `common/sections.py`: a running "Page N of M" footer is page furniture, not a contents entry.

## Verification gate

### What a clean run does not prove
- The gate compares the served units with the body the same extractor produced. The independent checks (tests/test_independent.py) show every page has exactly the letters and digits pypdf reads, in both directions; they cannot see spacing.
- **The poppler reading-order check leaves out the tables read by cell**, not the rest of their pages. The order of words inside those tables is checked by `common/tests/test_table_cells_documents.py`, which needs the licensed PDFs, so CI does not run it. Pages read by row (`extraction.table_pages` with no table read by cell) are not compared at all.
- **A table is read from the PDF's own tags only where the document says so.** A document with `read_tagged_tables` reads every tagged data table by cell (`common/table_cells.py`): each word belongs to the cell the tags give it, so a cell is whole, in its row and column, and `tests`' documents-tier check (`common/tests/test_table_cells_documents.py`) proves it for every table of every paper. A page listed in `cell_order_pages` is read the same way (or, if the PDF has no table tags there, a diagram of boxes, by the page's geometry). Elsewhere rows are re-read top to bottom and a cell that wraps over several lines can interleave with its neighbours: read cell values with the PDF open. A flow chart's arrows are lost either way.
- The gate's in-text marker scan is on for every unit. A marker-shaped span that is not a marker is excused as an exact span with a written reason (`scan_ignore`); an inert line that is exactly the next marker is declared (`inert_marker_ok`); a wrapped cross-reference is declared prose (`prose_line_starts`). Each declaration carries its reason beside it in the scheme.

## Documents tested against

Documents tested against (one module each under `documents/`, auto-discovered; this table is kept in step with the registry):

| reference | title | status |
|---|---|---|
| CP26/36 | CP26/36: Cryptoasset perimeter guidance | Consultation paper |
| CP26/37 | CP26/37: Senior Managers & Certification Regime Review: Phase 2 | Consultation paper |
| CP26/38 | CP26/38: Financial Crime Guide updates | Consultation paper |
| Dear CEO letter 5 March 2024: anti-money laundering control failings | Dear CEO Letter: Action needed in response to common control failings identified in anti-money laundering frameworks | Dear CEO letter |
| Dear CEO letter 7 October 2024: APP fraud reimbursement | Dear CEO letter: (Payment and e-money institutions) Expectations on APP fraud reimbursement | Dear CEO letter |
| FCG | FCG Financial Crime Guide: A firm’s guide to countering financial crime risks | Financial Crime Guide |
| (none printed; id `fca-payments-approach`) | Payment Services and Electronic Money – Our Approach: The FCA’s role under the Payment Services Regulations 2017 and the Electronic Money Regulations 2011 | Finalised guidance |
| FG20/1 | FG20/1: Our framework: assessing adequate financial resources | Finalised guidance |
| FG21/1 | FG21/1: Guidance for firms on the fair treatment of vulnerable customers | Finalised guidance |
| FG22/5 | FG22/5: Final non-Handbook Guidance for firms on the Consumer Duty | Finalised guidance |
| FG23/3 | FG23/3: Finalised non-Handbook guidance on Cryptoasset Financial Promotions | Finalised guidance |
| FG24/6 | FG24/6: Guidance for firms that enables a risk-based approach to payments | Finalised guidance |
| FG25/3 | FG25/3: The treatment of politically exposed persons for anti-money laundering purposes | Finalised guidance |
| FG26/10 | FG26/10: Non-Handbook guidance on CRYPTOPRU 7: Overall risk assessment for CRYPTOPRU firms | Finalised guidance |
| FG26/3 | FG26/3: Operational Incident Reporting | Finalised guidance |
| FG26/4 | FG26/4: Material Third Party Reporting | Finalised guidance |
| FG26/5 | FG26/5: Application of the Consumer Duty to Cryptoasset Firms | Finalised guidance |
| FG26/6 | FG26/6: Guidance on Cryptoasset Operational Resilience | Finalised guidance |
| FG26/7 | FG26/7: Approach to International Cryptoasset Firms (AICF) | Finalised guidance |
| GC26/7 | GC26/7: Decentralised Finance (DeFi) | Guidance consultation |
| GC26/9 | GC26/9: Cyber risk and resilience management | Guidance consultation |
| PS19/22 | PS19/22: Guidance on Cryptoassets: Feedback and Final Guidance to CP19/3 | Policy statement |
| PS19/3 | PS19/3: General standards and communication rules for the payment services and e-money sectors | Policy statement |
| PS21/3 | PS21/3: Building operational resilience: Feedback to CP19/32 and final rules | Policy statement |
| PS22/9 | PS22/9: A new Consumer Duty: Feedback to CP21/36 and final rules | Policy statement |
| PS23/6 | PS23/6: Financial promotion rules for cryptoassets | Policy statement |
| PS25/12 | PS25/12: Changes to the safeguarding regime for payments and e-money firms | Policy statement |
| PS26/10 | PS26/10: Crypto Regime: Stablecoin issuance | Policy statement |
| PS26/11 | PS26/11: Crypto Regime: Regulated Cryptoasset Activities | Policy statement |
| PS26/12 | PS26/12: Crypto Regime: A Prudential Regime for Cryptoasset Firms | Policy statement |
| PS26/13 | PS26/13: Crypto Regime: Application of FCA Handbook for Regulated Cryptoasset Activities | Policy statement |
| PS26/18 | PS26/18: Cryptoasset Perimeter Guidance | Policy statement |
| PS26/2 | PS26/2: Operational incident and third party reporting | Policy statement |
| PS26/6 | PS26/6: Senior Managers & Certification Regime Review | Policy statement |
| PS26/9 | PS26/9: Crypto Regime: Admissions & Disclosures and Market Abuse Regime for Cryptoassets | Policy statement |
| Portfolio letter 3 February 2025: payments priorities | Portfolio letter: FCA priorities for payments portfolio firms | Portfolio letter |
| Regulatory Priorities: Payments March 2026 | Regulatory Priorities: Payments | Priorities report |

## Known limits and not modelled

### Not modelled
What a document leaves out (cover and contents, annexes, glossaries, figures) is declared in its registry module and recorded in `extraction.region.not_modelled`.

### Diagrams are described, not reproduced
A flow chart, decision tree, cycle, funnel or timeline whose meaning is in its arrows or its position cannot be served as text: read as text its boxes come out in an order the page does not print, with the Yes and No answers detached from the questions. Such a diagram is declared in the layout's `figures` (`extract.Figure`): the PDF page, the caption as printed (or, with none, words of the paragraph it belongs to), a short description in our own words (at most 200 characters), and the area of the page whose words are left out.

- Those words leave the served text and are counted like other declared removals (`extraction.excluded.figure_lines`, and the words themselves as removed text, so the letters and poppler checks still add up). The caption stays in the text.
- The paragraph that holds the caption (or the article whose heading is the caption) gains a `figures` key; no other unit has one. Each entry is `{"caption", "pdf_page", "reproduced": false, "description", "note", "source_url"}`. The `note` says the diagram is not reproduced and that the description was written by lex-parser, not the FCA; `source_url` is the PDF with `#page=N`. The gateway carries the key on the same unit.
- **The description is our reading, not the publisher's words, and it is never in `text`**: the quote checker (`validate`) must not pass it as the FCA's. It says what kind of diagram it is and what it relates, not its labels, dates or box text: those are the FCA's words, and this repo is public. It is not a substitute for the page. For anything that turns on the diagram, open the PDF at `source_url`.
- Where a diagram's boxes hold whole sentences that read properly in order (FG21/1 Figure 1, the own-funds charts of the Approach Document), the text is served and the entry only says the diagram itself is not reproduced. A real table that sits beside an arrow stays a table (PS23/6 Figure 1).
- A diagram that is an image has no text layer to leave out (FG26/3 and FG26/4 flow charts): before this it was missing from the text without a word, now its entry says it exists and what kind it is.
- The gate (`check_guidance_document`) rejects a declared figure whose caption is not found, found in two paragraphs, or not matched by exactly one entry; a `figures` entry the layout does not declare; a description that appears in any text; and a count of lines left out that is not the one declared.
- Limits: the search for diagrams was made over each held paper's page images and drawing operators (captions, bitmaps and pages with curved outlines); a diagram drawn only in straight lines with no caption, and no image, could be missed. The line count of a figure is read from the extractor and each figure's removed words were checked against the page image, so an area drawn too wide is caught only by that reading.

## Licence

### Licence: read this
FCA copyright notice 3.2-3.3 (https://www.fca.org.uk/legal) bars circulating the material or storing it "in any public or private electronic retrieval system" without the FCA's prior written permission. No FCA PDF, and no text derived from one, is committed to this repository. You fetch the PDFs yourself (`sources/fca_guidance/tests/fixtures/README.md` lists each with its official URL and sha256) and you are responsible for complying with the FCA's terms. The `licence` block of every output says so. The FCA also bars modifying the documents: the text is served exactly as printed.

## Tests

To un-skip tests, place the FCA PDFs in `sources/fca_guidance/tests/fixtures/`, following the URL and sha256 list in the README there. Tests that read PDFs also skip if `pdftotext` is missing.

Default tier: one representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), the mutation nets and the contract tests. `-m documents` runs every registered document's whole-document checks and the per-document modules; run it after any change to guidance parsing, because the independent poppler word-order check needs poppler, which CI does not install. A test needing a PDF you have not placed skips cleanly.

## Adding a document

Add a document module (with its notes as `documents/<slug>.md`, and any landing/test declarations `LANDING` (read by the tests and by `scripts/ingest_guidance.py`), `NO_INDEPENDENT_SOURCE`, `KNOWN_BLIND`, `SECTION_VARIANTS` in the module itself), its fixture PDF (not committed: add its row to `tests/fixtures/README.md` with URL and sha256), a test file that builds it with `built(slug)`, a scheme module (body pages, running head, footnote count, heading sizes/colours, prose line starts) and pin `numbered_paragraphs`. Run the gate, then the independent tests' checks against the new PDF; root-cause every difference in `extract.py` or the scheme, never in one document.

## Files

- `export.py`: PDF -> the JSON written under output/guidance/fca/ (pure, no network, no clock).
- `extract.py`: FCA guidance PDF -> the `NarrativeBody` common/narrative.py splits.
- `fetch.py`: Download an FCA guidance PDF and cache it.
- `ingest.py`: Public entry point: resolve an FCA reference, fetch, parse, check, write. A failed ingest (download, gate or any exception) keeps the previously served file and reports `kept_existing`; a parse that fails the gate goes to `_failed/` (never served).
- `scheme.py`: How the Approach Document prints its structure — declarations only.
- `scheme_cp26_36.py`: How CP26/36 (Cryptoasset Perimeter Guidance, October 2026) prints its structure.
- `scheme_cp26_37.py`: How CP26/37 (Senior Managers & Certification Regime Review: Phase 2, October 2026) prints its structure.
- `scheme_cp26_38.py`: How CP26/38 (Financial Crime Guide updates, October 2026) prints its structure.
- `scheme_fcg.py`: How the Financial Crime Guide (FCG), May 2026, prints its structure.
- `scheme_fg20_1.py`: How FG20/1 (Our framework: assessing adequate financial resources, June 2020) prints its structure.
- `scheme_fg21_1.py`: How FG21/1 (Guidance for firms on the fair treatment of vulnerable customers, February 2021) prints its structure.
- `scheme_fg22_5.py`: How FG22/5 (Final non-Handbook Guidance for firms on the Consumer Duty, July 2022) prints its structure.
- `scheme_fg23_3.py`: How FG23/3 (Finalised non-Handbook guidance on Cryptoasset Financial Promotions, November 2023) prints its structure.
- `scheme_fg24_6.py`: How FG24/6 (Guidance for firms that enables a risk-based approach to payments, 22 November 2024) prints its st
- `scheme_fg25_3.py`: How FG25/3 (The treatment of politically exposed persons for anti-money laundering purposes, 7 July 2025, revi
- `scheme_fg26_10.py`: How FG26/10 (Non-Handbook guidance on CRYPTOPRU 7: Overall risk assessment for CRYPTOPRU firms, September 2026) prints its structure.
- `scheme_fg26_3.py`: How FG26/3 (Operational Incident Reporting, March 2026) prints its structure.
- `scheme_fg26_4.py`: How FG26/4 (Material Third Party Reporting, March 2026, updated 11 December 2026) prints its structure.
- `scheme_fg26_5.py`: How FG26/5 (Application of the Consumer Duty to Cryptoasset Firms, 30 June 2026) prints its structure.
- `scheme_fg26_6.py`: How FG26/6 (Guidance on Cryptoasset Operational Resilience, 30 June 2026) prints its structure.
- `scheme_fg26_7.py`: How FG26/7 (Approach to International Cryptoasset Firms (AICF), 30 June 2026) prints its structure.
- `scheme_gc26_7.py`: How GC26/7 (Decentralised Finance, guidance consultation, October 2026) prints its structure.
- `scheme_gc26_9.py`: How GC26/9 (Cyber risk and resilience management, guidance consultation, November 2026) prints its structure.
- `scheme_letter_2024_03_05_aml_controls.py`: How the FCA's Dear CEO letter of 5 March 2024 (common control failings in anti-money laundering frameworks) prints its structure.
- `scheme_letter_2024_10_07_app_fraud.py`: How the FCA's Dear CEO letter of 7 October 2024 (APP fraud reimbursement, payment and e-money institutions) prints its structure.
- `scheme_letter_2025_02_03_payments_priorities.py`: How the FCA's portfolio letter of 3 February 2025 (FCA priorities for payments portfolio firms) prints its structure.
- `scheme_ps19_22.py`: How PS19/22 (Guidance on Cryptoassets: Feedback and Final Guidance to CP19/3, July 2019) prints its structure.
- `scheme_ps19_3.py`: How PS19/3 (General standards and communication rules for the payment services and e-money sectors, February 2019) prints its structure.
- `scheme_ps21_3.py`: How PS21/3 (Building operational resilience: feedback to CP19/32 and final rules, March 2021) prints its struc
- `scheme_ps22_9.py`: How PS22/9 (A new Consumer Duty: feedback to CP21/36 and final rules, July 2022) prints its structure.
- `scheme_ps23_6.py`: How PS23/6 (Financial promotion rules for cryptoassets, June 2023) prints its structure.
- `scheme_ps25_12.py`: How PS25/12 (Changes to the safeguarding regime for payments and e-money firms, August 2025) prints its struct
- `scheme_ps26_10.py`: How PS26/10 (Crypto Regime: Stablecoin issuance, June 2026) prints its structure.
- `scheme_ps26_11.py`: How PS26/11 (Crypto Regime: Regulated Cryptoasset Activities, June 2026) prints its structure.
- `scheme_ps26_12.py`: How PS26/12 (Crypto Regime: A Prudential Regime for Cryptoasset Firms, June 2026) prints its structure.
- `scheme_ps26_13.py`: How PS26/13 (Crypto Regime: Application of FCA Handbook for Regulated Cryptoasset Activities, June 2026) print
- `scheme_ps26_18.py`: How PS26/18 (Cryptoasset Perimeter Guidance, September 2026) prints its structure.
- `scheme_ps26_2.py`: How PS26/2 (Operational Incident and Third Party Reporting, March 2026) prints its structure.
- `scheme_ps26_6.py`: How PS26/6 (Senior Managers & Certification Regime Review, April 2026) prints its structure.
- `scheme_ps26_9.py`: How PS26/9 (Crypto Regime: Admissions & Disclosures and Market Abuse Regime for Cryptoassets, June 2026) print
- `scheme_rp_2026_payments.py`: How the FCA's Regulatory Priorities: Payments report (March 2026) prints its structure.
- `section_variants.py`: Titles an FCA document's contents page words differently from its printed heading (independent title -> printe

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
