---
source: "ie"
title: "Ireland (Irish Statute Book, Law Reform Commission)"
jurisdiction_key: "ie"
language: "en"
authority: "official-as-enacted"
fetch: "urllib"
licence: "Oireachtas (Open Data) PSI Licence (CC BY 4.0)"
redistributable_fixtures: true
entry_point: "scripts/ingest_ie_cli.py"
regen: "scripts/regen_ie_outputs.py"
gate: "sources/ie/invariants.py::check_ie_document"
proves: "Acts: every TOC section once and two-way text containment against the XML; S.I.s: block tiling against the HTML, its contents list and the eISB PDF text; numbering continuity, no empty nodes."
does_not_prove: "Nesting depth when the word order is unchanged; anything about later amendments to S.I.s."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["S.I.s as made, no consolidation", "LRC Revised Acts not authoritative", "S.I. structure derived from text markers"]
caller_traps: ["as made", "authoritative", "ambiguous title", "quoted amending text"]
skill: "legislation-parser-loop"
---

# Irish legislation (Irish Statute Book, Law Reform Commission)

## Read this first

- **Versions are never silently current.** S.I.s are `version: "as_made"`: Ireland publishes no consolidation of S.I.s, so later amendments are not reflected. Revised Acts carry `updated_to` and `authoritative: false` (the LRC disclaims accuracy); the as-enacted text is the official one (`act/2010/6@enacted`). The gateway warns on both.
- **Ambiguous titles.** "Data Protection Act 2018" is also a UK Act. Through the gateway a bare title is `ambiguous` while the UK Act is also cached: `result.candidates` lists both and `jurisdiction` or `source` chooses. `AMBIGUOUS_TITLES` in `resolve.py` stays: it still resolves the title when only Ireland is cached or `source="ie"` is given, keeps the UK adapter from guessing the title, and every answer from that document carries a warning naming the UK Act.
- **Quoted amending text** is served under the amending provision, never as this instrument's provisions or glossary entries.
- **S.I. structure is derived.** eISB serves no XML for S.I.s, only flat HTML with no structural markup, so `sihtml.py` derives structure from text markers; this is the riskier path.
- **The official PDF is the ground truth, and every known defect in the official HTML/XML is declared in one place: `sources/ie/source_defects.py`.** Per document it records the location, what the source says, what the PDF says and the repair kind (typos, lost apostrophes and letters, a merged table row, a picture whose text is only in the PDF). The parser and the gate use that registry (the gate fails if the repairs the PDF evidences differ from it, in either direction), and each repair is listed in `document.parse_notes.source_repairs`. Typos that the PDF prints too (the legislation itself is wrong) are kept as printed and listed there as `kept_as_printed`: do not "fix" them. The gate checks the documented source and PDF wording, including the known S.I. 6/2018 placeholder difference and the 27 stray `>` characters in the enacted XML of Act 3/2021; it does not independently establish each passage’s location. **If a later official amending instrument changes the text, the newer instrument's PDF wins**: re-check the entry and update or remove it.
- **Pictures.** An Act's `<graphic>` that carries text (act/2023/5 section 79 replaces two Schedule rows with images) is transcribed from the PDF through the registry (`image_text_from_pdf`) and the gate checks the transcription occurs in the PDF. Decorative pictures (the harp) are counted, and any other picture is counted under `parse_notes.graphics.omitted`, with a gateway warning. S.I. HTML has no pictures that carry text.
- **Labels cite the provision as a reader would.** A point inside a definition is `Regulation 7, definition of “contravene”, (a)` (as for Canada); a keyless definition unit carries its term. A quoted amending block is split at its own top-level markers into separate `-q<n>` units labelled through the amending provision (`Regulation 142(4), inserted section 25H`). Schedule sub-paragraphs nest under their numbered paragraph (`paragraph 3(2)(a)`; a leading "(1)" stays in the parent's text). A lead-in with no marker ("where-", "by making -") is the parent's continuation text, or its `trailing_text` when it follows the children, never a point of its own.
- **Unnumbered lines have a citation.** Form prose and formula lines carry a `text block` ordinal within their owning provision or schedule. The ordinal comes from reading order. A definition with a printed "in relation to" qualifier carries that qualifier in its label. Closing words belong to the same provision and share its label. Any other shared labels reported in the run notes can be disambiguated by `id`.
- **The as-made gap.** `in_force_from` is populated only for explicit lists of regulations or numbered paragraphs assigned a calendar date in a commencement provision. General commencement, exceptions and conditional dates are not inferred; a missing date does not mean a provision has commenced. S.I.s are as made, so later amendments are not reflected.
- **Label** is capitalised for S.I.s ("Regulation 5(1)(a)") and lower case for Acts ("section 25(1)(a)").
- **Gate does not prove nesting depth** when the word order is unchanged.

## What the source is

Self-contained source module in the same shape as `sources/uk`: it converts Irish Acts and
statutory instruments into the shared JSON schema (`common/schema.py`), at section/regulation,
subsection and paragraph granularity, and serves them through the gateway (`gateway/adapters/ie.py`).


> **Citing provisions.** Read the `label` field: `section 25(1)(a)` for an Act, `Regulation 5(1)(a)`
> for a statutory instrument, `Schedule 2, paragraph 3` for a schedule item. The class names
> (`Article`, `Paragraph`, `Point`) are EUR-Lex-flavoured, as for the UK.

## Fetch and versions

### Which text you are reading
- **Revised Acts are not authoritative.** The Law Reform Commission (LRC) consolidates an Act with
  its later amendments and says plainly that the result is an unofficial administrative
  consolidation. `document.authoritative` is `false`, `document.version` is `"revised"`,
  `document.updated_to` is the date it is current to, and `document.notice` says so. Every
  gateway provision carries the same three fields.
- **The LRC revises only some Acts.** For an Act with no revision (Act 3/2021) the default falls back
  to the text as enacted (`version: "as_made"`, `authoritative: true`). Ask for the enacted text of
  any Act explicitly with `act/2010/6@enacted` (a separate document, listed by neither `documents()`
  nor a plain search).
- **S.I.s are only ever as made.** The Statute Book never consolidates a statutory instrument, so
  later amendments are not applied. `document.changes` lists the instruments the S.I. amends,
  `document.based_on` its enabling powers, `document.transposes` the EU directive it implements
  (older S.I.s, such as 183/2011, carry no machine-readable metadata, and these are empty).
  A request for a "revised" S.I. is refused rather than answered with the as-made text.
- Point-in-time versions are not supported (the LRC serves its current revision only).

## Mapping to the shared schema

### Output shape
The UK shape (`document`, `preliminary`, `recitals`, `articles`, `annexes`, `definitions`,
`explanatory_notes`) plus four Irish keys:

- `structure`: parts and chapters, each with the ids of the sections it holds.
- `footnotes`: `{id, marker, text, provision}`. They are mostly Official Journal citations. Not
  served by the gateway (they are references, not law).
- `contents` (S.I.s): the publisher's own contents list, kept as an independent outline.
- `closing` (S.I.s): the signature block ("GIVEN under my Official Seal ...").
- `parse_notes`: `warnings` (must be empty), `gaps` (source quirks, listed, informational),
  `tiling` (S.I.s: which source blocks make each unit) and `pdf_differences` (see the gate).

### Gateway
`gateway/adapters/ie.py` answers `get`, `search`, `define`, `validate` and `ingest`. It is not yet in
`gateway/registry.py`'s `ADAPTERS` (one line, `"ie": ie`).

## Verification gate

### The gate (`check_ie_document`)
Run on every document `ingest` and `regen` write, before anything is written to `output/ie/`: a failing parse goes to
`output/ie/_failed/` (never served) and `ingest` returns `gate_failed` with `kept_existing`: a first ingest that fails serves nothing; a re-ingest that fails keeps the previously served file. Every document, Act or S.I., must also pass `check_shape`: every id unique (a lead paragraph never
reuses its article's id), no unit that is only "and"/"or", no node with neither text nor children, no
stray ">", no ordinal with the wrong suffix. Mechanical, not a second reading.

Acts, against the XML: the section ids equal the output ids in order; the contents list names each
section once; the ordered words of every section, schedule item, title and footnote equal the source
subtree's (an independent extractor, excluding annotations and change markers); every change id has a
non-empty note and the type its note's verb names, with the disagreements counted; no stray ">" ; section and subsection numbers run in turn; ids are unique; the builder raised no warnings.

S.I.s, against the HTML and the PDF: every text block of the instrument lands in exactly one output
unit (`parse_notes.tiling`), the units run in source order, and each unit's words (marker keys
included) equal its blocks'; the HTML's own contents list equals the regulations, parts and
chapters served; regulation and paragraph numbers run in turn; and the unit's letters and digits
occur, in order, in the PDF text eISB publishes beside it, with at most 1% of the PDF text unused.
The PDF comparison is approximate on purpose: pypdf drops the typeset "Th" and "St" glyphs, so a
capitalised "Th"/"St" at a word start is optional, ordinal suffixes are optional (the HTML has
"25st March" where the PDF has "25th"), and accented letters are ignored ("vis--vis" in the HTML).
A block that differs from the PDF by a few characters is accepted and recorded under
`parse_notes.pdf_differences` (S.I. 6/2018 regulation 142: the HTML says "S.I. No. 6 of 2018", the PDF
still says "XX of 2018"). A table row whose cells the PDF interleaves is matched by its letters, and identical rows repeated in
several parts of a schedule each claim their own occurrence in the PDF. The imprint on the last page is cut
off at its first line, so an explanatory note sharing that page is still checked.

What a clean run does not prove: that a sub-paragraph boundary is in the right place when the words are
unchanged (the checks see words in order, not nesting); that an error present in both renderings of an
S.I. is absent; that a change confined to the letter pairs "th" or "st" is not hidden from the PDF
comparison (the HTML tile check still sees it); that unquoted amending text that looks like ordinary
numbered text was recognised as quoted. Read it as "no invented words, no dropped or moved unit,
numbering continuous", not "verified correct".

## Documents tested against

Validated instruments (first wave, financial services and anti-money-laundering):

| Instrument | Source | Served as |
|---|---|---|
| Criminal Justice (Money Laundering and Terrorist Financing) Act 2010 (No. 6 of 2010) | LRC revised XML | `act/2010/6` |
| Data Protection Act 2018 (No. 7 of 2018) | LRC revised XML | `act/2018/7` |
| Central Bank (Supervision and Enforcement) Act 2013 (No. 26 of 2013) | LRC revised XML | `act/2013/26` |
| Criminal Justice (Money Laundering and Terrorist Financing) (Amendment) Act 2021 (No. 3 of 2021) | eISB enacted XML (no revision exists) | `act/2021/3` |
| European Union (Payment Services) Regulations 2018 (S.I. No. 6 of 2018) | eISB HTML + PDF, as made | `si/2018/6` |
| European Communities (Electronic Money) Regulations 2011 (S.I. No. 183 of 2011) | eISB HTML + PDF, as made | `si/2011/183` |
| Central Bank Reform Act 2010 (Section 17A) (Standards for Business) Regulations 2025 (S.I. No. 80 of 2025) | eISB HTML + PDF, as made | `si/2025/80` |
| Central Bank (Supervision and Enforcement) Act 2013 (Section 48) (Consumer Protection) Regulations 2025 (S.I. No. 81 of 2025) | eISB HTML + PDF, as made | `si/2025/81` |
| European Union (Markets in Crypto-Assets) Regulations 2024 (S.I. No. 607 of 2024) | eISB HTML + PDF, as made | `si/2024/607` |
| Central Bank (Supervision and Enforcement) Act 2013 (Section 48(1)) (Senior Executive Accountability Regime) Regulations 2024 (S.I. No. 147 of 2024) | eISB HTML + PDF, as made | `si/2024/147` |
| European Union (Markets in Financial Instruments) Regulations 2017 (S.I. No. 375 of 2017) | eISB HTML + PDF, as made | `si/2017/375` |
| Central Bank (Supervision and Enforcement) Act 2013 (Section 48(1)) Minimum Competency Regulations 2017 (S.I. No. 391 of 2017) | eISB HTML + PDF, as made | `si/2017/391` |
| Central Bank (Supervision and Enforcement) Act 2013 (Section 48(1)) (Investment Firms) Regulations 2023 (S.I. No. 10 of 2023) | eISB HTML + PDF, as made | `si/2023/10` |
| Central Bank (Individual Accountability Framework) Act 2023 (No. 5 of 2023) | eISB enacted XML (no revision exists; the XML carries no ids, they are derived) | `act/2023/5` |

## Known limits and not modelled

### Traps this parser meets
Acts (XML):

- **Amending Acts quote another Act's text.** Quoted text is kept whole as an unnumbered point
  (`id` `...-q1`, empty `key`), never split into numbered provisions of this Act and never mined
  for definitions. Some amending Acts print the inserted text without quotation marks and only a
  deeper indent; that indent is what marks it.
- **Entity elements** (`emdash`, `odq`, `cdq`, `euro` ...) are expanded; an unknown element raises
  `NotImplementedError` rather than being dropped.
- **Revised text carries change markers** (`<?change id=... type=addition|subs|repeal?>`) tied to
  f-notes in annotation divs. Each becomes an `Amendment` with its note. c-notes and e-notes
  (commencement and editorial notes) are not captured.
- Inserted sections print the title before the number; some inserted sections have no number
  element (the id suffix is used). Enacted XML numbers read `1.`; its contents list has no links.
- Schedules are served as one `Annex` (tables become `" | "`-separated rows, as for the UK). A schedule
  line "3. Execution ..." followed by "(a)", "(b)" is paragraph 3 with sub-items `paragraph 3(a)`,
  `3(b)` (the printed marker is the `key`, not repeated in the text); a "(a)" is nested only under a
  numbered paragraph or a line ending in a colon.
- **An amendment's type is the f-note's leading verb**, not the change marker's: the LRC types a marker
  "subs" on text its own note calls "Inserted". `Inserted` is an addition, `Substituted` a substitution,
  `Deleted`/`Repealed` a repeal; "Substituted Deleted (...)" is read by its first verb; the marker's type
  is only the fallback for a note with no verb. Disagreements are an advisory count in
  `parse_notes.amendment_type_disagreements` (the gate recomputes it from the XML).
- **Stray ">" in the enacted XML** ("means the >Criminal Justice ... Act 2010"): eISB lost the start of a
  cross-reference and left the ">" behind. It is removed from the text and counted in
  `parse_notes.source_artefacts.stray_gt_removed`.
- A repealed provision whose text the LRC prints as "[...]" is served with the text `[…]` (and its repeal
  amendment), never as an empty node.

Statutory instruments (HTML):

- eISB publishes S.I. HTML as one layout table of unstyled paragraphs: no element says "regulation 5".
  A regulation is recognised only as the **next number in turn** (12 then 13, or 12A), so a numbered
  line inside an amending quotation is not mistaken for a new regulation. An italic, unnumbered,
  non-centred line is the heading of the next regulation; centred `Part 1`/`Chapter 2`/`SCHEDULE 1`
  lines open structure. Nested tables are schedules or the contents list.
- A signature block and then an EXPLANATORY NOTE end the law; the note is kept apart (`explanatory_notes`)
  and not served. Footnote definitions sit at the end of the document and are attached to the
  unit that references them.
- **The HTML has typos the PDF does not** ("25st March", "vis--vis" for "vis-à-vis" (the HTML has no
  entity for the "à"), "anti- corruption", "0.5,where", "(i)the name"). Each is repaired from the eISB PDF
  and only where the PDF shows the corrected form (`sihtml.repair_blocks`); every repair is listed in
  `parse_notes.source_repairs` and the gate re-derives the same list. Bullet glyphs follow the HTML
  (`•`), not the PDF's `✓` / `➢`.
- A reference line printed above a PART heading ("Regulation 80") is the first line of the part it opens
  (id `SCHED-r<n>`), not the last item of the part above. One printed above the SCHEDULE heading
  ("Regulations 79 to 81") is named furniture: kept in `parse_notes.furniture` and its own tiling unit,
  not served as text of the regulation above it.
- Closing words after a list ("..., the Bank may refuse") are the `trailing_text` of the node whose list
  they close; a bare "and"/"or" line between two items is appended to the item it follows. An unnumbered
  lead paragraph has the id `<article>-p<n>`, never the article's own id. What stays an unkeyed point:
  defined terms and the lead of a further list.
- **Quoted amending text never feeds the glossary.** A definition inside "... is substituted by the
  following: "(5) In this Regulation, "unregulated activities" means ..."" defines a term of the OTHER
  instrument, so it is kept whole as a `-q<n>` point and is not a definition of this one (S.I. 81/2025
  regulation 419(2) quotes "unregulated activities" and the glossary rightly lacks it). A list that
  merely mentions "inserting the appropriate information" is not an amendment: the intro must name the
  amending verb before "the following".
- **Source typos repaired from the PDF** (all listed in `parse_notes.source_repairs`, re-derived by the gate): a
  roman marker whose capital the HTML lost (`(i)` for `(I)`, 10/2023), a stray `>` on a heading (`PART 4>`,
  375/2017), and a regulation heading the HTML omits but the contents list and the PDF both print above the
  regulation's number (`missing_heading`, 375/2017 regulation 119, inserted as an italic block). A regulation
  printed without its full stop (`76 (1) An investment firm`, in the PDF too) is accepted before a first
  subsection when it is the next number in turn, and is listed in `gaps`.
- Schedule headings need not be centred (`Schedule 1` justified, bold `Part 1` lines, S.I. 147/2024), an
  unnumbered `Schedule - Title` / `Schedule, Part 1` is read (10/2023), roman Part numerals (`PART I`) and
  letter markers `(aa)`..`(ab)` after `(z)` and numerals past four letters (`(xviii)`) are read, and a
  `, and` line joins the item above it.
- Some S.I.s number a sub-list with unbracketed `I.`, `II.`; some lines are unnumbered first paragraphs
  (`gaps` lists "Regulation 167: (2) with no (1) before it", a source quirk, not a parse failure).

- **Declared repairs, not guesses.** Repair rules are mechanical and PDF-evidenced (`sihtml.repair_blocks`): lost possessive apostrophes ("firms annual" for "firm’s annual", 375/2017, 391/2017, 6/2018), a number glued to a word ("20working"), a heading word that leaked into the next heading (10/2023 regulation 90, `heading_split`), and one table row pair merged into one cell set (10/2023 Schedule Part 4, `table_row_split`). Revised Acts have no PDF, so only the enacted Acts could be scanned for the same patterns (none found).
- **Schedule tables.** A row opening with an item number or code ("28. | PCF-53 ...") is a point keyed by it (`item 28.`); other rows are `row n`. A nested-table row "Part N | Title" opens a titled Part (S.I. 147/2024 Schedule 1) and a one-row heading above a column header is the schedule's title.

## Licence

Oireachtas (Open Data) PSI Licence, which incorporates CC BY 4.0: attribute the Houses of the Oireachtas /
Irish Statute Book and the Law Reform Commission; the licence text is in every output's
`document.licence`.

## Tests

Per-change tier (`sources/ie/tests/test_ie.py`, about a third of a second): the resolver, the cache and
fallback rules of fetch (mocked), the marker tree, the shape of one revised Act slice, one enacted Act
slice and one whole S.I. (committed under `tests/fixtures/`, see its README), the mutation nets (a
dropped, moved, swapped or shortened provision must fail the gate, for an Act and an S.I.), and the
gateway adapter. `test_documents.py` is the `documents` tier: every fetched instrument passes its gate
with the expected counts, is served whole by the adapter, survives the same mutations, and regenerates
identically; one `network` test ingests Act 3/2021 live.

## Adding a document

n/a as a separate section: the procedure is in the generic `legislation-parser-loop` skill, section ie.

## Files

- `resolve.py` (pure): `act/Y/N`, `si/Y/N`, `S.I. No. 6 of 2018`, `Act 6 of 2010`, the short titles in
  scope, `irishstatutebook.ie/eli/...`, the old `/Y/en/act/pub/NNNN/` form. Refuses EUR-Lex, UK,
  other hosts, point-in-time, Irish-language (`ga`) and revised S.I. references.
- `fetch.py`: plain `urllib`, no browser; refuses a 200 that is not the expected format. S.I.s fetch
  the HTML and the PDF; an Act asks the LRC first and falls back to the enacted XML on a 404.
- `xmlact.py`: walker for the Acts' XML (`legislation.dtd`): sections, parts, chapters, schedules,
  tables, footnotes, `<?change?>` amendment markers, annotation notes.
- `sihtml.py`: walker for S.I. HTML (see traps below).
- `levels.py`: the marker tree builder shared by both: `(1)`, `(a)`, `(i)`, `(I)`, `(A)` and `I.` markers
  become paragraphs, points and sub-points.
- `amendments.py`, `definitions.py`, `export.py`, `ingest.py`, `invariants.py` (+ `sicheck.py`, the S.I. gate).
- `tests/`: see its own section below.

Entry points: `scripts/ingest_ie_cli.py <ref>` (fetch, parse, gate, write `output/ie/<slug>.json`),
`scripts/regen_ie_outputs.py` (unconditional rewrite of every cached instrument; two runs are
byte-identical). Cached sources are `source_documents/ie/{act|si}-<Y>-<N>.{revised|enacted|made}.{xml|html|pdf}`.

## Gateway `layer`

`legislation` is made by the Oireachtas or a Minister; `rules` is a statutory instrument the Central Bank of Ireland
makes in its own name. The maker is read from each instrument's enacting words in `source_documents/ie/si-*.made.txt`
(the parsed output does not keep them, so `gateway/adapters/ie.py::CENTRAL_BANK_RULES` is a declared list, checked
against the source text on 2026-12-20):

| S.I. | Made by | Layer |
|---|---|---|
| 2011/183, 2017/375, 2018/6, 2024/607 | "I, ..., Minister for Finance, in exercise of the powers conferred on me" | legislation |
| 2017/391, 2023/10, 2024/147, 2025/81 | "In exercise of the powers conferred on the Central Bank of Ireland ... section 48 ... hereby makes" | rules |
| 2025/80 | "... Central Bank of Ireland ... section 17A(2) of the Central Bank Reform Act 2010 ... hereby makes" | rules |

The five Acts are `legislation`.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
