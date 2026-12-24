---
source: "guidance"
issuer: "eba"
title: "EBA guidelines (PDF only)"
jurisdiction_key: "eba"
language: "en"
authority: "publisher-guidance"
fetch: "urllib"
licence: "EBA legal notice (reproduction permitted with acknowledgement)"
redistributable_fixtures: true
entry_point: "scripts/ingest_guidance.py"
regen: "scripts/regen_guidance_outputs.py"
gate: "common/invariants.py::check_guidance_document"
proves: "Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page."
does_not_prove: "That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline."
verbs: ["get", "search", "validate", "ingest"]
status: "validated"
limits: ["PDF only", "pending amendments need reading"]
caller_traps: ["guidance"]
skill: "none"
---

# EBA guidelines (`sources/eba/`)

## Read this first

- **PDF only.** Amending and consolidated guidelines carry `pending_amendments` per unit; read them before quoting a consolidated text as current.
- **Legal weight and lifecycle status** travel with every result; check them before quoting.
- **Licence:** EBA permits reproduction with acknowledgement; the fixture PDF under `sources/eba/tests/` is committed on that basis.
- **Every new guideline must also pass** the independent poppler check (`scripts/diff_guidance_vs_poppler.py`); `scripts/ingest_guidance.py` runs it with the blocking gate.
- Guidance has no `define`; parent headings are served units (`h-<n>`).

## What the source is

Regulator guidance that exists only as a PDF. Built on the
shared narrative layer (`common/narrative_pdf.py`, `common/narrative.py`,
`common/invariants.py::check_guidance_document`).


```
.venv/bin/python scripts/ingest_guidance_cli.py "EBA/GL/2022/15"   # fetch, parse, gate, write
.venv/bin/python scripts/regen_guidance_outputs.py                 # rebuild from cached PDFs, no network
```

Output: `output/guidance/eba/eba-gl-2022-15.json` (gitignored, regenerable).
Source PDF and its `.meta.json` (fetch time, URL, sha256): `source_documents/eba/`.

## Fetch and versions

n/a as a separate section: the fetch is `sources/eba/fetch.py`, which refuses non-PDF responses; no versions beyond the document reference.

## Mapping to the shared schema

### The `document` block
`issuer`, `reference`, `title`, `doc_type` (`guideline`), `legal_weight`
(`comply_or_explain`: Article 16(3) of Regulation (EU) No 1093/2010),
`language`, `version`, `lifecycle` (`status`, `status_as_of`, `published`,
`applies_from`, `compliance_deadline`, `supersedes`, `superseded_by`), `source_url`, `landing_url`,
`retrieved_at`, `sha256` (the PDF), `text_sha256` (the extracted body),
`licence`.

- `status_as_of` is the date a person last confirmed the status; it is declared in its `documents/<slug>.py` module, not read from the clock.
- `retrieved_at` comes from the fetch's `.meta.json`; it is `null` for a PDF placed by hand.

### Parent headings are units (`title_unit_levels`)
A heading that is followed at once by a deeper one holds no paragraph of its own (a Title, a numbered chapter, "4.1 Internal policies and procedures"). The splitter makes the lowest heading an `Article`; an ancestor is a node only if its level is in the scheme's `title_unit_levels` (`common/narrative.py`), so every EBA scheme declares every level it prints. Parent headings are served as units with ids `h-<n>`, so no existing body-unit id moves. The sections check (`common/sections.py`) fails a heading the PDF's contents or outline names that no unit carries.

## Verification gate

n/a as a separate section: see the shared gate in the front matter and `common/README.md`.

## Documents tested against

Documents tested against (one module each under `documents/<slug_with_underscores>.py`, auto-discovered; this table is kept in step with the registry). Notes on why a document declares what it does sit beside the declaration, in its `documents/` module or its `scheme_*.py`:

| reference | title | status |
|---|---|---|
| EBA/GL/2017/11 | Guidelines on internal governance under Directive 2013/36/EU | Repealed by EBA/GL/2021/05 from 31 Dec 2021 |
| EBA/GL/2019/02 | Guidelines on outsourcing arrangements | In force; will be repealed by the EBA's third-party risk guidelines once applicable |
| EBA/GL/2019/04 | Guidelines on ICT and security risk management (consolidated version, amended by EBA/GL/2025/02) | In force, narrowed (consolidated, as amended by EBA/GL/2025/02; most text deleted) |
| EBA/GL/2021/02 | Guidelines on customer due diligence and the factors credit and financial institutions should consider ... | In force (EBA consolidation incl. 2023/03; 2024/01 applies but is not in the text) |
| EBA/GL/2021/05 | Guidelines on internal governance under Directive 2013/36/EU | In force; revised CRD VI guidelines not yet applicable |
| EBA/GL/2022/15 | Guidelines on the use of Remote Customer Onboarding Solutions under Article 13(1) of Directive (EU) 2015/849 | In force |
| EBA/GL/2024/01 | Guidelines amending Guidelines EBA/GL/2021/02 on customer due diligence and the factors credit and ... | In force from 2024-12-30; amends EBA/GL/2021/02 |
| EBA/GL/2024/11 | Guidelines on information requirements in relation to transfers of funds and certain crypto-assets ... | In force from 2024-12-30 |
| EBA/GL/2024/14 | Guidelines on internal policies, procedures and controls to ensure the implementation of Union and ... | In force from 2025-12-30 |
| EBA/GL/2024/15 | Guidelines on internal policies, procedures and controls to ensure the implementation of Union and ... | In force from 2025-12-30 |

### Per-document notes
Anything specific to one guideline (word repairs, page ranges, hints, declared exemptions, poppler differences, source misprints) is a comment beside its declaration: the `LAYOUT` and `SCHEME` in `scheme_gl_*.py` or `scheme_restrictive_measures.py`, and the record in `documents/<slug>.py`. Read it before changing that declaration.

## Known limits and not modelled

### Known limits
See the docstring of `check_guidance_document`. In short: body and units share
one pypdf extraction; tables are flattened (the 2022/15 para 8 and 2019/02 para 12 glossaries run into
their paragraph, read row by row: term, then definition); `trailing_text` is never emitted by the splitter (must be fixed
before any consultation-paper adapter).

## Licence

EBA legal notice (https://www.eba.europa.eu/legal-notice): reproduction of
EBA material is authorised provided the source is acknowledged. The PDF is
committed as a test fixture under `tests/fixtures/` with that attribution.
FCA consultation papers are NOT covered by anything here: their licence bars
storing them in a retrieval system (fca.org.uk/legal 3.3).

## Tests

Default tier: one representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), the mutation nets and the contract tests. `-m documents` runs every registered document's whole-document checks and the per-document modules; run it after any change to guidance parsing, because the independent poppler word-order check needs poppler, which CI does not install. A test needing a PDF you have not placed skips cleanly.

## Adding a document

### Adding a guideline (the loop)
1. Pick it for new *shape*, check the licence and the current status on eba.europa.eu, record both in a new module `documents/<slug_with_underscores>.py` (see `documents/__init__.py`).
2. Add a document module (`documents/<slug_with_underscores>.py` defining `DOCUMENT = GuidanceDocument(...)`; nothing shared is edited, it is auto-discovered) and, if its numbering differs, a scheme module. Declare the body page range, the running header, the first footnote number and **how many footnotes** the region has (`footnote_count`: a footnote whose number line is not recognised is not stripped, and would sit in the text agreeing with itself), and the **paragraph count** (`numbered_paragraphs`).
3. For a PDF that kerns words apart, `scripts/propose_guidance_repairs.py <slug>` proposes the `word_repairs` list from poppler's reading; read each pair in its context before pasting. `scripts/ingest_guidance_cli.py "<reference>"`: the gate must pass. Every split-word candidate the heuristic proposes fails the run until it is reviewed into `word_repairs` (a real split) or `not_splits` (not one).
4. **Then run the independent check**: `scripts/diff_guidance_vs_poppler.py <slug>` reads the same pages with poppler's `pdftotext` and compares word for word. The gate cannot see an error pypdf makes on both sides (a word cut in two by kerning, a footnote left in the text, a spaced hyphen). Read its whole output; its order-free section must report 0 words only in either engine and every footnote number accounted for. Its ordered section lists reading-order differences: poppler reads a table column by column (the definitions table), pypdf row by row, and the footnote numbers glued to words.
5. Root-cause every difference in `common/` or the scheme, never in one document; add a real-text test. Regenerate every registered guideline (`scripts/regen_guidance_outputs.py`) and compare: unchanged, or the change explained.

`scripts/diff_guidance_vs_poppler.py` needs `pdftotext` (poppler); it is a development aid, not part of CI. Its declared blind spot: poppler's plain mode drops the hyphen of a word wrapped at one, so hyphens are not compared (checked by eye against `pdftotext -layout`).

## Files

- `documents/` — the registry: one module per document (URL, dates, status, layout, scheme), auto-discovered; `_model.py` holds the record and licence. A reference not listed is refused.
- `scheme.py`, `scheme_gl_2019_02.py`, `scheme_gl_2021_05.py`, `scheme_gl_2017_11.py`, `scheme_gl_2024_01.py`, `scheme_gl_2021_02.py` — body region and numbering for EBA/GL/2022/15, EBA/GL/2019/02 and EBA/GL/2021/05 (declarations only: one module per guideline that prints its structure differently).
- `fetch.py` — urllib download (timeouts and truncated bodies are `FetchFailed` too), **refuses a response that is not a PDF** (`%PDF` header and `%%EOF` trailer) rather than caching it.
- `export.py` — PDF to JSON. Pure: no network and no clock, so a rebuild is byte-identical.
- `ingest.py` — fetch, build, run `check_guidance_document`, write. Two different writes: the **source PDF** (and its `.meta.json`) is cached as soon as it passes the PDF check, before any parsing; the **JSON** is written only if the gate and the pinned paragraph count are clean. Any failure after the reference resolves, including an unexpected exception at any stage (the whole pipeline is inside one `try`), **keeps the previously served JSON** and reports `kept_existing` (a failed download, a failed gate and an unexpected exception alike); a parse that fails the gate is written to `output/guidance/eba/_failed/`, which the gateway never reads; the cached PDF is kept. `read_meta` ignores a sidecar whose sha256 is not the PDF's. The CLI always prints JSON; `error` is a string.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
