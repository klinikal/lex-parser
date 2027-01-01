---
source: "uk"
title: "UK legislation (legislation.gov.uk, CLML XML)"
jurisdiction_key: "uk"
language: "en"
authority: "official-consolidation"
fetch: "urllib"
licence: "Open Government Licence v3"
redistributable_fixtures: true
entry_point: "scripts/ingest_uk_cli.py"
regen: "scripts/regen_uk_outputs.py"
gate: "sources/uk/invariants.py::check_uk_document"
proves: "Provision counts reconcile with the source's declared totals, unique ids, glossary terms carry text, amendment notes resolve, and every provision's text is checked for invention and silent drops."
does_not_prove: "Exact byte match: corruption landing exactly on a `;` or `|` separator is invisible, and a word-for-word substitution using only words already in the subtree can pass."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["tables flattened to ' | ' text", "pre-1988 PDF-only and NI/Scotland classes out of scope"]
caller_traps: ["label", "BlockAmendment", "definition sites", "point in time"]
skill: "uk-legislation-parser-loop"
---

# UK legislation (legislation.gov.uk)

## Read this first

- **Read `label`, never the class name.** What the schema calls an `Article` is a *regulation* in a statutory instrument and a *section* in an Act.
- **Quoted amending text is excluded** from provisions and glossary: CLML wraps text amending another instrument in `<BlockAmendment>`, and those provisions belong to that other instrument.
- **A term can have several definition sites.** UK instruments legitimately redefine a term per Part; every site is kept, never deduplicated by term text, and `define` surfaces them all. A definition limited by its own words ("for the purposes of paragraph (4)") tags only inside that provision.
- **Check `status` before quoting a unit as current:** `repealed`, `prospective`, `repeal_pending`/`insertion_pending` (a substitution of whole provisions not yet in force: both texts are served), `amended_pending` (words inside the unit are substituted but not yet in force: `text` is the wording in force now, `pending_text` the same unit once the substitution commences; a heading likewise, `title` and `pending_title`). CLML gives no commencement date, so `in_force_from` is never set.
- **Point in time:** `--date YYYY-MM-DD`, whole instrument, stored as `<slug>@<date>`.
- **Tables are flattened** to `" | "`-separated text, not structured rows (reversible decision).
- **Id collisions** exist (for example `uksi/2011/99`) and are documented in `sources/uk/invariants.py`.
- **What a clean gate run does not prove:** the text-integrity check treats `;`/`|` as untrackable separator boundaries, and a word-for-word substitution where every word already occurs in the subtree can pass both directions. Read it as "no invention, no dropped run, no wholly silent unit", not "verified correct".
- A deliberate fail-loud `NotImplementedError` (naming the tag and nearest id-bearing ancestor) fires at Body level on an unhandled shape rather than dropping content. Out of scope: pre-1988 PDF-only legislation and Northern Ireland/Scotland-specific document classes.
- UK documents are queried through the gateway (`--source uk`); see `.claude/skills/uk-query/SKILL.md`.

## What the source is

Self-contained source module: parser code, docs, and tests all live
under this one folder (`sources/uk/`), the same shape as every other source.

Converts UK statutory instruments (legislation.gov.uk's CLML XML)
into the same shared JSON shape `sources.eu` emits
(`common/schema.py`). See
[`docs/architecture.md`](../../docs/architecture.md) for the full
design write-up (unit-noun walking, amendment provenance, the
mechanical-invariants verification strategy) — this file only covers
what's specific to running/testing this folder.

> **Citing provisions.** Read the `label` field, not the dataclass
> name. What this codebase calls an `Article` is a *regulation* in a
> UK statutory instrument (or a *section* in a UK Act) — the class
> names are EUR-Lex-flavoured.
> `label` always carries the jurisdiction-correct citation.

## Fetch and versions

### Entry point
`.venv/bin/python scripts/ingest_uk_cli.py <legislation.gov.uk URL or id>`
stays at the top-level `scripts/` (not moved into this folder), same
reasoning as the EU side — see `sources.uk.ingest.ingest()` for the
importable form.

### Point-in-time versions
A date selects the version in force on that day, for the whole instrument:

```
scripts/ingest_uk_cli.py ukpga/2007/3 --date 2026-03-01
scripts/ingest_uk_cli.py https://www.legislation.gov.uk/ukpga/2007/3/2026-03-01
scripts/ingest_uk_cli.py ukpga/2007/3@2026-03-01
```

- **Separate files.** A dated version is `<slug>@<date>` everywhere: fetch cache `source_documents/uk/ukpga-2007-3@2026-03-01.xml`, output `output/uk/ukpga-2007-3@2026-03-01.json`, gateway document id `ukpga/2007/3@2026-03-01`. The bare id stays the current text and its filenames are unchanged.
- **Recorded date.** `document.requested_date` is the date you asked for (only present on dated output); `document.source_url` is the dated URL. Do not read `document.valid_date` as the request: it is the start date of the version legislation.gov.uk returned (2026-01-20 for a 2026-03-01 request).
- **Fails loudly.** A date before the instrument existed is `not_found` (404). A malformed or future date is an `error`, because legislation.gov.uk answers a future date with 200 and today's text, which would be recorded as a version that does not exist. If the returned XML does not identify itself as the requested date, ingest refuses it rather than recording current text as dated.
- **In force on a date is not the same as applying to a tax year.** ITA 2007 s8 as at 2026-04-05 already shows the 2026-27 rates, because the amending Finance Act was passed in March 2026. Read the amendment notes, which state the year ("for the tax year 2026-27 and subsequent tax years"), before treating a version as the law for a period.
- **Dates are `YYYY-MM-DD` only**, from the URL segment, `@date` or `--date`; `20200101`, `2020-W01-1` and the like are refused. `--date` with no value prints usage and exits 2.
- **URLs fail closed.** After the id only `[fragment] [YYYY-MM-DD] [data.xml]` is accepted (fragment = `regulation/5`, `schedule/1/paragraph/2`, `contents`, ...); anchors are ignored and the only supported non-empty query is `view=plain`. Unknown segments, second dates and other queries are refused.
- **`/enacted` and `/made` are refused**, in the CLI and the gateway, and write nothing. They are original versions, not modelled here; silently dropping the suffix would record today's text.
- **Refused before cached.** A dated fetch whose XML does not identify itself as the requested date raises before anything is written to `source_documents/uk/` (ingest repeats the check for a file already in the cache).
- **Gate before write; downloads are checked.** The gate runs before anything is written to `output/uk/`. A parse that fails it goes to `output/uk/_failed/<slug>.json` (inspectable, never served), `ingest` returns `gate_failed`, and the result carries `kept_existing` (and `kept_existing_modified`): a first ingest that fails serves nothing (the gateway's not-cached hint says the parse failed its gate), while a re-ingest that fails keeps the previously served file in place. Nothing removes an old file. A download must be well-formed XML with a `<Legislation>` root before it is cached, and a cached file that no longer parses is refused with a hint to re-fetch with `--force`. A transient failure (timeout, reset, 429/5xx) is retried twice with a 1 s then 4 s pause; a 404 never is. Writes are atomic (`common/atomic.py`).
- **Current text only in unscoped queries.** Gateway `search`, `define` and the `sources` document count skip dated versions; `get` and `validate` still reach one by its own id.
- Whole instruments only; per-provision dated fetch is not supported.

### No browser needed to fetch
A document can still be refused: the publisher sometimes answers a plain request with an empty `202` and `x-amzn-waf-action: challenge` (a bot challenge; seen for `ukpga/2002/29`). The fetch raises `FetchFailed` saying so and caches nothing; the challenge is not worked around. Save the document's `data.xml` from a browser into `source_documents/uk/<slug>.xml` and ingest from that cache.

Unlike EUR-Lex (a real browser is required, see `sources/eu/README.md`),
legislation.gov.uk serves `data.xml` with a plain 200 to an ordinary
request — `fetch.py` is stdlib `urllib` only.

## Mapping to the shared schema

n/a as a separate section: the mapping is the shared one in `common/schema.py` plus UK `Amendment` provenance; see Files.

### Status, scope and definition lists

- **Status.** `Article`, `Paragraph`, `Point` and `Annex` carry `status` (UK subclasses in `schema.py`, empty when in force): `repealed` (CLML `Status="Repealed"`, or a provision that is only dot-fill with an omission note, such as MLR reg 22), `prospective`, and for a `RetainText` repeal pair `repeal_pending` (old text) and `insertion_pending` (replacement), e.g. MLR reg 54(1A).
- **Word-level pending substitutions (`amended_pending`).** CLML keeps the words that still apply (`<Repeal RetainText="true" SubstitutionRef=X>`) and gives the replacement (`<Addition ChangeId=X>`) beside them. No marker is written into any served text. On the unit whose own text holds the pair, `text` is the wording in force now (the replacement left out), `pending_text` is the full text of the same unit once every pending pair in it commences (the retained words left out) and `status` is `amended_pending`; spacing and punctuation are normal in both. A glossary entry gets `status` and `pending_text` the same way (RAO "credit agreement", art 60B(3) and 60L(1)); an article heading serves `title` and `pending_title` (ukpga/2006/46 s 444). Term tagging (`terms_used`) reads `text` only. A term defined only by a pending replacement has no entry of its own; it shows in the `pending_text` of the entry beside it. `sources/uk/invariants.py` counts the pairs in the source and checks, per unit and over the document, that the words `pending_text`/`pending_title` gain and lose against `text`/`title` are exactly those of the source's pairs. Not served: headings of schedule paragraphs and crossheadings (a pending pair in one is invisible; one crossheading in ukpga/2006/46 and the FPO Schedule 1 paragraph 26F heading), and the replacement of FSMA s 347(8A) "designated senior management function": `pending_text` there is only the new lead-in, and the new items (a)/(b) sit in the sub-points `-n1`/`-n2`, which are `insertion_pending` (a list item whose every own word sits in the replacement `<Addition>` of a pending substitution, with no retained repeal inside it, is `insertion_pending`; the same applies to the replacement definitions in FSMA s 131AB(1) and FPO art 2(1); `sources/uk/invariants.py` checks this from the source, both ways). The gateway passes `pending_text`/`pending_title` through with `status` and warns on a `get` that returns a pending unit. **Inheritance:** a sub-unit takes its parent's `status` when it has none of its own (so a paragraph of a repealed article reads `repealed`) for `repealed`, `prospective`, `repeal_pending` and `insertion_pending`, but NOT for `amended_pending`: a sub-unit carries `amended_pending` only when its own text has `pending_text`. In uksi/2005/1529 article 12(1) is `amended_pending` and 12(1)(a) and (b), whose words do not change, are not; the `get` warning fires for any answer holding a pending unit, so a `get` of 12(1) warns and a `get` of 12(1)(a) alone does not.
- **Unapplied effects (`unapplied_effects`).** legislation.gov.uk records an amendment as an "unapplied effect" in the document's metadata (`ukm:UnappliedEffects`) before its editors fold it into the revised text, so a unit can read as current while an amendment to it is already in force. `sources/uk/effects.py` reads them (no extra fetch: they are in the `data.xml` already cached) and puts each on the unit it affects, as `unapplied_effects` (the key is only present on a unit that has one; `status` is untouched): `{effect_id, type (the publisher's words: "words substituted", "revoked", ...), affecting_instrument ("uksi/2019/632"), affecting_provision ("reg. 196"), status, in_force_from}`. `status` is `in_force` (the earliest date the publisher gives is on or before `unapplied_effects.as_at`), `pending` (every date is later: future-dated, not missing, so a unit with only pending effects is not out of date on that day) or `undated` (the publisher gives no date: reported undated, never inferred). Extra keys when they apply: `in_force_dates` (several dates), `qualification` ("for specified purposes"), `prospective` (the publisher also flags part as not commenced), `exact: false` with `target_ref` (the effect is on words or a sub-point inside this unit that is not a unit of its own; the nearest enclosing unit carries it). The document gets a top-level `unapplied_effects` summary: `as_at` (the parse date, so a regen on a later day can turn `pending` into `in_force`; for a dated version, the version's date), `count`, `in_force`, `pending`, `undated`, `document_wide` (effects naming no provision, e.g. "power to amend conferred", or "Regulations") and `unplaced` (the target is not in the text, e.g. a provision the publisher has not inserted yet; never dropped). `not_to_be_applied` lists the effects the publisher marks `RequiresApplied="false"`, with its `note` and the `target_refs`: it will never put them into the text, usually because the amending provision was revoked before it took effect, so they are on no unit and in none of the counts. An effect without that attribute is treated as still to be applied. `as_at_basis` says what the date is: the day the output was generated (`regen_uk_outputs.py` passes today's date explicitly), not the XML's fetch or modified date, so a regeneration on another day can differ. A dated version (`<slug>@<date>`) is judged on its own date instead, in both ingest and regeneration: an effect that commences after that date is `pending` on it, and `as_at_basis` starts "version date". The gateway serves a unit's effects beside its `status`. An effect on a whole article or schedule is copied onto each of its top-level units (for a schedule, also its parts' loose text) with `inherited_from` set to the article or schedule id; `effect_id` is the key to count by, so dedupe on it. An article with no paragraphs, or a schedule with no items or loose text, is served as a unit of its own (empty text) so its effect is never dropped and warns on a `get` that returns one.
  - **Limits.** (1) Undated effects: the publisher often gives no commencement date (for example PSRs reg 14(5)(e), EMRs reg 13(8)(d), revoked by the Sanctions and Anti-Money Laundering Act 2018 Sch 3 para 9); they are reported `undated` and we do not decide whether they are in force. (2) This is the publisher's own list: an amendment its editors have not yet recorded at all cannot be detected, nor can we tell how far behind its editorial work is. (3) Only unapplied effects are read; applied effects are in the text and its amendment notes. (4) `as_at` is the date of the parse, not of the cached XML: refetch with `--force` to pick up new effects. For a dated version it is the version's date, but whether the publisher's list in that XML is the one of that date or today's is not confirmed: if it is today's, an effect since folded into the current text is missing from it. (5) One effect with several targets is repeated on each. (6) With several in-force dates the earliest decides `status` (`in_force` once any part commenced; read `in_force_dates` and `qualification` for partial commencement). (7) EU: the same cannot be done today. EUR-Lex "implicitly repealed by" relations are not read, so an EU act's repeal recorded only there is not marked; this is a known limit, and no EU code reads such relations.
- **Amendment type** follows the note's verb (inserted, substituted, omitted/revoked) rather than the wrapper element. Notes on a bare number (`Reg. 22 omitted`, `applied (with modifications)`) are kept as `repeal`/`modification` provenance.
- **Definition scope.** A definition limited by its own words ("for the purposes of paragraph (4)", "in this regulation", "in Part 3") tags only inside that provision; `scope.py` holds the rules. Unmarked definitions (`a “type A trust” is ...`, no `<Term>`) are found, and `the FCA` gets the alias `FCA`.
- **Unextracted definitions.** A `<Term>` that sits where no definition text can be found (not in a list item, a provision, a heading group, a bare `<P>` or an enacting `<Para>`) is not in `definitions`; it is listed in the document's `unextracted_definitions` (`{term, id}`, always present, usually empty) and `check_uk_document` fails on it. A term defined by reference ("has the meaning given in section 2") is a definition and is extracted; a definition in a bare `<P>` (RAO Schedule 2 Part 4, "investment advice") is extracted.
- **Labels of definition entries.** An entry in a definition list is labelled `<provision>, “term”` when it has a `<Term>` or, untagged in the source, opens with the quoted term (ITA 2007 s 139(4) “control”); `<provision>, definition N` when it has no term (a repealed "..." entry); and both forms are joined, `<provision>, “term”, definition N`, for each of two entries defining the same term under one provision. N is the entry's position among the provision's definitions and is the same N as in the id (`...-def<N>`). A schedule paragraph's labels carry the Part (and Chapter): `Schedule 2, Part 1, Chapter 2, paragraph 1`. Several bare `<P>` wrappers in one schedule Part (no number to cite them by) are `<Part>, item N`, N their position in the Part: no cached document has the shape; it is exercised by the hand-cut fixtures `invariants-e2e` and `p1-p2-p3-nesting`, slices of real CLML.
- **Publisher oddities that are tolerated, and where they are recorded** (each only in the exact shape seen; anything else still fails the gate):
  - *A dangling inner `CommentaryRef`* (`ukpga/2002/29` s 195S(1)(c)): an `<Addition>` nested inside another wrapper whose own ref resolves, naming a `<Commentary>` the document does not hold. No note is cited for it (the outer wrapper's note still is) and the document gets `unresolved_commentary_refs` (`{ref, id}` per wrapper; the key exists only when there is one). A dangling ref anywhere else, or one that is also dangling outside such a nest, is still a `KeyError`.
  - *Two crossheadings of one Part numbering paragraphs from 1* (`ukpga/2000/11` Schedule 9 Part I: the offences, then "Notes"): ids were already unique (`...crossheading-notes_paragraph-1`); a paragraph that would share its label with another paragraph of the same Part is cited with its crossheading, `Schedule 9, Part I, “Notes”, paragraph 1`. A paragraph number used once keeps `Schedule 9, Part I, paragraph 3`.
  - *Repealed schedule paragraphs that lost their printed number* (`ukpga/2002/29` Schedule 1: each `<Pnumber>` holds only the repeal note): when two or more in one container have none, the label takes the number from the publisher's id (`Schedule 1, paragraph 3`); `key` stays empty because the number is not printed.
  - *A `<Term>` inside a table cell* (`uksi/2019/855` Schedule 2: the goods-control lists mark the words they quote, e.g. "Adjusted Peak Performance"): no definition text exists, so it is not a glossary entry; the gate accepts it only when the output lists it in `unextracted_definitions`.
  - *Retained words replaced by whole new sub-points* (`ukpga/2002/29` s 362B(7)(a): "the United Kingdom or another EEA State," gives way to items (i) and (ii)): the unit is `amended_pending` (`text` now, `pending_text` the paragraph once the substitution commences) and the new items are `insertion_pending` units of their own. The gate reads this independently of the parser.
  - A `<Term>` whose quotes sit inside the element (`“relevant authority”`) is matched with or without them in the glossary.
- **Quoted amending text** (`BlockAmendment`/`InlineAmendment`, e.g. MLR Schedule 7) is neither defined nor tagged.
- **Definition lists** (`Class="Definition"`) become one Point per definition, ids `<id>-def<n>`, label `regulation 3(1), “term”`; invariant 6d checks their words equal the source's.
- Official-text defect, not ours: MLR reg 39(4) "high-risk third country" points to reg 33(3), which no longer defines it.

## Verification gate

n/a as a separate section: see the sections below.

## Documents tested against

| Instrument | Reference |
|---|---|
| Payment Services Regulations 2017 | `uksi/2017/752` |
| Electronic Money Regulations 2011 | `uksi/2011/99` |
| Money Laundering Regulations 2017 | `uksi/2017/692` |

Acts (for example `ukpga/2000/8`, `ukpga/2018/12`) and point-in-time versions are supported too.

Statutory instruments are also cited as written: `SI 2017/752`, `S.I. 2017/752` and `SI 2017 No. 752` resolve to `uksi/2017/752` (`ssi`, `wsi` and `nisr` for `SSI`, `WSI` and `SR`). A bare number in `provision=` reads as the instrument's own kind; see the gateway README's `get` section.

Retained EU law (`eur/<year>/<number>`, also `eudr/`, `eudn/`) is supported: UK GDPR is `eur/2016/679`, labelled `Article 6(1)(a)`, jurisdiction `UK`, a different document from the EU original `gdpr`. Its body is `<EUBody>`, and the printed number carries the noun ("Article 6"), so `number` is `6` and `label` keeps the printed form. Recitals (the `<EUPreamble>`) are not modelled.

### Validated instruments
Payment Services Regulations 2017 (`uksi/2017/752`), Electronic Money
Regulations 2011 (`uksi/2011/99`), Money Laundering Regulations 2017
(`uksi/2017/692`). Acts (primary legislation, for example
`ukpga/2000/8` and `ukpga/2018/12`) and point-in-time versions are
supported too. See `docs/architecture.md`.

## Known limits and not modelled

### Known limitations
- Schedule order is checked per Part: the Part labels (in source order) and,
  within each Part, the P1 paragraphs and bare-`<P>` wrappers by emitted key
  (so a swap of two items sharing a source id is caught), then the sub-points
  of each item at every depth the same way (a sub-point with no source id
  compares as a placeholder, so a swap of two such siblings is not seen). Not checked, by
  design: schedule content that is not a paragraph or wrapper (intro text, tables, Pblock
  text); and id-less wrappers, which all compare as one placeholder, so a swap
  of two of them within a Part or across Parts is not seen. Order of units
  outside schedules (articles, sub-points) is not checked either.
  Parts are compared by label only, not by title or other Part content, so two
  Parts with the same derived label (for example two unnumbered Parts) can swap
  unseen. The expected Part labels are recomputed independently of the parser; the
  other label forms (`“term”`, `definition N`, `Chapter n`) are checked only for empty
  brackets, for uniqueness, and that `definition N` is the id's N, not recomputed
  from the source: a wrong term in a label that is still unique passes.
- Table row and column structure inside a schedule is flattened into
  `" | "`-separated text.
- A source id used by two elements is emitted twice, the second keyed
  `<id>-dup<n>`, and the checks pair each emitted use with a different source
  element; a provision's text outside its numbered subsections is emitted
  as `<id>-text-<n>` units, and a bare wrapper with no source id as
  `<part id>-wrapper<n>`. Generated ids never take an id the source has.

- Where a source repeats an id, the checks pair the emitted uses with the
  source elements by an assignment (each use must fit a different element) and
  report any use beyond the number of elements. Two twins whose texts are
  swapped with each other still pass, and the assignment search is factorial in
  the number of uses of one id (two or three in practice). Pairing the n-th use
  with the n-th element would remove both, but only schedule items are checked
  to be in document order, so it is not done.

## Licence

legislation.gov.uk material is under the Open Government Licence.

## Tests

To un-skip tests, fetch the three validated SIs and the Acts the tests use (for example `ukpga/2006/46`, `ukpga/2018/12`) with `scripts/ingest_uk_cli.py <ref>`, then run `scripts/regen_uk_outputs.py`.

### Dev
`.venv/bin/python -m pytest sources/uk/tests/ -v`

Real fixtures (`source_documents/uk/*.xml`, `output/uk/*.json`) are
gitignored — most tests here skip cleanly rather than failing without
them.

## Adding a document

n/a as a separate section: the loop is the skill named above.

## Files

- `clml.py` — walker for articles ("regulation"/"section" unit noun), annexes ("Schedule"), preliminary text, explanatory notes
- `amendments.py` — Amendment provenance (Addition/Repeal/Substitution) + commentary-ref text resolution; excludes BlockAmendment-quoted provisions (they belong to another instrument, not this one)
- `definitions.py` — glossary extraction from `<Term>` elements, own-instrument-only, preserving every distinct definition *site* rather than deduplicating by term text (UK instruments legitimately redefine a term per-Part). **Drafting labels are not definitions:** CLML marks intra-clause labels such as `A person (“A”) must…`, `amounts (“X1” and “X2”)`, `referred to as “R”` with `<Term>` too. `is_placeholder_label` excludes them from the glossary (so neither `define` nor tagging sees them): a Term that is one capital letter plus optional digits/prime (A, B, X1, R2, P′), or 2-3 capitals written as a parenthesised quoted label (“CL”), and is not followed by `means`/`has the meaning`/`includes`. Real abbreviations (“VCT”, “PEP”, “ICTA”) are introduced with `means`, not in parentheses, and are kept. `extract_definitions(root, skipped)` records each excluded term; `check_uk_document` excludes labels from the expected-glossary set and fails if one leaks into the output
- `export.py`, `resolve.py`/`fetch.py`/`ingest.py` — mirrors the EU shape; fetch needs no browser (plain `urllib`, see below)
- `tests/` — covers `clml.py`/`amendments.py`/`definitions.py`/`fetch.py`/`resolve.py`/`export.py`, plus the UK-specific mechanical-invariants regression suite (`test_invariants.py`, exercising `sources/uk/invariants.py`'s `check_uk_document`)

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
