---
source: "ca"
title: "Canada (federal Acts and regulations, English)"
jurisdiction_key: "ca"
language: "en"
authority: "official-consolidation"
fetch: "urllib"
licence: "Open Government Licence - Canada"
redistributable_fixtures: true
entry_point: "scripts/ingest_ca_cli.py"
regen: "scripts/regen_ca_outputs.py"
gate: "sources/ca/invariants.py::check_ca_document"
proves: "Order-sensitive node-by-node word-sequence containment in both directions, every CALS table cell in order, counts, unique ids, non-empty definitions and statuses."
does_not_prove: "Nesting level (a node moved to another parent at the same document position), word order inside one quoted AmendedText block relative to its children, identical siblings exchanged, and any error in the XML itself."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["English only", "current consolidation only", "federal only"]
caller_traps: ["status", "English only", "quoted text"]
skill: "none"
---

# Canada (federal Acts and regulations, English)

## Read this first

- **English only.** `document.language` is `"en"`; French is equally authoritative and not ingested (`authoritative_languages` says so). Never present the English as the only authoritative text.
- **Check `status` before quoting a unit as current.** Repealed ("[Repealed, ...]" stub kept as text), `not_in_force` (`in-force="no"` or a future start date, also in `in_force_from`) and "" are all kept, never dropped or merged.
- **Quoted amending text** (`<AmendedText>`) is a labelled "[quoted text]" point inside the "Amendments not in force" schedule, never in the body or glossary, and never tagged.
- **Glossary entries are real definition sites only** (a cross-reference such as "the definition foreign bank in section 2" is not one); repealed definitions stay, marked, and tag nothing.
- **Tables:** each CALS table is `header_rows`/`rows` with `spans`; the gateway serves it as `table_row`. Row-level in-force dates are not carried.
- **Gate blind spots:** nesting level, word order inside one quoted block, identical siblings exchanged, errors in the XML itself. Read a clean run as "no dropped, invented, moved or reordered words per node".
- **HTML cross-check, partly run (2026-12-19):** `verify_html.py` compared the Bank Act and the PCMLTFA with the Justice Laws full-text pages (see "Independent check"); the other seven documents are NOT yet compared because the site's Cloudflare check needs a person to click for every page.
- Only the current consolidation exists; federal only (securities and OSFI/FINTRAC guidance are separate sources). The source's own typos are reproduced (the Bank Act prints "abona fide").

### Behaviour a caller must know
- **Repealed provisions are kept.** `<Repealed>[Repealed, SOR/94-289, s. 1]</Repealed>` stays as the node's text and the node gets `status: "repealed"` (the gateway unit carries `status` too).
- **Not-yet-in-force provisions are served, marked.** `in-force="no"` (the Retail Payment Activities Act's Part 6, ss. 99-100, today) gives `status: "not_in_force"` on the article and its children; a future `lims:inforce-start-date` also sets `Article.in_force_from`. Read `status` before quoting a unit as current law. The "Amendments not in force" and "Related provisions" schedules are served as annexes; the text of a future amendment quoted there (`<AmendedText>`) is a `Point` (`quoted: true`, also on every point nested in it) labelled "... [quoted text]" (one marker per block; nested points read "section 54(1) [quoted text], (1.1)") and is never mixed into the body, the glossary or `terms_used` (`common/tagging.py` skips `quoted` points).
- **Repealed markers.** A node is `repealed` when its first `<Text>` is only a "[Repealed, ...]" stub: alone, after the term it used to define (`<DefinedTermEn>foreign bank subsidiary</DefinedTermEn><Repealed>...`, with a space inserted between the two in `text`), or before a French gloss. The lead paragraph of a repealed (or not-in-force) section carries the section's status. A repealed paragraph inside a live definition does not make the definition repealed. A repealed definition stays in the glossary with `status: "repealed"` (`CaDefinition`) so `define` callers can tell, and it tags nothing in `terms_used`.
- **Text that interrupts a list is served in place.** Nine Bank Act sections (96, 426, 427, 428, 477, 478, 497, 939, 940; ten owners) print continued text between two list items ("together with", "if the aggregate value of"). Such a `<Continued...>` is recorded on the owning paragraph or point as `interstitial: [{"after": <id of the item above it>, "text"}]` (same convention as `sources/au`; the key is present only where it occurs, so every other document's JSON is unchanged), and `trailing_text` keeps only what follows the whole list. The gateway serves it as its own unit `<owner id>-cont-<n>` with `kind: "continuation"`, labelled through its owner, right after the item it follows, so reading the units in order reads the section as printed. It is part of the owner's `terms_used` and of a glossary entry's text. Only the Bank Act has the pattern; a scan of all nine cached documents found no other. The gate (`check_ca_document`) compares each such text as its own record between the items, so moving it back to `trailing_text` fails it.
- **Footnote markers in numbers.** `<Label><FootnoteRef>*</FootnoteRef>83</Label>` gives `number` "83", `label` "section 83", `footnote_marker` "*" and `footnote_ref` (the `idref`); the footnote text is the article's `trailing_text`. A marker inside any other Label raises.
- **The glossary** is every definition site in the Body, each kept (no dedup by term): `<Definition>` elements and inline definitions ("In the Act, <DefinedTermEn>shell bank</DefinedTermEn> means ..."). An inline site must actually define: a term (or run of terms) followed by means / includes / has (have) the (same) meaning / "is" within a few words (`sources/ca/definitions.py::inline_terms`, shared with the invariant), and not preceded by "definition"/"defining". Justice Canada tags every USE of a defined term, so a cross-reference ("... within the meaning of paragraphs (a) to (f) of the definition foreign bank in section 2", "defining insider for the purposes of ...") or a list of the terms themselves (Bank Act 425(2)) is not a glossary entry; its text is still served. 36 such Bank Act sites were removed; the other eight documents' inline entries are unchanged. Bank Act 488(1) ("entering into a transaction with a related party ... includes") carries no `<DefinedTermEn>` and so is not an entry: the source does not mark `transaction` as a defined term, and one is not invented. A drafting form the rule does not know is left out of the glossary, never guessed into it. A `<Definition>` with only a lettered list takes its term from the `<Text>` just before it. Definitions inside quoted amending text or transitional "Related provisions" are excluded. `terms_used` comes from `common/tagging.py` (so the usual caveat about generic uses of a defined word applies; `<DefinitionRef>` marks are not used).
- **Source typos are reproduced.** The Bank Act's source prints "except a<Language>bona fide</Language> purchaser" with no space, and so does the output.
- **Tables.** Each schedule part carries `tables` (`sources/ca/schema.py::CaAnnexPart`, not the shared schema): `{id, caption, title, footnotes, header_rows: [[cell]], rows: [[cell]], spans, header_row_ids, row_ids}`. Cells are strings in CALS source order (`thead` rows, then `tbody` rows); `spans` lists only spanning cells (`section`, `row`, `col`, `colspan` from `namest`/`nameend` resolved against the `colspec`s, `rowspan` from `morerows`); `row_ids` name the flattened `" | "` item of each row. A `<Caption>` precedes the `<table>` it names inside its `<TableGroup>` and a `<Footnote>` follows it: both, and the table's `<title>`, belong to that table's record (never to a neighbouring table, and not repeated in the part's `trailing_text`); the invariant checks each table's caption, title and footnotes against its own `<TableGroup>`. The gateway puts the structure on each row unit as `table_row` (`cells`, `spans`, `section`, `row`, `header_rows`, `caption`, `title`, `footnotes`) and serves a table's caption and title as one unit just before its first row and each footnote as a unit after its last. Eleven tables across the nine documents; one (SOR/2007-292) has a spanning cell. **Row labels are cited by the printed item, not by position:** a table whose last header row starts with "Item" labels each row `<schedule>, <caption>, item <n>` ("Schedule, PART 2, item 10"; the caption as printed), header rows `..., header row <k>`; a table with no item column (Bank Act Schedules I-III, a list of banks) falls back to `<schedule>, table row <n>` (n across the schedule, as before). Ids keep the position (`schedule-1-row-49`), so they did not change. Items in a schedule list restart under each part, so they carry the part's own number ("Schedule 1, PART B, item 3"), and a second definition of one term under a provision is "(2)". Row-level `lims:inforce-start-date` is not carried (a not-yet-in-force row is served like the others).
- **Point in time.** The repository holds only the current consolidation (`lims:pit-date`); previous versions are out of scope. Not built, and why: the Justice Laws site is behind a bot challenge from this environment (see "Independent check"), so whether it offers previous versions as XML could not be checked; its previous versions are, to the author's knowledge, HTML (PIT index pages) only. The one XML route that exists in principle is the laws-lois-xml git history (the file at an older commit), but a commit date is not an in-force date, so `--date` would need a mapping from `lims:current-date`/`pit-date` of each historical file; not investigated (GitHub API access to the repository was not available in this session either).
- **Scope.** Federal only. Provincial securities rules and OSFI/FINTRAC guidance are separate sources.

## What the source is

Converts Justice Canada's consolidated federal Acts and regulations (LIMS XML, published in
[`justicecanada/laws-lois-xml`](https://github.com/justicecanada/laws-lois-xml)) into the shared JSON shape. Same
pattern as `sources/uk`: a walker, a glossary extractor, historical notes as amendments, and a mechanical invariant
(`sources/ca/invariants.py::check_ca_document`) as the primary gate.

**English only.** `document.language` is `"en"`. French is equally authoritative (the XML repository has a
parallel `fra/` tree) and is **not ingested yet**; `document.authoritative_languages` is `["en", "fr"]` so nothing
implies the English text is the only authoritative one. Every `<DefinedTermFr>` that the English text prints
inline, e.g. "(comptable)", is kept as printed.

**Licence.** Open Government Licence - Canada: reuse and redistribution with attribution. `document.attribution`
carries the notice. The XML is not an official copy (the Department of Justice publishes the official versions).

## Fetch and versions

n/a as a separate section: see the Files and Tests sections.

## Mapping to the shared schema

### Element names (confirmed against real files, not the repository README, which has typos)
| XML | Schema |
| --- | --- |
| `<Statute>` / `<Regulation>` | document (`type` act / regulation) |
| `<Section>` (`<Label>`, `<MarginalNote>`) | `Article`, `number` = label, `title` = marginal note, `label` "section 5.1" |
| `<Text>` directly in a Section | the Article's unnumbered lead `Paragraph` (`label` "section 5") |
| `<Subsection>` | `Paragraph` ("section 5(1)"), `title` = its marginal note |
| `<Definition>` | `Paragraph` with `number` "" and label `section 2, definition of “bank”` |
| `<Paragraph>` > `<Subparagraph>` > `<Clause>` > `<Subclause>` | nested `Point`s ("section 5(1)(a)(i)"); nothing deeper exists |
| `<ContinuedSectionSubsection>`/`<ContinuedParagraph>`/`<ContinuedDefinition>` | `trailing_text` of the node they close; when more list items follow it (it interrupts the list), an `interstitial` entry instead (below) |
| `<FormulaGroup>` | flattened into the node's text (before its points) or `trailing_text` (after) |
| `<Heading level>` in Body | `headings` list (id, level, label, title, `before` = id of the next article) |
| `<Schedule>` | `Annex` (`label` "Schedule II"); a `<Heading>` starts an `AnnexPart`; `<List>/<Item>` and `<Provision>` become `Point`s |
| `<TableGroup>` | one `Point` per row, cells joined with `" \| "` (kept for search/validate), plus the structure in `CaAnnexPart.tables` (below) |
| `<HistoricalNote>` | `amendments`: `type` `original` or `amendment`, `ref` the `lims:enactId`/`lims:id`, `note` the citation ("2019, c. 18, s. 2") |
| `<Introduction>`, `<Order>` | `preliminary` (preamble, enacting words); not flattened by the gateway, as for UK |
| `<RecentAmendments>`, `<Identification>` | `document` (not served as provisions) |

Any element the walker does not know raises `NotImplementedError` naming the tag and the nearest `lims:id`
(`SOR/2007-121` first failed that way on a `<Provision>` directly in a schedule). That is by design.

## Verification gate

### Verification
`check_ca_document(root, data)` is order-sensitive. Per Body section, node by node: the word SEQUENCE a source node owns (label, marginal note, text, continued text, footnote, formula, then historical note; the source prints label and note in either order, so those two slots are fixed) must equal the sequence of the served node, and the per-node records are compared position by position, so a dropped span, an injected span, a span moved to another node, two words swapped within a node, a word replaced by a sibling's word and two reordered subsections each fail. Schedules are compared node by node too: heading, then per part its title, trailing text and amendment notes, then one record per item, provision, nested point and table row in document order. Every CALS table is checked cell by cell: each source cell, in order, must appear in the structured `tables` (header rows and body rows), every spanning cell must be recorded, and each flattened `" | "` row must equal its cells. Quoted amending text (`<AmendedText>`, `<SectionPiece>`) is one ordered record per block (each node's own words, then its children's). Also: section, schedule, heading and table counts, unique non-empty ids, every definition non-empty and pointing at a served id, every definition site present, no two served units sharing a label (`sources/ca/invariants.py::label_duplicates`: only a container and its own unnumbered words, and text-less split containers whose children all have their own labels, may), every row of an "Item" table labelled by its printed item, status per section, preliminary text, reader's note and title.

**What a clean run does not prove:** nesting level is not compared (a node moved under a different parent that keeps its place in document order is invisible; the parser lifts `<Definition>` and lead `<Text>` to sibling paragraphs, so depth differs from the source by design); word order inside a quoted block relative to that block's own children; two identical siblings exchanged (indistinguishable); the label/marginal-note and historical-note slots, whose position is fixed by convention; and everything the XML itself gets wrong (the check reads the same XML the parser reads, which is why the HTML cross-check exists). Excluded by name: `<Identification>` (metadata), `<RecentAmendments>` (counted).

### Independent check (`sources/ca/verify_html.py`)
Compares each served section's word sequence with the same section of the official Justice Laws HTML full-text page (`https://laws-lois.justice.gc.ca/eng/acts/B-1.01/FullText.html`, `.../regulations/SOR-2002-184/FullText.html`), a different pipeline from the XML. Pages are cached under `source_documents/ca/<stem>.fulltext.html` (never committed); the test is `test_matches_the_official_html` in the `documents` tier and skips until a page is cached.

**Fetching.** `python -m sources.ca.verify_html --browser [id ...]` opens a visible Chrome (Playwright, `channel="chrome"`, `common/headed_fetch.py`), one page at a time at least 6 s apart, and waits for the site's own check. The site shows Cloudflare's click-to-verify box **on every page** (the clearance is not kept between pages), so a person must click it each time; a script alone gets "Just a moment..." forever. No evasion is used. A large Act streams in: read it only after the load event and a stable size (an early read of the Bank Act was 2.4 MB instead of 3.2 MB and silently dropped the last 20% of sections).

**The real markup** (read from the pages, not memory): a section starts at `<a class="sectionLabel" id="s-<n>">` inside `<p class="Section">` (or `<ul class="Section"><li class="Subsection">` when the first subsection has its own heading); a repealed range is `id="s-257_to_264"`. The marginal note is the `<p class="MarginalNote...">` just BEFORE the section, and a subsection's note is printed before its number (served words are compared in that order). Extraction noise removed, all (c): the page prints each defined term twice (`<dt>` and body), a "Previous Version" link beside each historical note, and the hidden "Marginal note:" label; inline elements join as the browser shows them (`a<span>bona fide</span>` reads "abona fide": the source's own typo, present in both).

**Results (2026-12-19), words in order, per section:**

| Document | Sections compared | (a) parser bug | (b) genuine difference | (c) extraction noise left |
| --- | ---: | ---: | ---: | ---: |
| Bank Act `B-1.01` | 1379 | 0 | 9 reordered (below) | 0 |
| PCMLTFA `P-24.501` | 243 | 0 | 0 | 0 |
| `SOR/2002-184`, `SOR/2001-317`, `SOR/2002-412`, `SOR/2007-121`, `SOR/2007-292`, `R-7.36`, `SOR/2023-229` | NOT RUN | | | |

**(b) Reordered, words all present** (Bank Act ss. 96, 426, 427, 428, 477, 478, 497, 939, 940; fixed, see "Behaviour a caller must know"): the XML interrupts a point list with `<ContinuedSectionSubsection>` text ("together with", "if the aggregate value of"), which used to be served after the whole list because a node has one `trailing_text` slot. It is now served in place as an `interstitial` unit, and the HTML test no longer exempts any section. The HTML table above records the run made before the fix; the cached pages are not in this checkout, so that comparison has not been re-run since. The same nine sections were re-checked against the XML in document order (served units concatenated against the source section text, all nine equal).

In the post-#25 recheck attempt, the Bank Act full-text URL returned HTTP 403 to a scripted request. With an empty cache, the comparison command selected zero documents. The website comparison remains pending for the version that serves the interrupted lists in place.

**Dates.** The page says "Act current to 2026-11-29 and last amended on 2026-10-16"; the XML (GitHub snapshot) says `current-date` 2026-10-19, last amended 2026-10-16 (Bank Act). PCMLTFA: page current to 2026-11-29, XML 2026-03-31, both last amended 2026-03-26. The page's "current to" is the day Justice Canada last checked the consolidation, so it runs ahead of the GitHub snapshot while the amendment date, which defines the text, agrees. No text difference was found.

**Previous versions (checked from the cached pages; the PITIndex page itself was not opened, because it sits behind the same click-per-page check).** Every document page links "Previous Versions" (`PITIndex.html`) and each section carries a "Previous Version" link to an HTML page for that section on a past date (`section-256-20030101.html`). The only XML link on a page is `/eng/XML/<id>.xml` (current text). So past versions are published as per-section HTML, not as XML; nothing is built for them.

## Documents tested against

Source commit `37bd482b1bbcff2da542853f6b14c7cf5b6f836f`; all pass `check_ca_document`.

| Document | Sections | Schedules | Glossary entries | Status |
| --- | ---: | ---: | ---: | --- |
| Bank Act `B-1.01` | 1379 | 7 | 320 | 97 repealed |
| Proceeds of Crime (Money Laundering) and Terrorist Financing Act `P-24.501` | 243 | 2 | 58 | 4 repealed |
| PCMLTF Regulations `SOR/2002-184` | 243 | 9 | 76 | 37 repealed |
| PCMLTF Suspicious Transaction Reporting Regulations `SOR/2001-317` | 20 | 2 | 28 | 12 repealed |
| Cross-border Currency and Monetary Instruments Reporting Regulations `SOR/2002-412` | 22 | 4 | 11 | |
| PCMLTF Registration Regulations `SOR/2007-121` | 11 | 2 | 5 | 1 repealed |
| PCMLTF Administrative Monetary Penalties Regulations `SOR/2007-292` | 10 | 1 | 2 | 2 repealed |
| Retail Payment Activities Act `R-7.36` | 108 | 1 | 17 | 2 not in force |
| Retail Payment Activities Regulations `SOR/2023-229` | 55 | 1 | 5 | |

## Known limits and not modelled

n/a as a separate section: see the traps above.

## Licence

Open Government Licence - Canada; committed fixtures are OGL text, which the publish check allows.

## Tests

`sources/ca/tests/test_ca.py` (default run, one committed real-text slice, in memory, well under a second) and
`sources/ca/tests/test_ca_documents.py` (`-m documents`: every cached document, byte-identical re-parse, full
gateway containment, provenance). Fixture provenance: `tests/fixtures/README.md`.

## Adding a document

n/a as a separate section: ingest it (`scripts/ingest_ca_cli.py <ref>`) and add it to the table above; `scripts/regen_ca_outputs.py` re-parses every cached XML, so it needs no list.

## Files

- `resolve.py` — reference to repo path. `B-1.01`, `SOR/2002-184`, `SI/2000-100`, `C.R.C., c. 870`, a laws-lois URL, or `... s 5(1)` (the pinpoint becomes the label `section 5(1)`).
- `fetch.py` — stdlib only. Resolves the repository head to a commit (`git ls-remote`, API fallback), reads the file from `raw.githubusercontent.com` at **that commit**, and writes `source_documents/ca/<stem>.xml` plus `<stem>.meta.json` (commit, path, URL, sha256). Output records `document.source_commit`.
- `laws.py` — the walker. `schema.py` — `CaArticle`/`CaParagraph`/`CaPoint`, subclasses of the shared nodes adding `status` (and `title` on paragraphs/points), so EU/UK/SE output is unchanged.
- `export.py`, `ingest.py` — assemble and write `output/ca/<stem>.json`; `ingest` runs the invariant first: a failing parse goes to `output/ca/_failed/` (never served) and the status is `gate_failed` with `kept_existing`: a first ingest that fails serves nothing; a re-ingest that fails keeps the previously served file. The fetched XML is checked well-formed before it is cached, and again when a cached file is read.
- Entry points: `scripts/ingest_ca_cli.py <ref> [--force]`, `scripts/regen_ca_outputs.py` (re-parses the cached XML, unconditionally).
- Gateway: `gateway/adapters/ca.py` (`get`, `search`, `define`, `validate`, `ingest`).

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
