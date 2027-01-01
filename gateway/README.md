# gateway

One interface over every source this repo knows about (EU legislation,
UK legislation, the FCA Handbook, Swedish legislation, FFFS rules, Dutch, Irish,
Canadian and Australian legislation, and regulator guidance from EBA, ESMA, the
FCA (non-Handbook: FG/PS/CP) and JMLSG): five verbs, one envelope shape, one
CLI. It sits on top of `sources.eu`, `sources.uk`, `sources/fca`, `sources/se`,
`sources/nl`, `sources/ie`, `sources/ca`, `sources/au`, `sources/eba`,
`sources/esma`, `sources/fca_guidance` and `sources/jmlsg` — those
packages are unchanged and don't know this exists. Use the
gateway when you want "get me this citation" or "search everything" and
don't want to care which source answers; use a source's own module
directly when you need something gateway-agnostic (e.g. crawling a
whole FCA sourcebook, or the rich EU annex tree).

```bash
.venv/bin/python -m gateway.cli sources
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114"
.venv/bin/python -m gateway.cli get "COBS 4.12A.1"
```

Auto-detection gives the FCA adapter a reference only when its sourcebook code is
in `sources/fca/sourcebooks.py`; `--source fca` accepts any code.

Every call prints one JSON envelope to stdout and exits `0` for `"ok"`,
`2` for `"partial"` (hits found, some documents not read; a warning goes to
stderr, stdout JSON is unchanged) and `1` for every other status — a shell
caller can branch on the exit code alone without parsing the body.

Guidance from four publishers is cached under `output/guidance/<issuer>/`
(`eba`, `esma`, `fca`, `jmlsg`) and served by the one `guidance` source. Which
documents are ingested is listed in each publisher's README
(`sources/eba`, `sources/esma`, `sources/fca_guidance`, `sources/jmlsg`), not here. One
`get` per publisher:

```bash
.venv/bin/python -m gateway.cli get "EBA/GL/2022/15, paragraph 14"
.venv/bin/python -m gateway.cli get "ESMA35-43-3448, paragraph 19(b)"
.venv/bin/python -m gateway.cli get "PS25/12, paragraph 2.1"
.venv/bin/python -m gateway.cli get "JMLSG Part I, paragraph 5.3.12"
.venv/bin/python -m gateway.cli search "Next steps" --source guidance --limit 5
```

A paragraph lookup includes its points. A bare paragraph number is enough: `get "fca-payments-approach 10.7"`,
`get "fca-payments-approach" --provision 10.7` and `provision="p10.7"` answer the same paragraph, in `get` and `validate`.
A bare number is read as the main-text id `p<number>` (ids are unique in a document, so it names one
paragraph); a number that is also a paragraph under a restarting heading is `ambiguous` (candidate ids returned); cite that one with its heading (`"Annex I, paragraph 4"`). A
number the document lacks is `not_found` and the `hint` names the forms. Headings are also searchable units, and
so are parent headings (a Part or chapter title above its sub-headings): their
article id is `h-<n>` and the unit is served as `h-<n>-title`. Reach them with
`get "<document>" --limit 0` or `search`; they have no paragraph citation. Ids are stable citations:
adding a parent heading never moves an existing id. Guidance results carry `issuer`,
`doc_type`, `legal_weight`, `lifecycle_status`, `title` and `references`;
`comply_or_explain` identifies the guideline's legal weight. A reference
marked `resolved_document` identifies the cached act but its cited division
is not modelled. A `resolved` reference with no label cites the act itself.
References are extracted in document order so earlier paragraphs can supply an antecedent.
Guidance does not offer `define`. Its lifecycle status is as recorded in the
cached document's `status_as_of`, not a live status check.

## The envelope

Every verb — `get`, `search`, `define`, `validate`, `ingest` — returns
exactly these seven keys, always, never raises:

```json
{
  "status": "ok",
  "source": "eu",
  "provisions": [],
  "document": null,
  "result": null,
  "error": null,
  "hint": null
}
```

(`document` is `null` for every verb but `get`. `get` of a document of a source that keeps facts (`eu`, `uk`, `guidance`, `fca`, `au`) returns `"document": {"facts": {...}}` on every call, not only at `granularity="document"`.)

- **`status`** — one of `ok`, `partial`, `not_cached`, `not_found`,
  `ambiguous`, `too_large`, `blocked`, `unsupported`, `not_run`, `error`. See below for what each means and
  what to do about it.
- **`source`** — which adapter answered (`eu`/`uk`/`fca`/`se`/`guidance`), or `null`
  when the call is source-agnostic (e.g. `sources`, or a `search`/
  `define` run across every source).
- **`provisions`** — always a list, never `null`, so a caller can
  iterate it unconditionally. Empty on every non-`ok` status except `partial`.
- **`document`** — on `get`, `{"facts": {...}}` for every document of a source
  that keeps facts (`eu`, `uk`, `guidance`, `fca`, `au`), at any granularity;
  at `granularity="document"` the source's rich tree is returned beside `facts`.
  `null` for other sources and verbs. See "Two tiers" and "Document facts" below.
- **`result`** — verb-specific metadata (counts, definitions,
  exists/quote_found, the sources table). `null` when nothing to
  report.
- **`error`** — a message, or `null` on success.
- **`hint`** — the concrete next step when one exists (an exact
  `ingest` call to fix `not_cached`, the `limit=0` override for
  `too_large`), or `null`.

### Every status, explained

| status | means | what to do |
|---|---|---|
| `ok` | Worked. `provisions`/`document`/`result` carry the answer. | Use the answer. |
| `partial` | A corpus-wide `search`/`define` returned hits, but some documents or sources could not be read. `provisions`/`result` hold what was found; `result.skipped` lists what was not. **A degraded success: use the hits, but do not treat them as exhaustive.** Absence from the hits proves nothing about the skipped documents. | Read `result.skipped`; fix or re-ingest those documents and retry before relying on the absence of a hit. |
| `not_cached` | Resolved to a real document, but nothing's on disk yet. **Not an error** — this is the normal shape of "haven't fetched this yet." | Read `hint` — it names the exact `ingest` call to run, then retry `get`. |
| `not_found` | The reference doesn't resolve to anything this source recognises, or a named citation doesn't exist inside a document that *is* cached. | Check the reference/citation string; this is a real miss, not a cache gap. |
| `too_large` | The full result is bigger than the default page (see "The limit/offset gate" below) and was refused rather than silently truncated. | Read `hint` — it names `limit=0` (everything) or a paging pattern. |
| `blocked` | The underlying fetch/ingest was blocked (e.g. a WAF challenge that couldn't be solved). | Not a cache gap and not a bad reference — an infrastructure problem on the `ingest` path. |
| `ambiguous` | A reference by a name (a title or an abbreviation such as `DPA 2018`, `MLR 2017`) that more than one cached document carries, and the call did not choose between them. Nothing was read and no provision is returned. `result.candidates` lists each (`source`, `document_id`, `title`, `jurisdiction`, `year`, `use`) and `hint` shows how to choose. Exit code is non-zero. | Repeat the call with `jurisdiction` (or `source`), or give the id. `get`, `validate`, `search(document=)` and the citation leg of `search(mode="auto")` refuse this way; plain text search does not, it returns hits from every document, each labelled with its jurisdiction. |
| `not_run` | A `search` whose every query was made only of common words: it was refused before it ran, so nothing was looked for (not `not_found`, which says a search found nothing). `result.ignored_terms` and `result.ignored_queries` name them. | Read `hint`: add a distinctive word, or quote an exact phrase of two or more words. |
| `unsupported` | **Not an error.** The source genuinely doesn't offer this verb — e.g. Sweden has no glossary, so `define --source se` always returns this. | Don't retry; the capability doesn't exist for this source. Check `sources` for what each source actually supports. |
| `error` | Something broke that isn't one of the above — a bad argument, an unexpected exception while checking. | Read `error` for detail. This is the only status that represents a genuine failure rather than a legitimate outcome. |

The distinction that matters most: `not_cached`, `not_found`,
`too_large`, and `unsupported` are all **legitimate answers**, not
failures — each one tells you something true and, where relevant,
hands you the fix in `hint`. Only `error` (and, for `ingest`,
`blocked`) means something actually went wrong.

## The five verbs

### `get` — cache-only read

```bash
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114"
.venv/bin/python -m gateway.cli get "uksi/2017/752" --granularity document
.venv/bin/python -m gateway.cli get "COBS 4.12A.1" --source fca
```

Never fetches. `source` is auto-detected from the reference shape
(a CELEX number or EUR-Lex citation, a `uksi/`/`ukpga/` id, an FCA
sourcebook citation like `COBS 4.12A.1`) unless `--source` is passed
explicitly.

An EU act is reached by its CELEX or official citation (`32023R1114`,
`Regulation (EU) 2023/1114`, a `Directive ...` form) under whatever id it is
cached as (`mica`): each parsed EU document records its own `celex`, and
`get` finds the one cached document that records it. If two cached ids
record the same CELEX, neither is chosen. Documents parsed before the
field existed lack it; re-run `scripts/regen_eu_outputs.py` (or
`ingest --force`) to add it. The private conversion index is an optional extra.

A cached EU act's short name is case-insensitive (`MiCA`, `Mica` reach `mica`),
tried only after every source has declined the reference as typed, so a
reference that resolves today still resolves to the same document. If two
cached ids differ only by case, only the exact spelling resolves. (`PSD2` is
claimed by the FCA Handbook as a chapter and still is; use `psd2` or
`Directive (EU) 2015/2366`.)

A cached UK act or instrument is also reached by its exact title
(`Financial Services and Markets Act 2000`, `The Payment Services Regulations
2017`), ignoring case, spacing, a leading "The" and a final ".", and only after every
source has declined the reference as typed. Never a prefix or a near match; a
title held by any other cached document of a source that records a document title (not EU or FCA, whose acts are cited by number or chapter; e.g. a UK and an Australian act of one name), resolves to neither; a point-in-time copy
is not a separate match; and "Data Protection Act 2018" is `ambiguous` while the UK and the Irish Act are both
cached (candidates listed; `jurisdiction` or `source` chooses), the Irish answer keeping its warning.

A UK instrument is also cited as written: `SI 2026/1219`, `S.I. 2026/1219` and `SI 2026 No. 1219` resolve to `uksi/2026/1219`, with or without a provision, in `get`, `validate`, `ingest` and the citation leg of `search`. `SSI`, `WSI` and `SR` resolve to `ssi`, `wsi` and `nisr`, never `uksi`; an instrument not held is `not_cached`. A bare number in `provision=` (in `get` and `validate`, not `search`) reads as the instrument's own kind: `article`, `regulation`, `section` or `rule` for UK instruments, `Article` for EU acts. A schedule is never read from a bare number. If two kinds hold that number the answer is `ambiguous` with `result.candidates`, never a pick. An FCA section or chapter citation (`BCOBS 2.3`, `SYSC 8.1`, `BCOBS 2`) returns the rules inside it in reading order (a chapter, all of its rules under the usual limit); a section the chapter does not hold is `not_found`, and the `hint` lists the sections it holds.

A `provision` (or the provision in a reference) that matches no id, printed label or
ancestor reference exactly is then matched ignoring case, spacing and a standard
abbreviation of its first word: `article 59`, `art 59`, `art. 59` reach `Article 59`;
`s 21`, `s. 21`, `sec 21` reach `section 21`; `reg 5`, `reg. 5` reach `regulation 5`.
Only when exactly one spelling in the document folds to it, so `Article 5(1)` never
becomes `Article 5`, `s 7` never `Schedule 7`, and two labels differing only by case
resolve to neither. Swedish, Dutch and guidance labels are always exact.

**Common names.** `common/instrument_aliases.json` is the one place abbreviations are kept (`MLR 2017`, `MLRs`, `EMRs`, `PSRs`, `FSMA 2000`, `UK GDPR`, `MiFID II`, `betaltjänstlagen`, ...); lex-hub reads the same file. An abbreviation or an exact title resolves to a cached document in `get`, `validate`, `search(document=)` and the citation leg of auto, and `sources` lists the aliases of the cached documents. A name carried by two cached documents (the UK and the Irish Data Protection Act 2018) answers `ambiguous` and is never picked; `jurisdiction` (or `source`) on `get` and `validate`, and the search filters, choose. A reference by id is never ambiguous. A query that cites a provision whose act is not recognised says so in `result.legs[0].unplaced` and `hint`; a query that is the name of one cached act adds `result.names_document`. Bare `GDPR` stays the EU act. The payments Approach Document answers to "Approach Document" and five longer names (see the file); a second cached document claiming one of them would make it `ambiguous`.

**Three things `limit` and references do.** `search(limit=0)` lists no hits but still answers `ok`, with `result.total` and `result.facets`, when anything matches (zero matches stays `not_found`): the way to ask "how many, and where". On `get`, `limit=0` is unchanged and means "all". `search(document=...)` takes an FCA chapter by id or reference (`cass13`, `COBS 4`, `cobs4`); a chapter not cached is `not_cached` with the ingest hint, as `get` says. `get` of an act and a provision side by side (`Regulation (EU) 2016/679 Article 6`, `MiCA Article 59`, `Article 6 GDPR`, `Financial Services and Markets Act 2000 s 21`) returns that provision exactly as `provision=` would; when the act resolves but the tail matches no provision it is `not_found` naming the tail, never the whole act. An explicit `provision=` wins. FCA citations accept trailing `R`, `G`, `E`, `D` or `UK` type markers in `get`, `validate` and the citation leg of `search(mode="auto")`; the marker is ignored for lookup, and a mismatch with the recorded provision type adds `result.warnings`. Chapter and section letters are preserved. An exact cached provision label wins before a type marker is removed; if the bare/type alternative also exists with that type, a warning explains the ambiguity. For an uncached EU instrument, the hint also names cached acts with the same year and number but a different instrument type (Directive, Regulation or Decision); these are suggestions, never substitutions. After a schema change, `scripts/regen_eu_outputs.py` refreshes existing on-demand outputs as well as base and secondary acts, using cached HTML; a missing capture fails loudly.

**The `limit`/`offset` gate.** This is the one piece of behaviour worth
reading twice: **omitting `limit` does not return a truncated
answer — it gates an oversized document behind `status: "too_large"`
and returns *no* provisions at all.** MiCA alone is ~2,100 provisions;
silently handing back the first 200 with no signal anything was cut is
exactly the kind of answer that looks complete and isn't. `limit=0` is
the explicit override that returns everything; `limit=N`/`offset=M`
pages through it N at a time. There is no "give me a reasonable
default slice" behaviour — you either ask for everything or you page.
A negative `limit` or `offset` is an `error` (it would slice from the end), as is a non-string reference or query.
A document that cannot be read is an `error` naming the cause, never `not_found`; whatever else escapes a verb is
returned as an `error` with the exception type and message.

```bash
.venv/bin/python -m gateway.cli get mica
# -> status: too_large, result.total: 2126, hint names limit=0

.venv/bin/python -m gateway.cli get mica --limit 0
# -> status: ok, all 2126 provisions
```

### `search` — full-text search across every cached source at once

```bash
.venv/bin/python -m gateway.cli search safeguarding custody "segregation of client funds" --limit 20
.venv/bin/python -m gateway.cli search client clients --source uk
.venv/bin/python -m gateway.cli search "data transfer" --document gdpr --limit 5          # inside one law
.venv/bin/python -m gateway.cli search custody --jurisdiction uk                           # every UK source and publisher
.venv/bin/python -m gateway.cli search "due diligence" --jurisdiction uk --issuer jmlsg    # one guidance publisher
```

Takes one or more query strings, ORed together — query expansion
("safeguarding" → "safeguarding", "custody", "segregation of client
funds") is the caller's job, not this tool's, same convention as
`common/query.py`. Spans every cached document from every source
unless `--source` narrows it — this is the thing `common/query.py`
cannot do: that tool only indexes the top-level `output/*.json` files,
missing `output/secondary/`, `output/uk/`, and all of FCA entirely.
Each hit carries a short excerpt in `text` and the same excerpt with
matching terms marked in `snippet`. Use `get` for the full provision.
`result.provisions_indexed`/`result.documents_indexed` report exactly
how much was searched, so a caller never has to guess at coverage.
`result.skipped` lists unreadable sources or documents as objects with
`source`, `document_id` (`null` for a source-wide failure), and `error`.
Matches with anything skipped return `partial` (hits in `provisions`,
unread documents in `result.skipped`); no matches and anything skipped is
`error`, because absence cannot be established reliably; no matches and
nothing skipped is `not_found`.

`source` may be repeated (`--source uk --source nl`) to search several sources;
the envelope then lists them in `source`.
One source is ranked against that source alone, as before. Several sources
are ranked against everything indexed and then narrowed, so their order is the
order an unscoped search would give them. The JSON fallback (index off or
unusable) ranks several sources against those sources only, so the same hits
can come back in a different order there.

#### Narrowing by document, jurisdiction, issuer and layer

`source` is not a country and not a law: UK material is spread over `uk`, `fca`
and part of `guidance`, and `guidance` also holds EU material. Four more
arguments narrow a search (verb arguments `document`, `jurisdiction`, `issuer`, `layer`;
CLI `--document`, `--jurisdiction`, `--issuer`, `--layer`, each repeatable; MCP tool
arguments take one value or a list):

| Argument | Value | Effect |
|---|---|---|
| `document` | a reference, resolved exactly as `get` resolves it (`gdpr`, `Regulation (EU) 2016/679`, `uksi/2017/692`, `JMLSG Part I`) | search reads those documents only (a reference that names a provision, such as `..., Article 5`, is an `error`: `document` takes a whole document, use `get` for a provision) |
| `jurisdiction` | a name `gateway/schema.py` stamps on provisions (`United Kingdom`, `European Union`, `Sweden`, ...) or a code (`uk`, `eu`, `se`, `nl`, `ie`, `ca`, `au`), any case | every source and guidance publisher of that jurisdiction |
| `issuer` | `eba`, `esma`, `fca` or `jmlsg`, any case | guidance of those publishers only |
| `layer` | `legislation`, `rules` or `guidance`, any case (see Layers below) | documents of those layers only |

They combine by intersection, with each other and with `source`, so `issuer`
alone searches guidance only, and `--jurisdiction uk --issuer jmlsg` searches
JMLSG only. The scope is part of the query, so `limit` applies inside it
("the best five in GDPR", not "the best five overall"). A call that passes none
of the four takes the same path as before; the only difference in its answer is the `layer` key on each provision.

Nothing is widened silently. A `document` that does not resolve is `not_found`
naming it; one that resolves but is not cached is `not_cached` with the
`ingest` hint; an unknown jurisdiction, issuer or layer is `error` listing the known
values; filters that cannot overlap, or that select no cached document, are
`not_found` and `error` names the filters applied.

A narrowed search says what ran in `result.scope`: `sources`, `jurisdictions`,
`issuers` (lists of what was searched, `issuers` empty when guidance is not in
scope), `layers` (only when `layer` was given) and `documents` (the document ids, or `null` when `document` was not
given). `documents_indexed` and `provisions_indexed` count inside that scope,
and `result.skipped` lists unreadable documents inside it. When the FCA Handbook
is in scope `result.warnings` says that only cached chapters are searched.

**Choosing the reach.** `search` is broad by default (every cached source). On the MCP tool you must choose a
`jurisdiction`: one (`"uk"`), several (`["uk", "eu"]`) or `"all"`; it is not needed when you give a `document`, and a
call without it is refused with the list of jurisdictions held. The Python verb and the CLI keep the broad default
and also accept `"all"`; `"all"` anywhere in a `jurisdiction` list means no jurisdiction filter at all (`["uk", "all"]` is everything). Narrow further only if you want to, with `layer`, `issuer` or `document`, none of them
required:

```text
search(["safeguarding"], jurisdiction="uk", layer="rules")          # UK regulator rules only
search(["due diligence"], jurisdiction="all", layer="guidance", issuer="eba")
search(["crypto"], document="mica")                                 # a document settles the jurisdiction
```

FCA Handbook rules, guidance and evidential provisions are all returned together, never filtered. Each hit and each
provision carries `provision_type` (`Rules`, `Guidance` or `Evidential Provisions`); the `R`/`G`/`E` suffix of a
citation such as `CASS 7.13.14E` is in `id` and `label`. `get` already carried `provision_type`; `search` hits now
do too.

##### Hits that can be judged without a second call: `heading` and `within`

Every search hit carries two more keys (no other verb shows them; `get` is unchanged):

```json
{"source": "au", "id": "regulation-7-8-01a", "label": "regulation 7.8.01A",
 "heading": "Wholesale client money", "within": ["Chapter 7", "Part 7.8", "Division 2", "Subdivision A"]}
```

`heading` is the title of the provision the unit belongs to (a paragraph or point carries its section's title), or `null`
where the source gives none. `within` is the labels of the divisions around it, outermost first, `[]` where there is
none. They come from the parsed tree, per source:

| Source | `heading` | `within` |
|---|---|---|
| eu, uk | the article or section title; annex units: the annex title | `[]` for articles (the parsed tree holds no chapters or parts); annex units: `["Annex I"]` |
| se | the article's `title` as the source gives it (it can include the chapter heading) | the chapter read from the label (`["3 kap."]`); annex units: the annex label |
| nl | title and subtitle of the article or division | the structure above it (`["Titeldeel 1", "Hoofdstuk 1.1"]`); annex: the annex label |
| ie | section title | `["Part 4", "Chapter 1"]` from the Act's structure; S.I.s without one: `[]` |
| ca | section title | the headings it stands under, by printed label else title (`["PART I", "Definitions"]`) |
| au | section title (a subsection's own italic heading is still `heading` on `get`, not here) | `["Chapter 7", "Part 7.8", "Division 2"]` |
| fca | `null` (the Handbook gives a provision no heading) | chapter, section and sub-section names as the Handbook gives them |
| guidance | the section title | `[]` |

A unit placed nowhere has `heading: null, within: []`. Annex and schedule units (not AU, which names its schedules in the
outline) say only the annex, not its parts.

##### `result.not_searched`: what was in scope and not searched

`result.not_searched` is a list of `{source, document_id, reason, detail}`, `[]` when nothing known is missing. Today the
FCA Handbook is the one entry: only some chapters are cached, a search never fetches, so
`{"source": "fca", "document_id": null, "reason": "not_cached", "detail": "FCA Handbook: only 23 chapter(s) are cached, of CASS, CASSSCH, CASSTP, COBS. ..."}`.
It appears whenever the Handbook is in scope (no `source`, `source="fca"`, `jurisdiction="uk"`, `layer="rules"`) and is
absent when the filters leave the Handbook out. An empty answer is never proof that no rule exists.

It is a different list from `result.skipped`: `skipped` is documents the cache holds but could not read (each with its
error); `not_searched` is what the cache does not hold at all. Nothing is in both. The older prose in `result.warnings` is
unchanged. Other sources are searched over their cached documents (`documents_indexed` counts them); they do not name
the laws not cached.

##### Search defaults

<!-- defaults:start -->
Search defaults: over MCP mode is "auto"; in the verb and CLI it is unset (also mode="default", its 1.3.0 name), the plain search of the queries as exact phrases, ORed, best match first, and over MCP mode="plain" opts out. mode="auto" tries, in order, citation, phrase, all_words, prefix (Dutch only), embedded (a citation written inside a question), corrected (a word held nowhere read as the nearest held word: 5+ letters, one edit up to seven letters, two beyond) and any_words (a ranked looser match on at least two of the rarer words), and the first that matches answers; result.answered_by and each hit's match_kind say which, and the last three are looser than the words asked for. limit is 20 (limit=0 counts without listing hits). With no filter, every source, jurisdiction and layer held is searched (over MCP, say jurisdiction="all"). Ignored words: the, and, of, to, a, in, or, for, is, with; a query of only these is not run. A search that finds nothing, or does not run, carries result.reason (only_common_words, filtered_out, not_held, provision_not_found, no_act_named, one_distinctive_word, no_token_match) and a hint naming the next call.
<!-- defaults:end -->

The MCP instructions quote the block above (`gateway/defaults.py`); `tests/test_lex_search.py` fails if either differs from the code.

##### `mode: "auto"`: a cascade that says what it did

`search` without `mode` is as it always was in the verb and CLI; over MCP `mode` defaults to `auto` (pass `mode="plain"` for the plain search). `mode="auto"` (CLI `--mode auto`, MCP `mode`) reads the queries for you and
tries seven legs in order; the first that matches anything answers and the rest do not run. The first four are exact; the
last three are looser than the words you gave, are labelled, and never run for a short query written as a citation
(`Article 5`, `PRIN 2.1.1`), which would only find some other provision:

| Leg | Runs | Answers with |
|---|---|---|
| `citation` | always tried | every query resolves, as `get` resolves a reference, to a provision inside the filters: the provision and what sits beneath it, in document order |
| `phrase` | if the citation leg did not answer | the queries as exact phrases, ORed, best match first |
| `all_words` | if no phrase is held, and a query has two or more words | each such query's words all present in one provision, in any order |
| `prefix` | if nothing above matched, and a source in scope searches by prefix (today the Dutch one) | the existing prefix behaviour: units defining the word, and words that begin with it |
| `embedded` | if nothing above matched, and the question holds a citation | a citation written inside a longer question (`is MiCA Article 143 in force and what does it say`): the longest run of up to 8 words, with the provision at one end, that resolves as a citation. `result.cited_within` lists `{query, read_as}`; the other words are not searched |
| `corrected` | if a word of the query is held nowhere | each such word of 5 or more letters read as the nearest held word (one edit up to 7 letters, two from 8; a swap of two neighbours is one edit; ties go to the commoner word), then all the words. `result.corrections` lists `{from, to}`. A word that is a number is never corrected |
| `any_words` | if nothing above matched | a ranked looser match (BM25, the index's own; `result.weak_match` is true): provisions holding at least two of the query's rarer words, question words (what, how, vad, hur, wat ...) left out (the six rarest, words in more than 10% of provisions left out), best first; for fewer than three words, any one of them. A quoted phrase is searched as that phrase, and the words around it are not. If the question names a cached act (`DORA and NIS2 overlap on incident reporting`) the act is searched first (`result.named_documents`). `result.matched_on` lists the words |

```json
{"result": {"answered_by": "all_words", "total": 22, "capped": false, "facets": {"...": "..."},
            "legs": [{"name": "citation", "ran": true, "matched": 0}, {"name": "phrase", "ran": true, "matched": 0},
                     {"name": "all_words", "ran": true, "matched": 22}, {"name": "prefix", "ran": false, "matched": 0}]},
 "provisions": [{"label": "Article 10(3)(b)", "match_kind": "all_words", "heading": "...", "within": ["..."]}]}
```

- `answered_by` is `citation`, `phrase`, `all_words`, `prefix`, `embedded`, `corrected`, `any_words`, or `null` when nothing
  matched anywhere (then every leg that could run has, with `matched: 0`). `legs` always lists the seven, in order. `ran` is false for a leg not reached, and for
  one that cannot apply (`all_words` when no query has two words; `prefix` when no source in scope searches by prefix);
  `matched` is that leg's own total (0 when it did not run).
- Each hit carries `match_kind`: the leg that found it. `total`, `capped` and `facets` describe the answering leg's
  matches, not the legs before it, and the hits are the same shape as any search hit (a citation hit's `text` and
  `snippet` are the provision's full text).
- All filters (`source`, `jurisdiction`, `layer`, `issuer`, `document`) apply inside every leg. A citation whose document
  lies outside them is not answered as a citation: the leg matches nothing and the queries are searched as words, so a
  filter is never widened. `COBS 4.12A.1` with `jurisdiction="nl"` is searched as the phrase `COBS 4.12A.1`.
- Which queries answer as a citation:
  - A reference the registry resolves to a provision on its own: the FCA Handbook (`COBS 4.12A.1`), Dutch (`Wft 3:17a`),
    Swedish (`1 kap. 2 § FFFS 2017:2`) and guidance (`JMLSG Part I, paragraph 5.3.12`, `EBA/GL/2022/15, paragraph 14`).
  - Any source, an act and a provision named side by side, up to 8 words, act first or provision first: `MiCA Article 59`,
    `Article 59 mica`, `mica art 59`, `Regulation (EU) 2016/679 Article 6`, `Financial Services and Markets Act 2000 s 21`
    (checked on EU and UK; IE, AU and CA only if their act resolves the same way). The query is split at word boundaries,
    longest act first; a split is taken only if the act resolves exactly as `get` resolves it, the provision (a number is
    required) is spelled and folded as `get` does (`art 59` for `Article 59`) and selects something, and the document is
    inside the filters. It never picks another act than the one named.
  - Not a citation: an act alone (`mica`, `Regulation (EU) 2023/1114`; use `get`), a provision alone (`Article 59`), a
    provision the act lacks, an unknown or ambiguous act, a document outside the filters. These are searched as words.
- Every query must be a citation: a list mixing a citation with words skips the citation leg (intended) and searches all
  of them as words.
- `limit=0` returns an empty page (status `ok` when anything matches); `answered_by`, `total` and `facets` still name the leg that matched and count it.
- `result.not_searched` and `result.scope` describe the scope asked for, not the leg.

Examples (`jurisdiction` is required over MCP, as for any search):

##### When nothing is found: `result.reason` and `hint`

A `not_found` or `not_run` search never ends bare (either mode). `result.reason` is a short code a host can count and group
(many of one reason is a defect to fix, not a user error); `hint` names the next call. `result.unmatched_terms` lists words
held nowhere, whatever the outcome.

| `reason` | Meaning | `hint` says |
|---|---|---|
| `only_common_words` | `not_run`: every query is common words | add a distinctive word, or quote a phrase |
| `filtered_out` | the filters excluded matches that exist; `result.unfiltered` has `total` and `facets` | how many match without them, where most, and to repeat without or with that `jurisdiction` |
| `not_held` | a cited document is not cached, so it is not searched | the ingest call |
| `provision_not_found` | the cited document is held, the provision is not | to find it by subject with `search(document=...)` |
| `no_act_named` | a provision was cited with no act held here | to put the act first (`MiCA Article 59`) |
| `one_distinctive_word` | only one word is left once question words are left out; a ranked match needs two | to search it alone with `mode="plain"` or add a second word |
| `no_token_match` | no cached text has these words | which words, and to search the rest alone |

The default mode gives the same codes and, for `no_token_match`, says to try `mode="auto"`.

##### Index on and off

Both paths run the same FTS5 expressions over the same table and read the same vocabulary (an `fts5vocab` view of it, made
and dropped inside the call; nothing is stored, so no `index.SCHEMA` change). Answers are identical with `LEX_INDEX=off`: the
66 comparison questions of #92 are byte-identical on both. No declared difference.

```bash
.venv/bin/python -m gateway.cli search "Wft 3:17a" --mode auto                    # answered_by "citation"
.venv/bin/python -m gateway.cli search "client money" --mode auto --jurisdiction uk   # "phrase" if some provision says it
.venv/bin/python -m gateway.cli search "money client" --mode auto --jurisdiction uk   # "all_words": the phrase is nowhere, the words are
.venv/bin/python -m gateway.cli search "safegarding client funds" --mode auto     # "corrected": safegarding read as safeguarding
.venv/bin/python -m gateway.cli search "zzzz qqqq" --mode auto                    # answered_by null, status not_found, reason no_token_match
```

##### Common words

A query made only of common words ("the", "of the", "and or") matches a large share of every source and tells you
nothing, so it is not run. The answer is `status: "not_run"` (a search that did not happen, not `not_found`), `error`
names the words, `hint` says to add a distinctive word or quote an exact phrase, and `result.ignored_terms` (the
words) and `result.ignored_queries` (the queries) carry the same.

The words are a plain list in `gateway/common_words.py`, meant to be read and extended: ten English function words
(`the and of to a in or for is with`), no per-language lists, nothing legal or financial, and never a word that changes
a rule's meaning (`not`, `shall`, `may`, `must`, `no`). A query word is compared as the index folds it (lower case,
accents removed), whatever language the query is in, so a word that is a real word in another language stays off the
list. Nothing is measured and nothing is stored in the index.

- A phrase with a distinctive word is searched exactly, common words included: `"duty of care"`.
- A quoted phrase of two or more words is always searched as written, even if every word is common: `"shall not"`,
  `"and or"`. One quoted word is not a phrase.
- In the all-words leg of `mode="auto"`, common words are left out while a distinctive one remains, listed in
  `result.ignored_terms`; a quoted phrase keeps them.
- `queries` are ORed: a list with one usable query and one of common words runs the usable one and lists the other in
  `result.ignored_queries`. A query that is a citation is answered as one whatever its words.
- `validate` is not affected: a quote is matched word for word.

```bash
.venv/bin/python -m gateway.cli search "the"             # not_run: add a distinctive word, or quote an exact phrase
.venv/bin/python -m gateway.cli search "duty of care"    # searched exactly
.venv/bin/python -m gateway.cli search '"shall not"'     # searched as written
```

##### Facets: where the hits are

Every `search` answer carries `result.total`, `result.capped` and `result.facets`, counted over the whole matched set
(what the same search would return with no limit), not the page, so a wide search says how to narrow:

```json
"total": 538, "capped": false,
"facets": {
  "layer":        {"guidance": 292, "rules": 191, "legislation": 55},
  "jurisdiction": {"United Kingdom": 538},
  "issuer":       {"fca": 292},
  "documents":    [{"source": "fca", "document_id": "cass15", "count": 149}, ...]
}
```

(`search(["safeguarding"], jurisdiction="uk")`; `documents` is cut to ten here.) `layer`, `jurisdiction` and `issuer` map a
value to a count, largest first, ties by name; `documents` lists the ten documents with most hits, largest first, ties
by `source` then `document_id`. A document that has no value for a facet adds to none of it, so `issuer` counts guidance
only. Counts are distinct provisions (a repeated id in one document counts once, as the hit list shows it once), follow
the filters in force, and ignore `limit`. A search that matches nothing has `total` 0 and empty facets.

`capped` is true when the match count reached the internal cap (`gateway/index.py::MATCH_CAP`, 500,000 provisions, more
than the whole cache holds today): `total` is then the cap, a lower bound, and `facets` is `null`, because a cut-off
count would mislead (when `capped` is true, `total` is a lower bound, not a count). `capped` is never about `limit`. The index and the JSON path give the same counts. Use them to
narrow: `search(["safeguarding"], jurisdiction="uk", layer="rules", issuer=...)` or `document="cass15"`.

##### Layers

Every provision carries `layer`, right after `jurisdiction`, and the index holds it as `documents.layer`.
It says what kind of instrument the document is, and is one value per document:

| `layer` | What it is |
|---|---|
| `legislation` | made by a legislature, or by a government or minister under an Act: Acts, statutory instruments, EU regulations and directives, and EU delegated and implementing acts and technical standards (adopted by the Commission), Swedish SFS, and the Dutch, Canadian and Australian statutes and regulations |
| `rules` | binding instruments a regulator or supervisor makes in its own name: the FCA Handbook, Swedish FFFS, Central Bank of Ireland regulations, AUSTRAC rules, APRA prudential standards |
| `guidance` | everything in the `guidance` source (EBA, ESMA, FCA, JMLSG) |

An adapter declares it: `LAYERS` (the layers its source can hold, the first the default) and, where a source
mixes them, `layer_of(document_id)` (`se`, `ie`, `au`). `gateway/registry.py::layer_of` reads it. Provisions
inside a `rules` document keep that layer (a Handbook guidance paragraph is still
in a `rules` document; its `provision_type` says it is guidance). Cached documents per layer:

| source | legislation | rules | guidance |
|---|---|---|---|
| eu | 45 | | |
| uk | 8 | | |
| fca | | 23 | |
| se | 91 | 171 | |
| nl | 5 | | |
| ie | 9 | 5 | |
| ca | 9 | | |
| au | 5 | 2 | |
| guidance | | | 56 |

Licence notices. A `get`, `search` or `validate` answer that returns at least one ESMA
provision carries ESMA's disclaimer (the text in `sources/esma/documents/_model.py`) as one
string in `result.warnings`, once per answer however many ESMA provisions it holds. It is
added to the finished answer, not stored in the index, so the index and JSON paths agree; an
answer with no ESMA provision is unchanged. A caller that republishes ESMA text must keep it.

Ranking. A scope that reaches one source (`--document gdpr`, `--issuer jmlsg`)
ranks against that source's own relevance table, as `--source` does. A scope
that reaches several (`--jurisdiction uk` covers `uk`, `fca` and `guidance`) ranks
against everything indexed and is then narrowed, as several `--source` values
do. Unlike plain `source`, the JSON fallback follows the same rule for these
four arguments, so the index and the JSON return the same envelope; a scope that
reaches several sources first brings the whole index up to date, so it is current
before it ranks.

### The index

Every read verb answers from one SQLite file, `output/.index/lex.sqlite`
(`LEX_INDEX_PATH` moves it), so a call costs milliseconds whatever the size of
the cache: `search` is an FTS5 query, `get` and `validate` look the provision up
without opening its document, `define` is a lookup, and nothing but the open
connection is kept in memory. The JSON files stay the record of each parse.
The index is derived from them by calling each adapter's `provisions()`,
`warnings()` and `definitions()`, so adapters remain the only code that turns a
document into units, and it can be deleted at any time: it is rebuilt on the
next call (a full build of the whole cache takes about 12 s and 360 MB). The `documents`
table also holds each document's `jurisdiction`, `layer` and, for guidance, `issuer`, which
the search filters compare in SQL; the layout is `SCHEMA` 9, and an older file
is rebuilt on first use (so the first run after an upgrade re-indexes everything once).
Answers are identical to reading the JSON, byte for byte (`tests/test_index.py`).

It is brought up to date, per document, when that document's file differs in
size, modification time or identity (inode and ctime, which a copy that keeps the
mtime cannot preserve) from what the index recorded (only that document is
re-read), or when the code that produces the source's units changed. That code is
fingerprinted per source: the adapter, its `sources/<name>/` package, and the
`common/` and `gateway/` modules those import (followed through import lines;
tests are excluded). A parser or adapter edit therefore re-indexes the sources it
touches, and no other, without a `SCHEMA` bump; `SCHEMA` is for table-layout changes
only. A clone, backup restore or fresh copy of the data directory changes every inode and ctime, so it forces one full rebuild (about half a minute); the code fingerprint is computed once per process, so a long-running server sees a code edit after a restart. A document that failed to index keeps its stamp and is tried again only when its
file or that code changes, not at every start. The check runs at these moments:

- once, the first time a process reads a source;
- after every `ingest`, and at the end of every `scripts/regen_*_outputs.py`;
- on demand: `.venv/bin/python -m gateway.cli reindex` (`--full` drops the
  file and rebuilds it).

`LEX_INDEX_CHECK=always` checks before every call (for someone who edits `output/`
while a server runs); `never` skips the first-use check (an index with nothing
for a source is still filled). `LEX_INDEX=off` reads the JSON on every call.
`sources` reports `result.index`: whether it is built, how many documents and
units it holds and when it was last brought up to date.

`index.refresh()` returns a `Refresh` (truthy when every source is up to date; `.changed`,
`.failed`, `.message()`). If another process holds the write lock past 5 s it reports that, `ingest`
adds it to `result.index` and `result.warnings`, and the next read sweeps again; reads that meet a
busy writer, or a source whose sweep failed, read the JSON and do not try again for 30 s.

A missing, damaged or locked index never reaches the caller: it is rebuilt, or
the call reads the JSON and says why in `result.index` (`not used: ...`). A
document that cannot be read is left out and listed in `result.skipped`, as
before, and read again at the next check. The old `LEX_SEARCH_NO_CACHE=1` now
affects only that JSON fallback; `LEX_INDEX_CHECK=always` is its replacement.

**A new adapter** defines `cache_paths()` (`{document_id: file}` for every id
in `documents()`; optionally `shared_files()` for files all of its documents
depend on, and `facts(document_id)` for small facts its `resolve` would
otherwise open every file to read). Without `cache_paths()` the adapter is read
from its JSON as before, and a search that includes it reads the JSON for every
source.

Unscoped `search`, `define` and the `sources` document count cover each
source's **current** text only: a UK point-in-time version
(`ukpga/2007/3@2026-03-01`) is left out so the same provision never comes
back twice with historical text mixed in. A dated version stays reachable by
its own id through `get` and `validate`.

Search hits append `status`, `in_force_from` and `ceases` after their existing keys when the served source unit provides a non-empty value. These fields pass through unchanged on both read paths and every search mode; absent dates or statuses are omitted, never inferred.

### Document facts

Each document's `documents.facts` (JSON) holds what its adapter's `facts(document_id)` reads from the parsed output
(or, for EU, the cached source page): a key the document does not state is absent, never guessed or empty. `get`
returns them on `document.facts` (beside the tree at `granularity="document"`), `sources --source <name>` lists
them for every document of a source (`result.document_facts`), and `catalogue` repeats the guidance dates and status.
Reading them is a lookup: the index when it holds the document, else the adapter. Keys:

| Source | Keys (each only when stated) |
|---|---|
| `eu` | `celex`, `act` (first title line), `title` (the "on ..." line), `date` (ISO, from "of 31 May 2023"), `source_check` (the ingest gate's report: `words_compared`, `excluded_words`, `frame_words`, ...). A consolidated text has no title block, so no `act`, `title` or `date` |
| `uk` | `title`, `type`, `made`, `laid`, `coming_into_force` (the prose the output holds), `made_date`, `laid_date`, `coming_into_force_date`, `enacted_date` (an Act's enactment date) (ISO, from the CLML metadata in the cached source XML; absent when it states none), `valid_date` (the date the text is current to), `source_url`, `all_provisions_repealed` (`true` only; a derivation, not a source statement: the cached XML marks every top-level provision `Status="Repealed"` (or it is a container of such), the output has no recitals, and a dot-fill-only provision without that status does not count; the preliminary text is not a provision), `unapplied_effects` (only when the publisher lists any still to be applied; those it will never apply are in the document JSON only: `as_at`, `count`, `in_force`, `pending`, `undated`, and how many no unit carries: `document_wide` names no provision, `unplaced` names one not in the text) |
| `guidance` | `title`, `reference`, `issuer`, `doc_type`, `legal_weight`, `lifecycle_status`, `status_as_of`, `published`, `published_precision`, `published_basis`, `updated`, `updated_precision`, `updated_basis` (a `*_basis` says when the date is not first publication, e.g. a consolidated version's date), `applies_from`, `responses_close` |
| `fca` | `title` (the chapter's name), `sourcebook`, `timeline_date`, `fetched_at` (the day this chapter was fetched, where its copy records it) |
| `au` | `register_id`, `title` |

Changing what an adapter reads re-indexes its source through the code fingerprint; no `SCHEMA` bump.

### `define` — glossary lookup, exact first

An exact term or alias always wins. Otherwise (#93) the term is read as the same words with other hyphens, spaces or case (`emoney`, `E-Money`); as the short or long form of a term (`EMI` = `electronic money institution` = `e-money institution`; `e-money` = `electronic money`; the pairs are `common/term_abbreviations.json`, which lex-hub reads); then with a small typo (`emonye`; the rules of `search`'s corrected leg). `result.matched` lists `{asked, term, reason, detail}` with reason `variant`, `short_long_form` or `typo`, and `hint` repeats it. More than one distinct plausible term is `ambiguous` with `result.candidates`, no pick. Nothing close is `not_found` with `result.reason` `no_term_match`, `result.nearest` and a hint. In `search(mode="auto")` a single short query is also read as a term: `result.definitions` (and `matched`) are added beside the hits, and answer a search that found nothing (`answered_by` `term`) when no filter narrowed it.


```bash
.venv/bin/python -m gateway.cli define crypto-asset
.venv/bin/python -m gateway.cli define DLT --source eu
.venv/bin/python -m gateway.cli define "relevant person" --document uksi/2017/692
.venv/bin/python -m gateway.cli define "payment account" --jurisdiction eu
.venv/bin/python -m gateway.cli define "e-money" --source fca   # FCA Glossary "electronic money"; result.matched says how
```

Matches the canonical term or any alias exactly, then forgivingly (see above); exact entries come first. Searches every source with a glossary unless `source`, `document` or `jurisdiction` narrows it. Document references and jurisdiction names/codes follow `search`'s rules, accept one value or a list (repeat the CLI flag), and intersect; unknown, uncached or conflicting filters never widen the lookup. `jurisdiction="all"` means no jurisdiction filter. A narrowed answer appends `result.scope`.

Every distinct definition site is returned in the existing order, with its source and document. EU slug/CELEX cache aliases appear only under their canonical cached document ID; original and explicitly consolidated versions remain separate. `get` keeps its existing document IDs. FCA has no glossary: `source="fca"` returns `unsupported`, while a broad lookup uses sources that support definitions. `result.skipped` reports read failures; matches with failures are `partial`, and no matches with a failure are `error`.

### `validate` — does this citation exist, and is this quote genuine?

```bash
.venv/bin/python -m gateway.cli validate "mica" --quote "some genuine sentence from the document"
.venv/bin/python -m gateway.cli validate "COBS 4.12A.1" --quote "prescribed form of risk warning"
```

Three outcomes stay distinct, and conflating any two of them is the
exact bug this verb exists to prevent:

- `status: not_found` with `result.exists: false` — checked, genuinely absent (never `ok` with no provisions).
- `result.exists: true, result.quote_found: false` — the citation is
  real but the quote isn't in it (a likely misquote/hallucination).
- `status: "error"` — the check itself **could not complete** (a real
  read failure). This is never reported as `exists: false` — a failed
  check and a confirmed absence are different facts, and collapsing
  them into the same signal would hide real failures (`sources/fca/lookup.py`
  follows the same rule).

A successful quote check returns the first matching unit in reading order.
An omitted quote checks existence only. An empty or whitespace-only quote
returns an error. A failed match can still return the first unit of the
requested scope. Always check `quote_found` before using it as evidence.

**Name the provision, or you are checking the whole document.** FCA and
supported guidance references can carry a provision on their own — `"COBS 4.12A.1"`
resolves to a document *plus* that exact provision. EU and UK
references (`"mica"`, `"uksi/2017/752"`) name a document only, so add
`--provision`, which accepts either the citation id or the printed
label:

```bash
# Checks the quote against the WHOLE regulation. scope: "document".
.venv/bin/python -m gateway.cli validate mica --quote "..."

# Checks it against Article 6(1) alone. scope: "provision".
.venv/bin/python -m gateway.cli validate mica --provision 006.001 --quote "..."
.venv/bin/python -m gateway.cli validate mica --provision "Article 6(1)" --quote "..."
```

`result.scope` always says which check actually ran, so a caller can
tell a precise verification from a loose one rather than having to
infer it. This matters: without a provision, a quote lifted from
Article 90 will happily "verify" a citation to Article 3 — the exact
hallucination this verb exists to catch. Treat a `"document"`-scope
pass as "this text is somewhere in this document", which is a weaker
claim than it looks.

A bare provision number with no document context (`validate
"Article 3(1)" --source eu`) still returns `not_found` — "Article 3(1)"
names no regulation, so there is nothing to look in. That is a
malformed request, not evidence the citation is fabricated.

### `ingest` — fetch, parse, cache

```bash
.venv/bin/python -m gateway.cli ingest "Regulation (EU) 2019/2088"
.venv/bin/python -m gateway.cli ingest "uksi/2017/752" --force
```

**The only verb with side effects.** It touches the network, may drive
a browser (EU side), may take tens of seconds, and writes new files
under `output/`. Deliberately separate from `get` so nothing behind a
read call ever surprises a caller with a fetch.

A consolidated EU text is ingested by its own CELEX
(`ingest "02015L0849-20240709"`, or the dated ELI URL) and is a separate
document from the original (`32015L0849`). Cite provisions through that
document id and each provision's `label` ("Article 47(1)",
"Article 2(1)(3)(g)"). See `sources/eu/README.md` for how its amendment
markers are recorded.

**`--force` genuinely re-fetches for UK only.** `sources.uk`'s ingest
entry point accepts a force flag and honours it. EU and FCA do not:
`sources.eu.ingest.ingest()` takes no force parameter at all and always
short-circuits to the cached result if one exists, so `--force` against
an EU reference silently does nothing beyond report the cached `ok` —
this repo's policy is not to modify `sources.eu`, so that gap stays.
FCA's `crawl_chapter()` (which `ingest` calls) always re-fetches regardless of the flag, so
`--force` is a no-op there too, just a harmless one (it re-fetches
either way) rather than a silently-ignored one.

### `sources` — capability discovery

```bash
.venv/bin/python -m gateway.cli sources
```

Returns, per source, which verbs it answers and how many documents are
currently cached (`result.sources.<name>.verbs` / `.documents`). This
is how a caller finds out FCA has no `define` without having to try it
and get `unsupported` back first. `sources --source <name>` also lists that
source's documents with their facts (`result.document_facts`, see "Document facts").
If a source cannot list its documents, its `documents` is `null` and its
`error` contains the reason.

### What the UK adapter serves from `trailing_text`

Besides paragraphs, points and schedule items, the UK adapter serves prose
that sits outside any provision:

- an article's `trailing_text`, after its last paragraph, as `<article id>-closing`
  (label: the article's);
- a schedule part's `trailing_text`, after that part's items, as
  `<schedule id>-text-<n>` for the n-th part (label: the part's). The parser
  keeps a part's lead-in and closing prose in one field, so for a part that has
  items the prose cannot be placed before or after them — it is served after.

**Not served (named exclusion):** dot-fill (`. . . .`), the placeholder left
where text was repealed. It carries no words. Only strings made of dots,
spaces and the ellipsis character count as dot-fill. Seen in `ukpga/2000/8` section 136,
`uksi/2005/1529` Schedule 3, Part 2 and `uksi/2017/692` Schedule 3ZA. A
`trailing_text` with any letter or digit is served.

`gateway.adapters.uk.unserved_text(data, units)` checks containment: every
non-empty `text`/`trailing_text` of a recital, paragraph, point, sub-point and
schedule item, plus article and schedule-part `trailing_text`, must appear
(whitespace-normalised) inside some served unit. It runs over every cached UK
document in `tests/test_lex_adapter_uk.py`.

**Not checked:** a field split across two units (the check joins all served
text before matching, so it passes; no cached document has one — every
field in the 8 cached documents sits whole inside a single unit); order of units (tests cover it on hand-built data); text that
is served twice or in the wrong unit (a substring match cannot tell); titles
and headings, `amendments`, `terms_used`, `data_table`, `definitions`,
`preliminary` and `explanatory_notes` (deliberately not flattened); a field
whose words are lost inside a longer served unit that happens to contain
them.

## The two tiers, and when `document` is `None`

Every verb that returns provisions returns them as a **flat list** —
tier 1, the "provision" shape below — regardless of source. Some
sources additionally have a **tier 2**: the full nested document tree
(recitals/articles/paragraphs/points/annexes for EU and UK), returned
in the `document` key when `get` is called with
`--granularity document`.

`document` is `None` whenever:
- `--granularity provision` (the default) was used — tier 2 wasn't
  asked for.
- The source has no tree to offer at all. **FCA is always `None`
  here** — the Handbook API returns a flat provision list with HTML
  content blobs, not a hierarchy this codebase can rebuild into a tree.
  This is exactly what an optional tier 2 is for: FCA simply doesn't
  have one, and that's a real property of the source, not a gap to
  fill in.

## The flat provision shape

Every entry in `provisions` — from `get`, `search`, or the single-item
list `validate` returns — is the same shape regardless of source:

```json
{
  "source": "eu",
  "document_id": "mica",
  "id": "003.001.point_5",
  "label": "Article 3(1)(5)",
  "text": "'crypto-asset' means...",
  "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32023R1114"
}
```

`label` is always the real citation string for that jurisdiction
("Article 3(1)(5)", "regulation 5(1)(a)", "COBS 4.12A.1") — build
citations from it, never from `id` (an internal key) or a class name.
`url` is `None` when it can't be constructed with confidence (see the
FCA row below). Adapters may add extra keys (FCA adds
`provision_type`); the six above are guaranteed on every source.

**Closing words (EU and UK).** A paragraph or point that has a lead-in, sub-items
and closing words ("…the person must give notice to the Authority.", or a
"but if…" proviso) is served in statute order: the node's unit carries the
lead-in only, its sub-items follow, and the closing words come last as a
unit with id `<node id>-closing` and the node's own label. A node with no
sub-items keeps its text and closing words in one unit. An empty lead-in
stays an empty unit, so the closing words never move ahead of the points.

**Annex part text (EU).** An annex part's `trailing_text` (its lead-in and/or
closing prose, which the parser keeps in one field) is served as one unit after
the part's last item, with id `<annex id>-text-<n>` (n = the part's 1-based
position in the annex; parts have no id of their own) and the part's label
("Annex V, Part II: Validation rules"), or the annex's label when the part has
no title. The id is extended (`-text-1-2`, …) if a real id holds it. This is
the same scheme the UK adapter uses for schedule parts.

**Titles and annex data tables (EU).** Headings and tables with no paragraph to
sit in are served as their own units, so `get`, `search` and `validate` find them:

- an article's `title` as `<article id>-title` (label: the article's, or its id
  when it has none), ahead of its paragraphs;
- an annex's `title` as `<annex id>-title` (label: the annex's), ahead of its parts;
- an annex part's `title` as `<annex id>-part-<n>-title` (n = the part's 1-based
  position), ahead of that part's items; the label is the part's, which already
  reads "Annex V, Part II: Validation rules";
- an annex's `data_table` as one unit `<annex id>-table`, after the annex's parts
  (its position among them is not recoverable). Rows are on their own lines and
  cells joined by ` | `; row and column structure is not preserved (the UK
  flattening). Rows with no words are dropped.

Ids are extended (`-title-2`, …) if a real id holds them. **Not served (named
exclusions):** `terms_used` (citation links, no text of their own) and
`definitions` (answered by `define`; the same words are in the articles).

`gateway.adapters.eu.unserved_text(data, units)` checks containment per unit.
`provisions()` records the exact id it allocated for every field (including a
`-2`/`-3` extension), and each non-empty field must appear (whitespace-normalised)
inside the unit with that exact id: the node's own id for a recital, paragraph,
point, sub-point or annex item `text`; for `trailing_text`, the node's
`<id>-closing` unit when the node has sub-items (its lead-in does not count), or
the node's own unit for a leaf; `<id>-title`, `<annex id>-part-<n>-title`,
`<annex id>-text-<n>` and `<annex id>-table` for the other fields (an article's
own `trailing_text` is served as `<article id>-closing`, after its paragraphs).
The same words elsewhere in the document, or in a real unit with a lookalike
id, do not satisfy it, and a field split across two units is reported. It runs
over every cached EU document in `tests/test_lex_adapter_eu.py`, which also
deletes the title units and asserts the check reports them.

**Not checked:** order of units (tests cover it on hand-built data); text served
twice; a field whose words sit inside a longer unit of the right id.

EU and UK article, paragraph and point lookups by ID or label include their
descendants in reading order. The optional `ancestor_refs` field records the
IDs and printed labels of enclosing nodes. Specify the generated closing ID
to select just the closing words. A `validate` quote that runs from the lead-in into the closing words
does not match as one unit, because the statute text between them is the
points. If a real id ever equals a generated `-closing` id, the generated id is
extended (`-closing-2`, `-closing-3`, …) until it is free, so a generated id
never clashes with a real one and the real one keeps its own. Real ids are
served unchanged; their uniqueness is checked at ingest.

## Sources

| source | `get` | `search` | `define` | `validate` | `ingest` | tier 2 (`document`) | notes |
|---|---|---|---|---|---|---|---|
| `eu` | yes | yes | yes | yes | yes | yes | EUR-Lex, via `sources.eu`. `ingest` needs a real browser (Playwright) to clear EUR-Lex's WAF. |
| `uk` | yes | yes | yes | yes | yes | yes | legislation.gov.uk, via `sources.uk`. `ingest` is a plain HTTP fetch, no browser needed. |
| `fca` | yes | yes | yes | yes | yes | **no** | FCA Handbook API, via `sources/fca`. `define` needs the bulk-loaded Glossary. |
| `se` | yes | yes | **no** | yes | yes | yes | Swedish statutes (SFS) and Finansinspektionen's FFFS code, via `sources/se`. Reads a **local mirror of a third-party corpus** — `ingest` makes no network call. |
| `nl` | yes | yes | **no** | yes | yes | yes | Dutch legislation (BWB, wetten.overheid.nl), in Dutch, via `sources/nl`. `ingest` fetches BWB XML over plain HTTP (SRU search plus the publications repository). |
| `ie` | yes | yes | yes | yes | yes | yes | Irish Acts and S.I.s (Irish Statute Book, Law Reform Commission revised Acts), via `sources/ie`. |
| `ca` | yes | yes | yes | yes | yes | yes | Canadian federal Acts and regulations, English only, via `sources/ca`. `ingest` reads Justice Canada's LIMS XML from its public GitHub repository. |
| `au` | yes | yes | yes | yes | yes | yes | Australian Commonwealth Acts and instruments (Federal Register of Legislation, APRA, AUSTRAC), via `sources/au`. |
| `guidance` | yes | yes | **no** | yes | yes | yes | Guidance from EBA, ESMA, the FCA (FG/PS/CP) and JMLSG, via `sources/eba`, `sources/esma`, `sources/fca_guidance`, `sources/jmlsg`. |

**FCA has no tier-2 tree**: the API returns a flat provision list with no
document hierarchy, so there is no tree to expose. Its `define` reads the
Glossary, held as the document `glossary` by the bulk loader
(`sources/fca/README.md`); before a bulk load `define` finds nothing.

**Sweden has no `define`, and its text is third-party-derived.**
Swedish statutes do define terms ("I denna lag avses med ..."), but the
upstream corpus does not mark them up, so a glossary here would have to
be invented — the verb is omitted rather than answered emptily, the
same reasoning as FCA's. More importantly, `se` provisions come from
[lagen.nu](https://lagen.nu/), which is **not an official source**: the
text is consolidated but not authentic, and the structure was derived
by a parser that its own maintainers say can introduce errors. Every
`se` document carries an `authority` block saying so. See
[`sources/se/README.md`](../sources/se/README.md) before citing
anything from it.

**A Swedish provision awaiting amendment is returned TWICE.**
Consolidated Swedish text prints both the version in force and the one
replacing it, under the same number. Both come back, each carrying
`in_force_from`/`ceases` — **check those dates before quoting a
provision as current.** Returning one silently would answer "what does
2 § say" with a date-dependent guess.

```bash
python -m gateway.cli get "1 kap. 2 § lag (2017:630)"
# -> 1 kap. 2 §   ceases=<date>
#    1 kap. 2 §   in_force_from=<date>
```

**The Netherlands has no `define`, for the same reason as Sweden.** BWB marks
a defined term with the same element it uses for emphasis, so a glossary would
be guessed. Dutch text is served in Dutch only (`document.language` is `"nl"`).

**Read `status` and the version fields before quoting a unit as current law.**
Canadian and Dutch units carry `status` (repealed, not yet in force) with
`in_force_from`/`ceases` where the source gives a date; a Dutch article
repeated under one number is keyed by date, as in Sweden. Irish units carry
`version` (`revised` or `as_made`), `authoritative` (False for the Law Reform
Commission's unofficial consolidation) and `updated_to`; an Irish S.I. is as
made and never consolidated. Australian units carry `kind` (operative, note,
example, simplified outline and so on) so an explanatory unit is not cited as
the law, and the adapter's `warnings()` says what to check before treating a
text as current. Canadian quoted amending text is a labelled "[quoted text]"
point, never part of the body or the glossary, and schedule tables come with
their row and column structure in `table_row`. Each source README's "Read this
first" lists the rest.

**FCA chapters are cached on demand.** Gateway `get`, `search` and
`validate` read only cached chapters. `get` and `validate` on an
uncached FCA citation return `not_cached` with the hint `call ingest
with ref=<citation>`; `ingest` fetches that chapter from the Handbook
API (needs `FCA_HANDBOOK_API_TOKEN` in `.env`) and caches it. `search`
never fetches, so an uncached chapter gives no hits. Any chapter of the
Handbook can be cached this way; the default crawl scope (COBS 4 and all
of CASS) is set in `sources/fca/scope.py`. FCA guidance PDFs (FG/PS/CP)
are the separate `guidance` source.

**FCA URLs are chapter-level only.** `provision["url"]` for an FCA hit
points at the chapter page (e.g.
`https://www.handbook.fca.org.uk/handbook/COBS/4/`), never a
section-level deep link — the Handbook site returns HTTP 200 for
nonexistent sections, so a constructed section URL can't be verified
and could silently be wrong. Cite by `label` (the `COBS 4.12A.1`-style
string), not by URL, when precision matters.

Run `.venv/bin/python -m gateway.cli sources` for the live version
of this table (verb list plus how many documents are cached).

## MCP

The same five verbs are available over MCP stdio, so an MCP client can
query the corpus without shelling out to the CLI. This is a transport:
every tool returns the seven-key envelope above, unchanged. There is
no extra query logic.

Read-only tools, always registered: `get`, `search`, `define`,
`validate`. `ingest` is the only verb with side effects and is
registered **only** when `LEX_MCP_ALLOW_INGEST=1`.

Start the server (stdio; your client talks to stdin/stdout):

```bash
.venv/bin/python -m gateway.mcp
```

Confirm it loads and lists the four read-only tools:

```bash
.venv/bin/python -c "import asyncio; from gateway.mcp import create_server; print(sorted(t.name for t in asyncio.run(create_server().list_tools())))"
```

Expected: `['define', 'get', 'search', 'validate']`. Repeat with
`LEX_MCP_ALLOW_INGEST=1` in the environment to see `ingest` as well.

The command must be an interpreter that has this repo's dependencies
(including `mcp==1.28.1` from `requirements.txt`). `cwd` must be the
directory that contains the `gateway/` package (the repo root).

### Claude Code

Drop this as `.mcp.json` in the repo root, replacing both paths:

```json
{
  "mcpServers": {
    "lex": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": ["-m", "gateway.mcp"],
      "cwd": "/ABSOLUTE/PATH/TO/lex-parser"
    }
  }
}
```

Or from the repo root:

```bash
claude mcp add --transport stdio --scope project lex -- /ABSOLUTE/PATH/TO/.venv/bin/python -m gateway.mcp
```

To expose `ingest` as well, add `"env": {"LEX_MCP_ALLOW_INGEST": "1"}`
next to `cwd` in `.mcp.json`, or pass `-e LEX_MCP_ALLOW_INGEST=1` to
`claude mcp add`.

### Codex

Add this to `~/.codex/config.toml` (or the project's Codex config),
replacing both paths:

```toml
[mcp_servers.lex]
command = "/ABSOLUTE/PATH/TO/.venv/bin/python"
args = ["-m", "gateway.mcp"]
cwd = "/ABSOLUTE/PATH/TO/lex-parser"
```

To expose `ingest`:

```toml
[mcp_servers.lex.env]
LEX_MCP_ALLOW_INGEST = "1"
```
