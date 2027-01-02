---
source: "fca"
title: "FCA Handbook API"
jurisdiction_key: "fca"
language: "en"
authority: "official"
fetch: "api-key"
licence: "FCA Handbook API terms (token required)"
redistributable_fixtures: true
entry_point: "sources/fca/scripts/ingest.py"
regen: "sources/fca/scripts/sync.py"
gate: "none"
proves: "Existence of a citation and, with a quote, that the quote is a genuine substring of the real provision text (validate)."
does_not_prove: "Anything about chapters not cached; the module caches the API's own JSON and does not parse."
verbs: ["define", "get", "ingest", "search", "validate"]
status: "validated"
limits: ["Technical Standards not loaded", "default scope is COBS 4 and CASS; the whole Handbook comes from the bulk loader"]
caller_traps: ["not_cached", "scope", "glossary needs the bulk loader"]
skill: "fca-handbook-query"
---

# FCA Handbook API

## Read this first

- **Fetch, cache and query, not a parser.** The API already returns structured JSON. Needs `FCA_HANDBOOK_API_TOKEN` (free key, in `.env`, never committed).
- **One-call lookup.** `chapter_id` is derivable: `sourcebook.lower() + chapter_number`, letter suffix kept (`COBS 4.12A.1` is `cobs4`). `sources.fca.lookup.lookup()` is cache-first, then live.
- **The gateway does not go live.** `get` and `validate` return `not_cached` with a hint to run `ingest`; `search` covers cached chapters only (FTS5, deliberately separate from `common/query.py`).
- **Scope.** Any token reaches the whole Handbook; the default crawl scope (`scope.py`) is COBS 4 and all of CASS.
- **API quirks.** An unknown `chapter_id` returns `400`, not `404`; a past `timeline_date` returns `422`. The tree-walk fallback triggers only on not-found or invalid-request (not the base `FcaApiError`), so auth, rate-limit and server errors propagate instead of becoming "not found"; `validate` raises on a real API failure rather than reporting `exists: False`.
- **`define` needs the bulk load.** The Glossary route is `/get_latest_glossary` with an empty body (its `filter_by` param 500s whatever the value). `scripts/bulk.py load` writes it as the document `glossary` (`output/fca/glossary/glossary.json`); until then `define` finds nothing. Technical Standards are not built.
- **Bulk load.** `scripts/bulk.py pull` (network) fills a raw snapshot folder kept outside the repo (deletable if API access is revoked); `scripts/bulk.py load` converts it and prints the delta and counts (see "Bulk load and refresh").
- **"Held as of" is a chapter-level fetch day, not a per-provision date.** `_meta.fetched_at` is the day the bulk pull fetched that chapter (older loads only have `_meta.timeline_date`, the day the tree was taken). A provision changes on its own FCA date, so a chapter held as of one day can lag the live text by any change the FCA published since; two provisions with the same `held_as_of` can be different wordings. Each provision carries the FCA's own date for its wording as `ProvisionDate` (the gateway returns it as `provision_date`); `TimeLine` is the timeline the provision belongs to, not a version. Nothing in the cache says whether the FCA has changed a provision since the pull: run `scripts/compare_fca_held_vs_live.py` (read-only on the held data, one live fetch per chapter; a stopped run resumes with the same command) to list held-versus-live differences, and refresh with `bulk.py` (issue 193: DISP 1.10.1 was held as the 2022 wording while the live text had changed, and the whole of DISP 1.10B had been removed).
- FCA *guidance* PDFs (FG/PS/CP) are a different source, `sources/fca_guidance/`.

## What the source is

Self-contained source module: client code, docs, tests, and cache
config all live under this one folder (`sources/fca/`). Every source
follows the same shape.

First-party reference for the FCA's Handbook API — Handbook, Technical
Standards, and Glossary text as a live authenticated JSON API. The
official docs are gated behind a personal login and are thin even once
you're in (`https://handbook.fca.org.uk/handbook-api`, "Manage Token") —
this doc combines what they say with behaviour observed against the live API.

This module reads the Handbook API only. It does not read PDFs; FCA
guidance PDFs (FG/PS/CP) are a separate source, `sources/fca_guidance/`.

**Getting started.** Get an API key from
[handbook.fca.org.uk/handbook-api](https://handbook.fca.org.uk/handbook-api)
and put it in `.env` (repo root, gitignored) as `FCA_HANDBOOK_API_TOKEN`;
see `.env.example`. Any user with a token can look up and cache any part
of the Handbook. Nothing is limited to the default scope below.

## Fetch and versions

### Base URL and auth
```
https://api.handbook.fca.org.uk
```

`Authorization: Bearer <token>` on every route (`HTTPBearer`).

**Cloudflare blocks bare Python `urllib` requests** — returns a
disguised `403` with body `error code: 1010`, not our API rejecting the
token. A normal `User-Agent` header clears it (`fetch.py` sends
`curl/8.7.1`). If you're writing a new client against this API in any
language and get an inexplicable 403 with that body, this is why.

Rate-limited per user + endpoint path; over-limit returns `429` with a
`Retry-After` header (seconds or an HTTP date, capped at 120 s). `fetch.py`'s `post_json` retries a 429, a 5xx
and a timeout, reset or truncated body (3 retries, backoff 1, 2, 4 s) before it gives up with a `FcaTransientError`.

### Date handling
Where `timeline_date` is accepted: format `YYYY-MM-DD`, omitted defaults
to today, future dates are accepted (this is a timeline/versioning
API — a future date returns the Handbook as it will read once that
date's changes take effect). **Past dates are rejected with `422`**, not
the `400` the spec's own error table implies
(`{"detail":[{"type":"value_error", ..., "msg":"...cannot be
a past date..."}]}`, FastAPI's validation-error shape). A dated lookup
always goes live and is never read from or written to the cache — see
"Cache and dated lookups" below.

### Direct provision lookup — one call, no tree walk
`chapter_id` is not opaque. It's `sourcebook.lower() + chapter_number`,
no separator, letter suffix kept:

| Citation | chapter_id |
|---|---|
| `COBS 4.12A.1` | `cobs4` |
| `PRIN 1.1.1` | `prin1` |
| `SYSC 4.1.1` | `sysc4` |
| `COBS 9A.2.1` | `cobs9a` |

`lookup()` takes one rule citation. A section or chapter citation (`BCOBS 2.3`, `BCOBS 2`) is answered by the gateway (`get`, `validate`, `search`), which returns the rules inside it.

So looking up a single provision never needs `get_all_handbook_tree` —
`citation.derive_chapter_id` derives the id, then one call to
`get_latest_handbook_provisions` gets the whole chapter, filtered
locally for the exact `ProvisionName`. `lookup.lookup()` does exactly
this, cache-first (checks `output/fca/<sourcebook>/<chapter_id>.json`
before hitting the API; on a miss it calls the live API and caches that
chapter), with a tree-walk fallback only if the derived
id turns out wrong (see "Known API quirks" below).

```
.venv/bin/python sources/fca/scripts/lookup.py "COBS 4.12A.1"
```

### Endpoints (in scope: Handbook provisions)
All `POST`, all require auth. Only the two Handbook endpoints are built
here so far — Technical Standards and Glossary follow the same pattern
later.

#### `/get_all_handbook_tree`
Nested Handbook hierarchy (`blocks` → `sourcebook` → `chapter` →
`section`) for a given date. `tree.py`'s only consumer — used for
discovering a sourcebook's chapter list when crawling, never for a
single lookup. A sourcebook node's `contains` field is its short code
(e.g. `"COBS"`) — match on that, not `name` (the full title).

Body: `{"timeline_date": "YYYY-MM-DD"}` (optional). The whole tree is
about 63 sourcebooks and 968 chapters.

#### `/get_latest_handbook_provisions`
Rule/guidance text for one chapter — the workhorse endpoint. Real
example (`chapter_id: "cobs4"`, filtered for `COBS 4.12A.1`):

```json
{
  "Id": 100648,
  "ProvisionName": "COBS 4.12A.1",
  "ProvisionType": "Guidance",
  "ProvisionId": "p42929",
  "Content": "<div class=\"section-content\">...</div>",
  "ProvisionDate": "2024-04-02",
  "SubSectionName": "Purpose",
  "SectionName": "COBS 4.12A Promotion of restricted mass market investments",
  "ChapterName": "COBS 4 Communicating with clients, including financial promotions",
  "SourcebookName": "COBS Conduct of Business Sourcebook",
  "BlockName": "Business Standards",
  "HandbookTreeHierarchy": "Business Standards | COBS Conduct of Business Sourcebook | COBS 4 ...",
  "TimeLine": "2023-02-01",
  "metaData": []
}
```

`chapter_id` required, 1–64 chars, `[a-zA-Z0-9._-]` — enforced by
`crawl._validated()` before it ever reaches a filesystem path (see
"Security" below). `Content` is HTML, not plain text — `query.strip_html`
tag-strips and entity-decodes it for search/validation.

### Error handling
`fetch.py` raises typed exceptions per HTTP status, all subclassing
`FcaApiError`: `FcaAuthError` (401), `FcaInvalidRequest` (400),
`FcaNotFound` (404), `FcaRateLimited` (429, carries `retry_after`),
`FcaServerError` (500/502/503/504); the last two and a connection failure that outlasts the retries are
`FcaTransientError`s (`FcaRateLimited` and `FcaServerError` subclass it), the one type an unattended run catches — and the base `FcaApiError` for anything
else, including a non-JSON 200 response (a malformed/unexpected body
raises this rather than a raw `json.JSONDecodeError` leaking out of the
client). **Catch the specific subclass you actually mean**, not the
base class, when deciding what a failure implies. `lookup.py` catches
only `(FcaNotFound, FcaInvalidRequest)` to decide "try the tree-walk
fallback"; catching the base `FcaApiError` would turn auth, rate-limit
and server errors into a misleading `ProvisionNotFound`. `validate.check_citation()` has
the same discipline one layer up — it treats `ProvisionNotFound` as a
genuine "doesn't exist" answer but lets a real API failure raise rather
than reporting `exists: False` for it.

### Security: chapter_id path validation
`chapter_id` flows into a filesystem path (`output/fca/<sourcebook>/
<chapter_id>.json`). A CLI or library caller can pass an arbitrary
string — `crawl._validated()` rejects anything outside
`[A-Za-z0-9._-]{1,64}` (the API's own documented constraint) before it
ever reaches path construction, closing off `../`-style traversal.
Enforced once, at the one place the risk actually exists (not scattered
checks), and only when a path is actually built — a dated lookup
(`cache=False`) never builds one, so it isn't validated at that layer
either (nothing to protect).

### Cache and dated lookups
`output/fca/<sourcebook>/<chapter_id>.json` is a single **dateless**
cache slot per chapter (today's snapshot), same "regenerable cache,
never hand-edited" rule as `output/uk/*.json`. A `timeline_date` lookup
always fetches live and is passed `cache=False` — it's never read from
the cache (a historical snapshot must never be served as if it were
today's, and vice versa) and never written to it either (a dated
snapshot would silently corrupt the dateless slot for every future
undated lookup of that chapter).

### Full Handbook mirror (playbook)
`crawl.crawl_sourcebook(name)` already scales from "one pilot chapter"
to "every chapter in a sourcebook" — it does one `get_all_handbook_tree`
call to discover the sourcebook's chapters, then `crawl_chapter` for
each, paced 0.5s apart as a rate-limit courtesy. Mirroring the **whole**
Handbook is the same function, run over every sourcebook name from the
tree:

```python
from sources.fca.tree import fetch_tree, _walk
from sources.fca.crawl import crawl_sourcebook

tree = fetch_tree()
sourcebook_names = {n["contains"] for n in _walk(tree["tree"], "sourcebook", lambda n: True)}  # 63 of them
for name in sourcebook_names:
    crawl_sourcebook(name)
```

At 968 total chapters and 0.5s pacing, a full mirror is roughly 8+
minutes of pacing alone, before request time — reasonable for a one-off
overnight run, not something to trigger casually or repeatedly. Run it
only when full-corpus search is wanted.

### Bulk load and refresh
```
.venv/bin/python sources/fca/scripts/bulk.py pull --snapshot ~/fca-snapshot       # resumable; --chapters a,b; --retry-failed
.venv/bin/python sources/fca/scripts/bulk.py load --snapshot ~/fca-snapshot --dry-run
.venv/bin/python sources/fca/scripts/bulk.py load --snapshot ~/fca-snapshot       # rewrites only changed chapters
```
`pull` stores the API's answers (`tree.json`, `glossary.json`, `chapters/<id>.json`, `progress.json`); a dropped
connection or server error is retried with backoff; a chapter that still errors is recorded under `errors`, the pull
carries on, tries it again on the next run and exits non-zero at the end; a chapter the API answers "No provisions
available" for is recorded as `failed` (and skipped until `--retry-failed`). A run is bounded too: after 5 chapters in a row fail (`--max-consecutive-errors`) it stops, lists the chapters it did not attempt and exits non-zero; run `pull` again to resume. Worst case before it trips is about 127 s per failing chapter (3 retries of a 30 s timeout, plus 1+2+4 s of backoff), so about 11 minutes. A snapshot inside the repo is refused. `load` converts to the cache format above: each chapter file keeps the
API's records unchanged and adds `type_code` (R, G, E, D, UK, EU; null for the ~730 untyped, which are loaded),
`content_hash`, plain `text`, `links` (Glossary terms by `term_id`; Handbook cross-references with `target`, or `targets`
when the API's ProvisionId is shared by several provisions; external) and `units`: the sub-paragraphs with stable ids such as
`COBS 4.5.2(1A)`. Provisions are keyed by `ProvisionName` (unique per chapter, checked); `ProvisionId` is not unique.
When the API sends two dated versions of one provision (same name and `ProvisionId`; DISC 2A.2.1 on 2027-01-01), the later
one is kept and the other is named in the count report and in the chapter's `_meta.superseded_versions`. Any other repeated
name, or a version dated after the fetch day, stops the load.
A chapter id with no digit (nine, e.g. `dispintro`) is filed under its sourcebook's folder. Output is one file per
chapter, not per sourcebook, because the gateway's document id is the chapter id.

Refresh = pull a newer snapshot and `load`: it prints added, removed and changed provisions per sourcebook (and Glossary
terms), rewrites only the chapter files that differ, and `--dry-run` writes nothing. A partial snapshot prints a warning
and `--prune` refuses it. `--prune` deletes only a cached chapter the tree no longer lists; one the tree lists but the
snapshot lacks (a 400/404 "no provisions", or an error) is kept and reported as `kept_unconfirmed`. A chapter is also
rewritten when only the resolved `target` of one of its cross-references changed (the target's own chapter was
renamed), not just when its text did. The count report lists snapshot provisions against units loaded per sourcebook with each
difference named; the `slow` test `test_bulk_whole.py` runs it on a real snapshot (`FCA_SNAPSHOT_DIR`).

### Which codes are FCA citations
`sourcebooks.py` holds the Handbook sourcebook codes. The gateway fca adapter
claims a reference in auto-detection only when its code is listed, so `PSD2`
or `FSMA 2000` fall through to the EU and UK adapters. With an explicit
`source="fca"` (and `ingest`) any code resolves, so a new sourcebook is never
unreachable. The list was built from Lex-Ray's sourcebook list (the API key
returned 401 at the time); the refresh command is in the file's docstring.

### Configured mirror scope and sync
`scope.py` is the source of truth for the default crawl scope: each
`SCOPE` entry is `(sourcebook, chapters)`, where `chapters` is a tuple such
as `("4",)` or the literal `"all"`. The default is COBS chapter 4 and all of
CASS. To widen it, edit `SCOPE` and run `sync.py`; or crawl a single chapter
(`scripts/ingest.py <chapter_id>`) or a whole sourcebook
(`crawl.crawl_sourcebook`) without touching the scope.

**What happens to an uncached citation.**

- `lookup.lookup()` / `scripts/lookup.py` and `validate.check_citation()`:
  read the cache, and on a miss fetch the chapter from the live API
  (one call) and cache it. They need a token. A dated lookup always goes
  live and is never cached.
- Gateway `get` and `validate`: read the cache only. An uncached citation
  returns status `not_cached` with the hint `call ingest with ref=<citation>`.
  `ingest` crawls and caches the whole chapter; run the verb again after.
- Gateway `search`: searches cached chapters only, so an uncached chapter
  simply produces no hits.

Preview the configured chapters without reading the cache or calling the
API:

```
.venv/bin/python sources/fca/scripts/sync.py --dry-run
```

Without `--dry-run`, `sync.py` checks each configured chapter's existing
cache first, fetches only misses through `crawl_chapter()`, and reports
`cached`, `fetched`, or `failed` per chapter. For an `"all"` entry it uses
the existing Handbook-tree discovery helper to expand that sourcebook.

## Mapping to the shared schema

n/a as a separate section: the API returns a flat per-chapter provision list that is cached as is, not mapped to the recital/article tree.

## Verification gate

n/a as a separate section: no parser output to verify; `validate` checks agent citations and quotes against the cache and API.

## Documents tested against

n/a as a separate section: chapters are cached on demand under `output/fca/`; the scope is in `scope.py`.

## Known limits and not modelled

### Known API quirks (not in the official docs)
- **Unknown `chapter_id` returns `400`, not `404`.** The docs' own error
  table lists `400` as "invalid chapter format or past timeline_date"
  and `401`/`429`/`500` separately — a syntactically valid but
  non-existent chapter_id (e.g. `cobs99`) also comes back `400`
  (`{"detail":"Invalid chapter_id 'cobs99'. ..."}`), not `404`.
  `lookup.lookup()` treats `FcaNotFound` (404) and `FcaInvalidRequest`
  (400) as "the chapter_id itself was wrong, try the tree-walk
  fallback" — and *only* those two, not the base `FcaApiError`, so an
  auth/rate-limit/server error from the same call correctly propagates
  instead of being reinterpreted as a misleading "not found" (see
  "Error handling" below).
- **Past `timeline_date` returns `422`, not `400`.** See "Date handling"
  above.
- **`get_latest_glossary`'s `filter_by` param 500s regardless of
  value.** Omit it; the endpoint returns the full glossary without it.
  The bulk loader omits it.

### Common errors
`400` invalid format / unknown chapter_id · `401` missing/invalid token
· `404` no data for the date (tree/provisions endpoints only) · `422`
past `timeline_date` · `429` rate limit · `500` server error · `503`
database unavailable (`get_all_handbook_tree` only, per spec).

## Licence

The API is used under the FCA's token terms (a free key, never committed).

## Tests

To un-skip tests, set `FCA_HANDBOOK_API_TOKEN` in `.env`, then run `sources/fca/scripts/ingest.py cobs4` (or any chapter id) or `sources/fca/scripts/sync.py` for the default scope.

n/a as a separate section: see `sources/fca/tests/`; live tests are `-m fca_network`.

## Adding a document

### Agent skill
`.claude/skills/fca-handbook-query/SKILL.md` (repo root, where Claude Code
discovers skills)
teaches an agent how to use this module: citation lookup, search,
validation, and when to reach for each.

## Files

- `fetch.py` — HTTP client (auth, Cloudflare UA fix, 429 retry/backoff, typed errors)
- `citation.py` — citation → chapter_id derivation (pure, no I/O): `COBS 4.1.1`, `DISP App 5.1`, `APER Sch 2`, `DISP TP 1`, `SECN 11 Annex 1`
- `chapters.py` — `locate`: confirms the derived chapter against the cache and finds the one that holds a citation no rule derives (`MAR 5-A.1.1` is in `mar5a2`, `EMPS Ann 1` in `emps2`)
- `tree.py` — full-tree fetch + sourcebook chapter discovery (crawl-only, never a single lookup)
- `crawl.py` — fetch+cache one chapter or a whole sourcebook, chapter_id path validation
- `scope.py` — configured sourcebooks and chapters to mirror
- `lookup.py` — one-call cache-first citation lookup
- `query.py` — FTS5 search over cached chapters
- `validate.py` — existence + quote-match check for agent-produced citations
- `units.py`, `glossary.py`, `bulk.py` — HTML to sub-paragraph units and links; Glossary entries; snapshot pull, convert, delta
- `scripts/ingest.py`, `scripts/lookup.py`, `scripts/sync.py`, `scripts/bulk.py` — CLI entry points
- `tests/` — unit, real-fixture and regression tests

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
