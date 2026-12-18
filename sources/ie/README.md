# Irish legislation (Irish Statute Book, Law Reform Commission)

Self-contained source module in the same shape as `sources/uk`: it converts Irish Acts and
statutory instruments into the shared JSON schema (`common/schema.py`), at section/regulation,
subsection and paragraph granularity, and serves them through the gateway (`gateway/adapters/ie.py`).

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

> **Citing provisions.** Read the `label` field: `section 25(1)(a)` for an Act, `Regulation 5(1)(a)`
> for a statutory instrument, `Schedule 2, paragraph 3` for a schedule item. The class names
> (`Article`, `Paragraph`, `Point`) are EUR-Lex-flavoured, as for the UK.

## Which text you are reading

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

## Output shape

The UK shape (`document`, `preliminary`, `recitals`, `articles`, `annexes`, `definitions`,
`explanatory_notes`) plus four Irish keys:

- `structure`: parts and chapters, each with the ids of the sections it holds.
- `footnotes`: `{id, marker, text, provision}`. They are mostly Official Journal citations. Not
  served by the gateway (they are references, not law).
- `contents` (S.I.s): the publisher's own contents list, kept as an independent outline.
- `closing` (S.I.s): the signature block ("GIVEN under my Official Seal ...").
- `parse_notes`: `warnings` (must be empty), `gaps` (source quirks, listed, informational),
  `tiling` (S.I.s: which source blocks make each unit) and `pdf_differences` (see the gate).

## Traps this parser meets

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
- Schedules are served as one `Annex` of flat items (tables become `" | "`-separated rows, as for the UK).

Statutory instruments (HTML):

- eISB publishes S.I. HTML as one layout table of unstyled paragraphs: no element says "regulation 5".
  A regulation is recognised only as the **next number in turn** (12 then 13, or 12A), so a numbered
  line inside an amending quotation is not mistaken for a new regulation. An italic, unnumbered,
  non-centred line is the heading of the next regulation; centred `Part 1`/`Chapter 2`/`SCHEDULE 1`
  lines open structure. Nested tables are schedules or the contents list.
- A signature block and then an EXPLANATORY NOTE end the law; the note is kept apart (`explanatory_notes`)
  and not served. Footnote definitions sit at the end of the document and are attached to the
  unit that references them.
- Some S.I.s number a sub-list with unbracketed `I.`, `II.`; some lines are unnumbered first paragraphs
  (`gaps` lists "Regulation 167: (2) with no (1) before it", a source quirk, not a parse failure).

## The gate (`check_ie_document`)

Run on every document `ingest` and `regen` write (the JSON is written either way; a failing gate returns
`incomplete`). Mechanical, not LLM QA.

Acts, against the XML: the section ids equal the output ids in order; the contents list names each
section once; the ordered words of every section, schedule item, title and footnote equal the source
subtree's (an independent extractor, excluding annotations and change markers); every change id has a
non-empty note; section and subsection numbers run in turn; ids are unique; the builder raised no warnings.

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
still says "XX of 2018"). A table row whose cells the PDF interleaves is matched by its letters.

What a clean run does not prove: that a sub-paragraph boundary is in the right place when the words are
unchanged (the checks see words in order, not nesting); that an error present in both renderings of an
S.I. is absent; that a change confined to the letter pairs "th" or "st" is not hidden from the PDF
comparison (the HTML tile check still sees it); that unquoted amending text that looks like ordinary
numbered text was recognised as quoted. Read it as "no invented words, no dropped or moved unit,
numbering continuous", not "verified correct".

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

## Gateway

`gateway/adapters/ie.py` answers `get`, `search`, `define`, `validate` and `ingest`. It is not yet in
`gateway/registry.py`'s `ADAPTERS` (one line, `"ie": ie`).
