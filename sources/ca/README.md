# Canada (federal Acts and regulations, English)

Converts Justice Canada's consolidated federal Acts and regulations (LIMS XML, published in
[`justicecanada/laws-lois-xml`](https://github.com/justicecanada/laws-lois-xml)) into the shared JSON shape. Same
pattern as `sources/uk`: a walker, a glossary extractor, historical notes as amendments, and a mechanical invariant
(`common/invariants.py::check_ca_document`) as the primary gate.

**English only.** `document.language` is `"en"`. French is equally authoritative (the XML repository has a
parallel `fra/` tree) and is **not ingested yet**; `document.authoritative_languages` is `["en", "fr"]` so nothing
implies the English text is the only authoritative one. Every `<DefinedTermFr>` that the English text prints
inline, e.g. "(comptable)", is kept as printed.

**Licence.** Open Government Licence - Canada: reuse and redistribution with attribution. `document.attribution`
carries the notice. The XML is not an official copy (the Department of Justice publishes the official versions).

## Files

- `resolve.py` — reference to repo path. `B-1.01`, `SOR/2002-184`, `SI/2000-100`, `C.R.C., c. 870`, a laws-lois URL, or `... s 5(1)` (the pinpoint becomes the label `section 5(1)`).
- `fetch.py` — stdlib only. Resolves the repository head to a commit (`git ls-remote`, API fallback), reads the file from `raw.githubusercontent.com` at **that commit**, and writes `source_documents/ca/<stem>.xml` plus `<stem>.meta.json` (commit, path, URL, sha256). Output records `document.source_commit`.
- `laws.py` — the walker. `schema.py` — `CaArticle`/`CaParagraph`/`CaPoint`, subclasses of the shared nodes adding `status` (and `title` on paragraphs/points), so EU/UK/SE output is unchanged.
- `export.py`, `ingest.py` — assemble and write `output/ca/<stem>.json`; `ingest` writes the JSON even when the invariant finds problems (status `incomplete`), like UK.
- Entry points: `scripts/ingest_ca_cli.py <ref> [--force]`, `scripts/regen_ca_outputs.py` (re-parses the cached XML, unconditionally).
- Gateway: `gateway/adapters/ca.py` (`get`, `search`, `define`, `validate`, `ingest`).

## Element names (confirmed against real files, not the repository README, which has typos)

| XML | Schema |
| --- | --- |
| `<Statute>` / `<Regulation>` | document (`type` act / regulation) |
| `<Section>` (`<Label>`, `<MarginalNote>`) | `Article`, `number` = label, `title` = marginal note, `label` "section 5.1" |
| `<Text>` directly in a Section | the Article's unnumbered lead `Paragraph` (`label` "section 5") |
| `<Subsection>` | `Paragraph` ("section 5(1)"), `title` = its marginal note |
| `<Definition>` | `Paragraph` with `number` "" and label `section 2, definition of “bank”` |
| `<Paragraph>` > `<Subparagraph>` > `<Clause>` > `<Subclause>` | nested `Point`s ("section 5(1)(a)(i)"); nothing deeper exists |
| `<ContinuedSectionSubsection>`/`<ContinuedParagraph>`/`<ContinuedDefinition>` | `trailing_text` of the node they close |
| `<FormulaGroup>` | flattened into the node's text (before its points) or `trailing_text` (after) |
| `<Heading level>` in Body | `headings` list (id, level, label, title, `before` = id of the next article) |
| `<Schedule>` | `Annex` (`label` "Schedule II"); a `<Heading>` starts an `AnnexPart`; `<List>/<Item>` and `<Provision>` become `Point`s |
| `<TableGroup>` | one `Point` per row, cells joined with `" \| "` — flattened, as for UK (reversible if a document needs real tables) |
| `<HistoricalNote>` | `amendments`: `type` `original` or `amendment`, `ref` the `lims:enactId`/`lims:id`, `note` the citation ("2019, c. 18, s. 2") |
| `<Introduction>`, `<Order>` | `preliminary` (preamble, enacting words); not flattened by the gateway, as for UK |
| `<RecentAmendments>`, `<Identification>` | `document` (not served as provisions) |

Any element the walker does not know raises `NotImplementedError` naming the tag and the nearest `lims:id`
(`SOR/2007-121` first failed that way on a `<Provision>` directly in a schedule). That is by design.

## Behaviour a caller must know

- **Repealed provisions are kept.** `<Repealed>[Repealed, SOR/94-289, s. 1]</Repealed>` stays as the node's text and the node gets `status: "repealed"` (the gateway unit carries `status` too).
- **Not-yet-in-force provisions are served, marked.** `in-force="no"` (the Retail Payment Activities Act's Part 6, ss. 99-100, today) gives `status: "not_in_force"` on the article and its children; a future `lims:inforce-start-date` also sets `Article.in_force_from`. Read `status` before quoting a unit as current law. The "Amendments not in force" and "Related provisions" schedules are served as annexes; the text of a future amendment quoted there (`<AmendedText>`) is a `Point` labelled "... [quoted text]" and is never mixed into the body, the glossary or `terms_used`.
- **The glossary** is every definition site in the Body, each kept (no dedup by term): `<Definition>` elements and inline definitions ("In the Act, <DefinedTermEn>shell bank</DefinedTermEn> means ..."). A `<Definition>` with only a lettered list takes its term from the `<Text>` just before it. Definitions inside quoted amending text or transitional "Related provisions" are excluded. `terms_used` comes from `common/tagging.py` (so the usual caveat about generic uses of a defined word applies; `<DefinitionRef>` marks are not used).
- **Source typos are reproduced.** The Bank Act's source prints "except a<Language>bona fide</Language> purchaser" with no space, and so does the output.
- **Point in time.** The repository holds only the current consolidation (`lims:pit-date`); previous versions are out of scope.
- **Scope.** Federal only. Provincial securities rules and OSFI/FINTRAC guidance are separate sources.

## Verification

`check_ca_document(root, data)` compares each Body section node by node: the words a source node owns (labels, marginal note, text, continued text, historical note, footnote, formula) must equal, as a multiset, the words of the served node; so a dropped span, an injected span or a span moved to another node each fail. Also: section, schedule and heading counts, unique non-empty ids, every definition non-empty and pointing at a served id, every definition site present, status per section, schedules (one word multiset per schedule: structure there is lists and tables), preliminary text, reader's note and title. **What a clean run does not prove:** reordering of whole nodes inside one section, words moved within one schedule, and a change to words identical to a sibling's. Excluded by name: `<Identification>` (metadata), `<RecentAmendments>` (counted), quoted `<AmendedText>` (one record per block).

## Documents ingested

Source commit `37bd482b1bbcff2da542853f6b14c7cf5b6f836f`; all pass `check_ca_document`.

| Document | Sections | Schedules | Glossary entries | Status |
| --- | ---: | ---: | ---: | --- |
| Bank Act `B-1.01` | 1379 | 7 | 356 | 97 repealed |
| Proceeds of Crime (Money Laundering) and Terrorist Financing Act `P-24.501` | 243 | 2 | 58 | 4 repealed |
| PCMLTF Regulations `SOR/2002-184` | 243 | 9 | 76 | 37 repealed |
| PCMLTF Suspicious Transaction Reporting Regulations `SOR/2001-317` | 20 | 2 | 28 | 12 repealed |
| Cross-border Currency and Monetary Instruments Reporting Regulations `SOR/2002-412` | 22 | 4 | 11 | |
| PCMLTF Registration Regulations `SOR/2007-121` | 11 | 2 | 5 | 1 repealed |
| PCMLTF Administrative Monetary Penalties Regulations `SOR/2007-292` | 10 | 1 | 2 | 2 repealed |
| Retail Payment Activities Act `R-7.36` | 108 | 1 | 17 | 2 not in force |
| Retail Payment Activities Regulations `SOR/2023-229` | 55 | 1 | 5 | |

## Tests

`sources/ca/tests/test_ca.py` (default run, one committed real-text slice, in memory, well under a second) and
`sources/ca/tests/test_ca_documents.py` (`-m documents`: every cached document, byte-identical re-parse, full
gateway containment, provenance). Fixture provenance: `tests/fixtures/README.md`.
