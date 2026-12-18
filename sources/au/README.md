# sources/au: Australian Commonwealth legislation

Acts and legislative instruments from the Federal Register of Legislation, parsed into the shared JSON
shape and served through `gateway/adapters/au.py`. No new dependency (stdlib `zipfile` + `xml`).

```bash
.venv/bin/python scripts/ingest_au_cli.py C2006A00169                      # title id
.venv/bin/python scripts/ingest_au_cli.py "Banking Act 1959"               # name
.venv/bin/python scripts/ingest_au_cli.py C2006A00169 --date 2024-06-01    # point in time
.venv/bin/python scripts/regen_au_outputs.py                               # offline, byte-identical
```

## What the source serves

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

## Two families of .docx

* **OPC** (`opc.py`): Acts and instruments drafted by the Office of Parliamentary Counsel. Styles are
  semantic (`ActHead1-5`, `subsection`, `paragraph`, `paragraphsub`, `Definition`, `SubsectionHead`,
  `notetext`, `Penalty`, `SO*`/`Box*`, `TOC*`). Hierarchy is read from the heading words (Part, Division,
  Schedule, Form), not the style digit.
* **Numbered-paragraph standards** (`apra.py`): APRA prudential standards. No semantic styles; "18.",
  "(a)", "(i)" are automatic list numbering, computed by `docx.py` from `numbering.xml`/`styles.xml`.

Anything an unrecognised style would silently drop raises `NotImplementedError` naming the style.

## Output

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
* **Body headings** (Chapter/Part/Division/Subdivision) are served by the gateway as title units (ids `part-2`, ...) and
  the gate reads their words from what is served, not from `outline`.
* **Simplified outlines** are `kind: "simplified_outline"` on every unit, so they cannot be cited as the law.
* **"(Repealed)" stubs** are kept (`repealed: true`) so numbering continuity holds.
* **Definitions** come from `Definition` paragraphs, one per site, no deduplication.
* **Amendments.** Endnote 4 (amendment history) is parsed into `Amendment` provenance on the Article
  (`am`/`ad`/`rep`/`rs`/`rn`, amending law named from Endnote 3). Rows for Parts/Divisions/Schedules,
  provision ranges and provisions no longer in the text are counted in `document.amendment_history`,
  not attached. Prudential standards have none.
* `preliminary` holds the cover, "About this compilation" and (for standards) the determination wording
  and the objectives box. It is gated but not served as provisions.
* Footnotes (prudential standards) are not served; their number is in `exclusions.footnotes_not_served`.

## The gate (`invariants.py::check_au_document`)

Run by every ingest and by regeneration; a failing document is written to `output/au/_failed/`, not
`output/au/`, and ingest returns `gate_failed`. It checks: contents entries (TOC5) = body ActHead5 headings
= served provisions, in order; the body text both ways as ordered word sequences per heading group (a dropped
subsection, an invented sentence or a paragraph moved across sections fails); notes as a bag of words per
group; front matter; provision numbers never going backwards and unique; unique ids; and the counted
exclusions (contents, Header paragraphs, empties, endnotes, "The Schedules" divider, footnotes).
Its docstring lists what a clean run does not prove (punctuation and case are not compared; both sides share
`docx.py`). Quirks of the source itself (a repeated "(f)" in rule 9-4 of the Rules) are `document.advisories`.
No PDF cross-check is built: pypdf of the authorised PDF is available through `common/pdf_text.py` but it
was not wired in.

## Validated documents (compilations read 2026-12-17)

AML/CTF Act 2006 (`C2006A00169`, comp. 64, and `@2024-06-01`, comp. 56), AML/CTF Rules 2025
(`F2025L01026`, comp. 1), Corporations Act 2001 (`C2004A00818`, comp. 151, 7 volumes), Corporations Regulations 2001 (`F2001B00274`, 7 volumes),
Payment Systems (Regulation) Act 1998 (`C2004A00318`), Banking Act 1959
(`C1959A00006`), Prudential Standard CPS 230 (`F2026L00475`, the 2026 re-determination; the 2023 one,
`F2023L01242`, is repealed and uses other styles, not supported).

## Tests

`sources/au/tests/test_au.py` (default tier, no network): a tiny synthetic .docx, the mutation nets, the
resolver and the adapter. `test_documents.py` (`-m documents`) re-gates and re-generates every ingested document.
