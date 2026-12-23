---
source: "au"
title: "Australia (Commonwealth Acts and legislative instruments)"
jurisdiction_key: "au"
language: "en"
authority: "official-consolidation"
fetch: "urllib"
licence: "Creative Commons (terms not confirmed; no fixture committed)"
redistributable_fixtures: false
entry_point: "scripts/ingest_au_cli.py"
regen: "scripts/regen_au_outputs.py"
gate: "sources/au/invariants.py::check_au_document"
proves: "Sections equal each volume's own contents list in order with none lost at a volume boundary; two-way text containment between the .docx paragraphs and what is served; schedule and body headings; unique ids."
does_not_prove: "That the Word compilation equals the authorised PDF; nesting where text order is unchanged."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["Word file not authorised (the PDF is)", "latest compilation may include unincorporated amendments"]
caller_traps: ["authoritative", "unincorporated amendments", "point in time"]
skill: "legislation-parser-loop"
---

# sources/au: Australian Commonwealth legislation

## Read this first

- **Not authoritative.** The Register authorises the PDF, not the Word file, so `authoritative` is false and `pdf_is_authorised` is recorded.
- **`has_commenced_unincorporated_amendments` means the latest compilation is NOT the law today.** The gateway warns; read `result.warnings`.
- **Amendment-history keys** include dotted regulation numbers and sub-regulation references. An entry attaches only when the number identifies one provision. If a number is printed twice, as with regulation 10.25.01, the citations identify their Parts and the ambiguous endnote entry is counted as unattached.
- **Uncommenced amendments look like history but are not in the text.** An amendment-history entry with `commenced: false` (underlined in the endnotes) has not commenced: the compilation text does not reflect it. `document.amendment_history` counts them (`uncommenced_amendments` attached, `uncommenced_not_attached` for provisions not yet in the text) and the gateway warns.
- **`define` entries say where they apply and which is real.** `scope` ("this Act", "section 556", "Part 5C.1") and `kind`: a `signpost` ("X has the meaning given by section 766C") only points at the real definition (`points_to`, `defined_at`) and is listed after real definitions; a `definition` with `scope` other than "this Act" is a local meaning. The text includes the unnumbered words between the paragraphs ("but does not include the following:"); the gate proves every entry holds all the words of its site.
- **Quoted replacement wording** ("were replaced by the following section:", "also including the following paragraph:") is `kind: "quoted"`, labelled through the amending provision (`section 601LC (quoted) (1)`), never as the host's own subsection. `terms_used` is always `[]` on AU units: AU does no usage tagging (not computed, not "no terms"); the gateway warns about this on document reads.
- **Point in time** via the API's `asat` (`<id>@<date>`). Multi-volume compilations (Corporations Act and Regulations, 7 volumes each) are read as one document; a missing volume fails loudly (`MissingVolume`).
- **Simplified outlines** are served typed as non-operative; Notes, Examples and Penalties stay on their provision, typed. Simplified-outline and guide paragraphs have an ordinal, and repeated definition terms carry their printed qualifier when available. Schedule provisions use "section" when their own text consistently calls them sections; otherwise they retain "clause". Free-standing schedule tables are served as citable `table_row` units.
- **Section letter suffixes do not sort alphabetically** (9AA, 9AB, 9A).
- **Unknown paragraph styles** raise `NotImplementedError` naming the style; map it deliberately, never add it to a skip list.
- **Labels are citations.** Amending-schedule units are labelled by item, and repeated printed markers are qualified by their owner or occurrence. Unnumbered form and outline paragraphs use their position in the owning provision. The gate allows a container to share the label of its own unnumbered paragraph.
- **Licence:** the Register states Creative Commons but the exact terms could not be confirmed (JavaScript page), so no fixture is committed.

## What the source is

Acts and legislative instruments from the Federal Register of Legislation, parsed into the shared JSON
shape and served through `gateway/adapters/au.py`. No new dependency (stdlib `zipfile` + `xml`).

```bash
.venv/bin/python scripts/ingest_au_cli.py C2006A00169                      # title id
.venv/bin/python scripts/ingest_au_cli.py "Banking Act 1959"               # name
.venv/bin/python scripts/ingest_au_cli.py C2006A00169 --date 2024-06-01    # point in time
.venv/bin/python scripts/regen_au_outputs.py                               # offline, byte-identical
```

### Two families of .docx
* **OPC** (`opc.py`): Acts and instruments drafted by the Office of Parliamentary Counsel. Styles are
  semantic (`ActHead1-5`, `subsection`, `paragraph`, `paragraphsub`, `Definition`, `SubsectionHead`,
  `notetext`, `Penalty`, `SO*`/`Box*`, `TOC*`). Hierarchy is read from the heading words (Part, Division,
  Schedule, Form), not the style digit.
* **Numbered-paragraph standards** (`apra.py`): APRA prudential standards. No semantic styles; "18.",
  "(a)", "(i)" are automatic list numbering, computed by `docx.py` from `numbering.xml`/`styles.xml`.

Anything an unrecognised style would silently drop raises `NotImplementedError` naming the style.

## Fetch and versions

### What the source serves
The public OData API (`https://api.prod.legislation.gov.au/v1`, no auth) has `titles` and `documents`
(one row per version x volume x format x type). There is **no provision-level structure and no
XML/HTML**: the Word file is the parse target. `fetch.py` is the client (typed errors, retry with
backoff on 429/5xx, refuses a body that is not a .docx/PDF). `resolve.py` turns a title id, name,
compilation register id or URL into a title and one version; names are resolved by the API
(exact match, else a unique substring, else an `AmbiguousReference` listing candidates).

* **Cache.** `source_documents/au/<registerId>.r<rectification>[.v<volume>].docx` (+ `.pdf`) and
  `<slug>.meta.json` (the title row and chosen version, so regeneration needs no network).
* **Slug / document id.** `C2006A00169` is the current text; `C2006A00169@2024-06-01` is the version in
  force on that day (latest `start` <= date), its own document. A pinned register id is dated by its start.
* **Authorised.** The Register authorises the **PDF** of a compilation; its Word and Epub renderings are
  `isAuthorised: false`. The `document` block records `is_authorised` (the Word file parsed),
  `pdf_is_authorised`, and `authoritative` (= `is_authorised`, so false for every Word parse today).
  Among versions sharing a start date an authorised, highest-rectification one is preferred.
* **`has_commenced_unincorporated_amendments`** is in the document block, and the gateway adapter's
  `warnings()` surfaces it in `get`'s `result.warnings`.
* **Multi-volume compilations** (Corporations Act 2001 and Regulations 2001: 7 volumes each) are fetched whole and read as ONE
  document in volume order (`volumes.py`). The repeated cover/"About" of volumes 2..N and a Part/Division heading repeated at the top of a
  volume are dropped and counted (`document.volume_detail`). The gate checks each volume's contents against its body, that the volume
  count matches the API (Word and PDF rows) and that no section is lost or duplicated at a boundary. A missing volume is `fetch_failed`,
  never a shorter document.

## Mapping to the shared schema

### Output
Same keys as `sources/uk` (`document`, `preliminary`, `recitals` (empty), `articles`, `annexes`,
`definitions`, `explanatory_notes`) plus `outline` (headings, provisions and schedule items in document
order). `common/schema.py` is unchanged: `sources/au/model.py` subclasses it with optional fields.

* `label` is the citation: `section 12A(1)(a)(i)`, `section 5, definition of "ADI" (a)`,
  `Schedule 2 clause 3(1)`, `paragraph 18(a)`. The unit noun (`section`/`rule`/`regulation`/`clause`)
  is `section` for Acts and, for instruments, whichever of "this section/rule/regulation/clause" the text
  uses most (the AML/CTF Rules 2025 call theirs sections); prudential standards use `paragraph`.
* **Typed content.** Notes, Examples, Penalties, tables and forms are `notes` on the unit they follow
  (`type` note|example|penalty|table|form|heading), never glued into the text. They attach to the
  enclosing subsection or definition; `after` records the innermost unit they followed. Closing words
  (`subsection2`) become `trailing_text`, of the point above them when more points follow.
* **Continuation text** (`subsection2`, or an unlabelled `paragraph`/`paragraphsub` such as "including any
  circumstances ...", "if:", "(as the case requires); and") belongs to the item whose lead-in introduced the list it
  follows (the deepest open item at or above its own style level), never to the last item printed. The owner
  keeps it where it was printed: after its last sub-point -> `trailing_text`; before its first -> the end of `text`;
  BETWEEN two sub-points ("if:" between (ii) and (iii)) -> `interstitial: [{"after": <id of the sub-point above>, "text"}]`,
  and the later items stay the owner's sub-points ((iii)-(v) are s 189(b)(iii)-(v)). The gateway serves an interstitial
  as its own unit `<owner id>-cont-<n>` right after the sub-point it follows, and the gate walks it in that position.
  A note that follows such text is anchored (`after`) on the owner. A paragraph whose text starts with a list marker
  ("(c) <tab>", marker plus spaces before the tab) is always a labelled point, whatever its style; "; and (e)<tab>..."
  typed into one paragraph closes the item above and opens (e). Known gap: numbered form lists ("1.<tab>About ...") are
  not markers and stay as running text.
* **Penalty lists.** The amounts a `Penalty:` / `Civil penalty:` paragraph lists as "(a) for an individual - ..." are part of the
  penalty note, not paragraphs of the offence. An unstyled lettered paragraph ("\\t(a)\\t...", s 675(2)) is given the list level its
  marker and the open items imply; an unnumbered paragraph that still starts with a marker, or a lettered subsection among numbered
  ones, fails the gate.
* **Unstyled definitions** (an italic term after an "In this Act:" lead-in without the `Definition` style: ss 416, 994A, 283BHA(4)) are read as
  definitions; a term the source italicises only in part ("*on* a financial market", "*increase* voting power") takes up to three
  following plain words; a lead-in "In this X:" with no definition under it is an advisory.
* **Formulas and other drawings.** A displayed formula is a Word drawing whose alt text carries its words; each is
  served as a `formula` note (text = the alt text) on the unit it follows. Every other drawing (no alt text, cover art,
  anything outside the body) is counted in `document.exclusions.graphics_omitted`; the gate recomputes both counts and
  compares the formula words as notes. Symbol/Webdings glyphs (`w:sym` or U+F0xx) are mapped deliberately (bullet,
  arrow, spacer, check box); an unmapped one raises, and the gate rejects any private-use character in served text.
* **Merged table cells** (`w:gridSpan`) are placed in the grid column they start in, so a data cell sits under its header.
* **Not operative.** `kind` is `simplified_outline` (label "section 1100E (simplified outline)"), `guide` (a "Small
  business guide" Part summarising the Act: label "Part 1.5 guide, section 3", its own ids, never colliding with the
  Act's section 3) or `quoted` (an amending provision's new wording printed inside a provision, e.g. s 1317DATB's
  quoted "(6)": unnumbered, label "section 1317DATB (quoted)", its marker kept as text).
* **Gateway units.** A subsection's italic heading is the unit's `heading` field, not part of `text`; interstitial and closing units
  are labelled "<owner label>, continuation" / ", closing words"; a Division or Subdivision is labelled and id'd from its Part
  ("Part 7.9, Division 3", `part-7-9-division-3`). Multiple continuation units use their order in the provision.
* **Body headings** (Chapter/Part/Division/Subdivision) are served by the gateway as title units (ids `part-2`, ...) and
  the gate reads their words from what is served, not from `outline`.
* **Simplified outlines** are `kind: "simplified_outline"` on every unit, so they cannot be cited as the law.
* **"(Repealed)" stubs** are kept (`repealed: true`) so numbering continuity holds.
* **Definitions** come from `Definition` paragraphs, one per site, no deduplication.
* **Amendments.** (Matched on the exact provision number, so 323DAAA is not 323DAA; the "Small business guide" pseudo-sections
  numbered 1..12 are never a target; the gate checks every attached entry names its unit's number.) Endnote 4 (amendment history) is parsed into `Amendment` provenance on the Article
  (`am`/`ad`/`rep`/`rs`/`rn`, amending law named from Endnote 3). Rows for Parts/Divisions/Schedules,
  provision ranges and provisions no longer in the text are counted in `document.amendment_history`,
  not attached. Prudential standards have none.
* `preliminary` holds the cover, "About this compilation" and (for standards) the determination wording
  and the objectives box. It is gated but not served as provisions.
* Footnotes (prudential standards) are not served; their number is in `exclusions.footnotes_not_served`.

## Verification gate

### Freshness
An undated title id means "the latest compilation". `<slug>.meta.json` records `fetched_at`; the stored title row is reused for `STALE_DAYS` (7) days, then the Register is asked again (a meta with no `fetched_at` counts as stale; if the Register cannot be reached the cached compilation is used and the result says `stale: true`). `ingest` returns `age_days` and, while it is more than 0, a `hint`. A dated version is a fixed compilation and never goes stale. Downloads are checked (a complete Word zip, a PDF with its trailer) before they are cached and a cached `.docx` that fails is refused with a hint to re-fetch with `--force`.

### The gate (`invariants.py::check_au_document`)
Run by every ingest and by regeneration; a failing document is written to `output/au/_failed/`, not
`output/au/`, and ingest returns `gate_failed`. It checks: contents entries (TOC5) = body ActHead5 headings
= served provisions, in order; the body text both ways as ordered word sequences per heading group (a dropped
subsection, an invented sentence or a paragraph moved across sections fails); notes as a bag of words per
group; front matter; provision numbers never going backwards and unique; unique ids; and the counted
exclusions (contents, Header paragraphs, empties, endnotes, "The Schedules" divider, footnotes).
It also checks that every glossary entry holds all the words of its definition site (including the unnumbered words between
paragraphs), that every attached amendment names its unit's number, and that no subsection is lettered among numbered ones.
Its docstring lists what a clean run does not prove (punctuation and case are not compared; both sides share
`docx.py`). Quirks of the source itself (a repeated "(f)" in rule 9-4 of the Rules) are `document.advisories`.
The gate checks citation uniqueness across parsed and gateway-generated units. A container and its own unnumbered child may share a citation. Other repeats fail with the label and the unit IDs.
No PDF cross-check is built: pypdf of the authorised PDF is available through `common/pdf_text.py` but it
was not wired in.

## Documents tested against

Gateway `layer`: the Acts and the Corporations Regulations are `legislation`; the AML/CTF Rules 2025 (AUSTRAC) and the APRA prudential standard are `rules` (`gateway/adapters/au.py::REGULATOR_RULES`).

| Document | Register id | Notes |
|---|---|---|
| AML/CTF Act 2006 | `C2006A00169` | comp. 64, and `@2024-06-01` comp. 56 |
| AML/CTF Rules 2025 | `F2025L01026` | comp. 1 |
| Corporations Act 2001 | `C2004A00818` | comp. 151, 7 volumes |
| Corporations Regulations 2001 | `F2001B00274` | 7 volumes |
| Payment Systems (Regulation) Act 1998 | `C2004A00318` | |
| Banking Act 1959 | `C1959A00006` | |
| Prudential Standard CPS 230 | `F2026L00475` | 2026 re-determination; the repealed 2023 one (`F2023L01242`) uses other styles, not supported |

### Validated documents (compilations read 2026-12-17)
AML/CTF Act 2006 (`C2006A00169`, comp. 64, and `@2024-06-01`, comp. 56), AML/CTF Rules 2025
(`F2025L01026`, comp. 1), Corporations Act 2001 (`C2004A00818`, comp. 151, 7 volumes), Corporations Regulations 2001 (`F2001B00274`, 7 volumes),
Payment Systems (Regulation) Act 1998 (`C2004A00318`), Banking Act 1959
(`C1959A00006`), Prudential Standard CPS 230 (`F2026L00475`, the 2026 re-determination; the 2023 one,
`F2023L01242`, is repealed and uses other styles, not supported).

The #36 spot checks used the current Register Word compilations. The Regulations' Endnote 4 prints dotted regulation numbers, for example `r. 1.0.03`. In the AML/CTF Act, the definitions of goldsmiths’ or silversmiths’ wares and virtual examination technology are local to sections 5A and 172E. The Banking Act PDF confirms the interpretation lists at sections 66(4), 66AA(10) and 66A(2). They explain how references operate, accounting for the glossary lead-in advisories. In the authorised CPS 230 PDF, paragraph 32 gives the 72-hour notice deadline and paragraph 33(a) requires a critical-operations register. The PDF's July 2026 heading and the Register's 29 April 2026 registration date describe different things. The `start` field records the Register metadata.

## Known limits and not modelled

n/a as a separate section: see the traps above.

## Licence

n/a as a separate section: see the Licence line in Read this first.

## Tests

`sources/au/tests/test_au.py` (default tier, no network): a tiny synthetic .docx, the mutation nets, the
resolver and the adapter. `test_documents.py` (`-m documents`) re-gates and re-generates every ingested document.

## Adding a document

n/a as a separate section: the procedure is in the generic `legislation-parser-loop` skill, section au.

## Files

- `apra.py`: Walker for APRA prudential standards (and other numbered-paragraph instruments).
- `definitions.py`: Glossary for `define`: every Definition-style entry, one per definition SITE.
- `docx.py`: Read a Federal Register .docx with the standard library only.
- `endnotes.py`: Endnote 4 (amendment history) as Amendment provenance, plus Endnote 3 names.
- `export.py`: Assemble a parsed Australian document into the shared JSON shape.
- `fetch.py`: Client for the Federal Register of Legislation's public OData API.
- `ingest.py`: Public entry point: resolve a Federal Register reference, fetch, parse, gate, write.
- `invariants.py`: The gate for a parsed Australian document: `check_au_document(docx, data)`.
- `model.py`: Australian additions to the shared output schema.
- `opc.py`: Walker for Acts and instruments drafted by the Office of Parliamentary Counsel.
- `resolve.py`: Resolve a Federal Register reference to a title and one version of it.
- `volumes.py`: Multi-volume compilations read as ONE document.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
