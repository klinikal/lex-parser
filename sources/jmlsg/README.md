---
source: "guidance"
issuer: "jmlsg"
title: "JMLSG guidance (PDF only)"
jurisdiction_key: "jmlsg"
language: "en"
authority: "publisher-guidance"
fetch: "manual-placement"
licence: "JMLSG disclaimer: reproduction barred without consent, fixtures not committed"
redistributable_fixtures: false
entry_point: "sources/jmlsg/ingest.py"
regen: "scripts/regen_guidance_outputs.py"
gate: "common/invariants.py::check_guidance_document"
proves: "Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page."
does_not_prove: "That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline."
verbs: ["get", "search", "validate", "ingest"]
status: "validated"
limits: ["licence bars reproduction", "PDFs placed by hand"]
caller_traps: ["guidance", "licence"]
skill: "none"
---

# JMLSG guidance (`sources/jmlsg/`)

## Read this first

- **Licence bars reproduction** without JMLSG's consent beyond personal or internal use. No JMLSG PDF or derived text is committed; you fetch the PDFs yourself (`sources/jmlsg/tests/fixtures/README.md` lists each with URL and sha256) and you are responsible for the terms. Tests skip when a PDF is absent.
- **Place the PDFs by hand.** The site blocks scripted fetches (HTTP 403 from its edge), so download in a browser and use `sources.jmlsg.fetch.place(doc, path)`. This code does not try to get past the block.
- **`legal_weight` is `industry_guidance`**, never `hmt_approved_guidance` unless the PDF says so.
- A margin column of legal sources is served in `margin_notes`; footnotes and flat annexes are served too.
- Guidance has no `define`; parent headings are served units (`h-<n>`).

## What the source is

```
.venv/bin/python -m sources.jmlsg.ingest "JMLSG Part I"    # needs the PDF in source_documents/jmlsg/ (below)
```

Output `output/guidance/jmlsg/jmlsg-part-1.json` and `jmlsg-part-2.json` (gitignored, regenerable like every output); fixture PDFs go in `sources/jmlsg/tests/fixtures/` (not committed; see its README.md). Needs **poppler-utils** (`pdftotext`, `pdftohtml`) on PATH.

## Fetch and versions

### Getting the PDF
`www.jmlsg.org.uk` answers scripted requests (urllib, curl) with HTTP 403 "Access Denied" from its Akamai edge. This code does not try to get past that. **Download the PDFs manually in a browser**, and place them with `sources.jmlsg.fetch.place(doc, path)`, which checks the file is a PDF and writes a `.meta.json` sidecar marked `manual_download`. Cache: `source_documents/jmlsg/<slug>.pdf`. Each output's `document.acquisition` records how the file was obtained, and `document.sha256` pins it (the fixtures README lists each sha256).

## Mapping to the shared schema

### References
`resolve()` recognises "JMLSG Part I", "jmlsg part 1", "JMLSG-Part-II". The gateway splits a citation first: `JMLSG Part I, paragraph 5.3.12`, `JMLSG Part I, paragraph 5.7.8A` (an insertion paragraph), `JMLSG Part I, paragraph 14` (the Preface's own number: a bare number is a Preface paragraph, a dotted one a chapter's), `JMLSG Part II, paragraph 1A.4` (a sector's number may carry a letter before its dot: 1A, 7A, 11A).

### What `extract.py` does
The PDFs are Word exports, read by position with poppler. Everything that is not body text is served separately or counted, never silently dropped (`extraction.excluded`):

- **Margin column** of legal sources, left of the paragraph numbers: served in `margin_notes`, keyed by the paragraph beside it.
- **Footnotes** and their markers (served in a footnotes map; each marker must be found), "*" notes (in `notes`), and printed page numbers where the Part prints them.
- **Rows**: words that share a printed row are one line. Chapter pages and flat pages (annexes) are declared; chapters read bold or italic whole rows as sub-headings, annexes are flat. Forms and tables are read by row, cells joined by " | ".
- Headings are the declared number of rows at the top of a page, read by the scheme's heading rules.

### Lifecycle
`legal_weight` is `industry_guidance`, never `hmt_approved_guidance` unless the PDF says so. `lifecycle.hmt_approval` is `not_stated` unless the PDF states a position; what the PDF says is quoted verbatim in the output. Revisions the PDF marks as awaiting approval are recorded with their page. The text served is the text printed.

### Parent headings are units
`title_unit_levels=(1, 2)` in all three schemes (see `sources/esma/README.md`, "Parent headings are units"): a level-2 heading with no paragraph of its own is a title unit (id `h-<n>`; no existing id moves). Wrapped body sentences that the PDF sets in the heading face are declared `not_headings` where they can be recognised; the rest are known noise in Part II, explained in `scheme_part_2.py`.

## Verification gate

The gate is the shared `check_guidance_document` (`common/invariants.py`), run before anything is written; the JMLSG-specific independent checks are below.

### What a clean run does and does not prove
- The gate compares the served units with the body the same extractor produced. Independent checks (`tests/test_part_1.py`): per page, pypdf has no letter or digit the body lacks, and every letter pypdf has that the body lacks is margin, footnote, note or a removed footnote marker; and `pdftotext -layout` reads every page in the same order (pages it orders differently are declared). and `pdftotext -layout` reads every page in the same order, except p47 (its own reading interleaves the overprint) and the margin/footnote words it floats.
- **Paragraph and point placement inside a section is best effort.** No list structure is read: bullets (➢, •, ▪, o) and "(a)", "i." stay in the paragraph's text, in order. Unnumbered text before a paragraph (a chapter's summary box of "Relevant law/regulation" and "Core obligations") is the chapter's first unnumbered unit.
- Parts II and III read every tagged data table by cell from the PDF's own tags (`read_tagged_tables`, `common/table_cells.py`): a cell is whole and in its own column, proved for every table by `common/tests/test_table_cells_documents.py` (documents tier). A table with one column (a box) or a paragraph number in a cell (the text itself set in cells) is not a data table and reads as text. Part I's tables are a layout grid and are read by row; there a wrapped cell can interleave with its neighbours.
- Spacing: where a printed hyphen is spaced (" - ") it is declared in the scheme and the gate requires the body's list to equal it.
- Prose lines that open like a paragraph number (wrapped cross-references) and cross-references inside a paragraph are declared in the scheme, each read against the PDF.

## Documents tested against

Joint Money Laundering Steering Group guidance for the UK financial sector, PDF only. Parts I, II and III are ingested.

| Part | Title | Edition | Status | URL |
|---|---|---|---|---|
| I | General | Oct-2026 | In force | https://www.jmlsg.org.uk/wp-content/uploads/2026/10/JMLSG-Guidance-Part-I_Oct-2026.pdf |
| II | Sectoral guidance | June 2023, updated Dec 2025 | In force | https://www.jmlsg.org.uk/wp-content/uploads/2026/04/JMLSG-Guidance-Part-II_June-2023_updated-Dec-2025.pdf |
| III | Specialist guidance | June 2020 | In force, under review | https://www.jmlsg.org.uk/wp-content/uploads/2020/06/JMLSG-Guidance_Part-III_June-2020.pdf (downloaded by hand; the site's 403 stops scripted download, so the match of this URL to your copy rests on the identical file name) |

### Per-part notes
What each Part serves (region, last paragraph numbers, source misprints, margin columns, footnotes, lifecycle and HM Treasury wording) is written as comments beside the declarations in `scheme_part_1.py`, `scheme_part_2.py` and `scheme_part_3.py`. Read them before changing a declaration.

## Known limits and not modelled

n/a as a separate section: see What a clean run does and does not prove.

## Licence

### Licence: read this
JMLSG's disclaimer (https://www.jmlsg.org.uk/disclaimers/) bars reproduction and derivative works without its consent beyond personal or internal business use. No JMLSG PDF, and no text derived from one, is committed to this repository. You fetch the PDFs yourself (`sources/jmlsg/tests/fixtures/README.md` lists each with its official URL and sha256) and you are responsible for complying with JMLSG's terms. Every output's `licence` block says so.

## Tests

To un-skip tests, place the JMLSG PDFs in `sources/jmlsg/tests/fixtures/`, following the list in the README there. Tests that read PDFs also skip if `pdftotext` is missing.

Default tier: one representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), the mutation nets and the contract tests. `-m documents` runs every registered document's whole-document checks and the per-document modules; run it after any change to guidance parsing, because the independent poppler word-order check needs poppler, which CI does not install. A test needing a PDF you have not placed skips cleanly.

## Adding a document

### The one-command check
`.venv/bin/python scripts/ingest_guidance.py "JMLSG Part II" --pdf <file>` runs the gate (without a layout, as the writer does), poppler's `-layout` reading order (`order_check.py`; the figure and overprint pages poppler orders differently are declared in `cell_order_pages`: p47 in Part I, p280 in Part II; a table read by cell is left out of both readings, and the rest of its page is compared like any other), the section check against the PDF's own outline, and the metadata check. The outline is hand-made: it shortens annex titles, joins annexes (one entry for Part I's six forms 5-I/1 to 5-II/2, one for Part II's two pro-formas of sector 1) and omits some, so `section_variants.py` declares each pair, and each printed heading the outline has no entry for, with the reason. The outline also carries each sector's paragraph ranges ("1.11-1.18"); those are not compared.

### Adding a document
Add a document module, a scheme module (body pages, which are chapter pages and which flat, how many rows form each heading, footnote count, which pages print a page number or a margin column) and pin `numbered_paragraphs`. Each document is one module in `documents/` (`<slug_with_underscores>.py` defining `DOCUMENT = GuidanceDocument(...)`; copy the nearest sibling), auto-discovered by `documents/__init__.py`, so adding one edits no shared line; the record and licence live in `documents/_model.py`. Run the gate and the independent tests, root-cause every difference in `extract.py` or the scheme, never in one document.

## Files

- `export.py`: PDF -> the JSON written under output/guidance/jmlsg/ (pure, no network, no clock).
- `extract.py`: PDF -> the body lines `common.narrative.split` reads, for JMLSG guidance.
- `fetch.py`: Cache a JMLSG guidance PDF.
- `ingest.py`: Public entry point: resolve a JMLSG reference, fetch, parse, check, write. A failed ingest (download, gate or any exception) keeps the previously served file and reports `kept_existing`; a parse that fails the gate goes to `_failed/` (never served).
- `order_check.py`: poppler's `pdftotext -layout` as a second reader of the page order, for JMLSG guidance.
- `scheme_part_1.py`: How JMLSG Guidance Part I (October 2026) prints its structure: declarations only.
- `scheme_part_2.py`: How JMLSG Guidance Part II (Sectoral guidance, June 2023, updated December 2025) prints its structure.
- `scheme_part_3.py`: How JMLSG Guidance Part III (Specialist guidance, June 2020) prints its structure.
- `section_variants.py`: Where the PDF's outline words a top-level section differently from its printed heading, or does not list it.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
