# UK legislation (legislation.gov.uk)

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

## Files

- `clml.py` — walker for articles ("regulation"/"section" unit noun), annexes ("Schedule"), preliminary text, explanatory notes
- `amendments.py` — Amendment provenance (Addition/Repeal/Substitution) + commentary-ref text resolution; excludes BlockAmendment-quoted provisions (they belong to another instrument, not this one)
- `definitions.py` — glossary extraction from `<Term>` elements, own-instrument-only, preserving every distinct definition *site* rather than deduplicating by term text (UK instruments legitimately redefine a term per-Part). **Drafting labels are not definitions:** CLML marks intra-clause labels such as `A person (“A”) must…`, `amounts (“X1” and “X2”)`, `referred to as “R”` with `<Term>` too. `is_placeholder_label` excludes them from the glossary (so neither `define` nor tagging sees them): a Term that is one capital letter plus optional digits/prime (A, B, X1, R2, P′), or 2-3 capitals written as a parenthesised quoted label (“CL”), and is not followed by `means`/`has the meaning`/`includes`. Real abbreviations (“VCT”, “PEP”, “ICTA”) are introduced with `means`, not in parentheses, and are kept. `extract_definitions(root, skipped)` records each excluded term; `check_uk_document` excludes labels from the expected-glossary set and fails if one leaks into the output
- `export.py`, `resolve.py`/`fetch.py`/`ingest.py` — mirrors the EU shape; fetch needs no browser (plain `urllib`, see below)
- `tests/` — covers `clml.py`/`amendments.py`/`definitions.py`/`fetch.py`/`resolve.py`/`export.py`, plus the UK-specific mechanical-invariants regression suite (`test_invariants.py`, exercising `common/invariants.py`'s `check_uk_document`)

## Entry point

`.venv/bin/python scripts/ingest_uk_cli.py <legislation.gov.uk URL or id>`
stays at the top-level `scripts/` (not moved into this folder), same
reasoning as the EU side — see `sources.uk.ingest.ingest()` for the
importable form.

## Point-in-time versions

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
- **Current text only in unscoped queries.** Gateway `search`, `define` and the `sources` document count skip dated versions; `get` and `validate` still reach one by its own id.
- Whole instruments only; per-provision dated fetch is not supported.

## Dev

`.venv/bin/python -m pytest sources/uk/tests/ -v`

Real fixtures (`source_documents/uk/*.xml`, `output/uk/*.json`) are
gitignored — most tests here skip cleanly rather than failing without
them.

## Validated instruments

Payment Services Regulations 2017 (`uksi/2017/752`), Electronic Money
Regulations 2011 (`uksi/2011/99`), Money Laundering Regulations 2017
(`uksi/2017/692`). Acts (primary legislation, for example
`ukpga/2000/8` and `ukpga/2018/12`) and point-in-time versions are
supported too. See `docs/architecture.md`.

## Status, scope and definition lists

- **Status.** `Article`, `Paragraph`, `Point` and `Annex` carry `status` (UK subclasses in `schema.py`, empty when in force): `repealed` (CLML `Status="Repealed"`, or a provision that is only dot-fill with an omission note, such as MLR reg 22), `prospective`, and for a `RetainText` repeal pair `repeal_pending` (old text) and `insertion_pending` (replacement), e.g. MLR reg 54(1A). The gateway returns it as `status`. CLML gives no commencement date, so `in_force_from` is not set.
- **Amendment type** follows the note's verb (inserted, substituted, omitted/revoked) rather than the wrapper element. Notes on a bare number (`Reg. 22 omitted`, `applied (with modifications)`) are kept as `repeal`/`modification` provenance.
- **Definition scope.** A definition limited by its own words ("for the purposes of paragraph (4)", "in this regulation", "in Part 3") tags only inside that provision; `scope.py` holds the rules. Unmarked definitions (`a “type A trust” is ...`, no `<Term>`) are found, and `the FCA` gets the alias `FCA`.
- **Quoted amending text** (`BlockAmendment`/`InlineAmendment`, e.g. MLR Schedule 7) is neither defined nor tagged.
- **Definition lists** (`Class="Definition"`) become one Point per definition, ids `<id>-def<n>`, label `regulation 3(1), “term”`; invariant 6d checks their words equal the source's.
- Official-text defect, not ours: MLR reg 39(4) "high-risk third country" points to reg 33(3), which no longer defines it.

## Known limitations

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
  unseen. The expected labels are read from the source with the parser's own
  helpers, so the check catches reordering and tampering of the output but not
  a labelling error shared with the parser.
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

## No browser needed to fetch

Unlike EUR-Lex (a real browser is required, see `sources/eu/README.md`),
legislation.gov.uk serves `data.xml` with a plain 200 to an ordinary
request — `fetch.py` is stdlib `urllib` only.
