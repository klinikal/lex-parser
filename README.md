# lex-parser

Five source families behind one gateway: EU legislation (EUR-Lex), UK
legislation (legislation.gov.uk), the FCA Handbook (FCA's own API),
Swedish law (a mirrored third-party corpus), and regulator guidance
(EBA, ESMA, FCA and JMLSG, read from PDFs you fetch yourself) — plus an
MCP server so an agent can query all of them without shelling out to
the CLI.

- **EU and UK legislation → structured JSON.** Point it at an EU
  regulation (from [EUR-Lex](https://eur-lex.europa.eu/)) or a UK
  statutory instrument or Act (from
  [legislation.gov.uk](https://www.legislation.gov.uk/)), and get back
  clean, citation-accurate JSON — broken down to
  article/paragraph/lettered-sub-point (or UK regulation/section)
  level, not one big text blob. Both jurisdictions land in the same
  shared shape.
- **The FCA Handbook, via the FCA's own API.** A client for the
  Handbook API: look up a rule by citation (e.g. "COBS 4.12A.1"),
  search the chapters you have cached, or verify a citation or quote
  before treating it as fact. Get an API key, put it in `.env`, and you
  can look up and cache any part of the Handbook (see
  [`sources/fca/README.md`](sources/fca/README.md)). FCA guidance PDFs
  (FG/PS/CP) are a separate source, listed below.
- **Swedish law, via a mirrored third-party corpus.** Sweden publishes
  no machine-readable structure, so `sources/se/` mirrors and
  cross-checks a corpus built by [lagen.nu](https://lagen.nu/) — see
  the Sweden section below before relying on it.
- **Regulator guidance, from PDFs.** EBA and ESMA guidelines and
  opinions, FCA non-Handbook guidance (FG/PS/CP) and JMLSG guidance
  are parsed into the same shape, with each unit checked against the
  PDF's own text. The FCA and JMLSG PDFs are not included, because
  their publishers' terms do not allow redistribution: you fetch them
  yourself. See [`sources/eba/README.md`](sources/eba/README.md),
  [`sources/esma/README.md`](sources/esma/README.md),
  [`sources/fca_guidance/README.md`](sources/fca_guidance/README.md)
  and [`sources/jmlsg/README.md`](sources/jmlsg/README.md).

Full corpora aren't committed; small test fixtures are
(`output/` and `source_documents/` are gitignored, deliberately — see
"Sources and acknowledgements" below). You fetch or mirror the legal
text yourself.

Why this exists: legislation and regulator rules are published as
messy HTML/XML/PDF that no two sources structure the same way. This
project does the (surprisingly hard) work of turning that into
something an agent, a script, or a lawyer's tooling can actually
query, with each parse checked against the real published text.

## Gateway: one interface over everything

One reference in, one citation out, one place to look — no matter
which of the five source families actually answers.

```bash
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114"      # source auto-detected
.venv/bin/python -m gateway.cli search safeguarding custody --limit 10
.venv/bin/python -m gateway.cli sources
```

One worked example per verb:

```bash
.venv/bin/python -m gateway.cli get "uksi/2017/752"                        # cache-only read; not_cached hands back the ingest call to fix it
.venv/bin/python -m gateway.cli search client clients --limit 20           # full-text, across every source at once
.venv/bin/python -m gateway.cli define crypto-asset                        # exact glossary lookup, canonical term or alias
.venv/bin/python -m gateway.cli validate "COBS 4.12A.1" --quote "risk warning"  # citation + quote check before you assert it as fact
.venv/bin/python -m gateway.cli ingest "Regulation (EU) 2019/2088"         # fetch, parse, cache — the only verb with side effects
```

Every call prints one JSON envelope (`status`/`source`/`provisions`/
`document`/`result`/`error`/`hint`) and exits `0` only on `status:
"ok"`. Full verb-by-verb reference, the envelope contract, and the
current source capability table: [`gateway/README.md`](gateway/README.md).

This is the recommended way in. The per-source entry points
below (`scripts/ingest_cli.py`, `scripts/ingest_uk_cli.py`,
`sources/fca/scripts/lookup.py`, `common/query.py`) also work; the
gateway is built on top of them.

## Use it from an agent (MCP)

The same five verbs are also exposed over MCP stdio, so an agent can
query the corpus without shelling out to the CLI. Read-only tools
(`get`, `search`, `define`, `validate`) are always registered;
`ingest` — the only verb with side effects — is registered only when
`LEX_MCP_ALLOW_INGEST=1` is set.

```bash
claude mcp add --transport stdio --scope project lex -- /ABSOLUTE/PATH/TO/.venv/bin/python -m gateway.mcp
```

Or run the server directly:

```bash
.venv/bin/python -m gateway.mcp
```

Full setup (Claude Code `.mcp.json`, Codex `config.toml`, env vars to
expose `ingest`): [`gateway/README.md`](gateway/README.md#mcp).

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Poppler (`pdftotext`, `pdftohtml`) is needed to read the FCA and JMLSG
guidance PDFs: `sudo apt-get install poppler-utils` on Debian or Ubuntu,
`brew install poppler` on macOS. The FCA guidance tests need poppler 26 or
later (older releases read some FCA pages differently); Ubuntu's package
may be too old, in which case install it from conda-forge.

**EU legislation** (needs a real browser, driven by Playwright, to clear EUR-Lex's bot check):

```bash
.venv/bin/playwright install chromium
.venv/bin/python scripts/ingest_cli.py "Regulation (EU) 2023/1114"   # MiCA — or any CELEX number / EUR-Lex URL
```

**UK legislation** (no browser needed):

```bash
.venv/bin/python scripts/ingest_uk_cli.py https://www.legislation.gov.uk/uksi/2017/752
```

Both write structured JSON to `output/` and print the path.

**FCA Handbook** (needs `FCA_HANDBOOK_API_TOKEN` in `.env` — copy
`.env.example`, get a token from
[handbook.fca.org.uk/handbook-api](https://handbook.fca.org.uk/handbook-api)):

```bash
.venv/bin/python sources/fca/scripts/lookup.py "COBS 4.12A.1"
```

## What you get

A parsed EU regulation looks like this (trimmed):

```json
{
  "articles": [
    {
      "number": 3, "title": "Definitions",
      "paragraphs": [{
        "text": "For the purposes of this Regulation...",
        "points": [{"key": "5", "text": "'crypto-asset' means...", "id": "003.001.point_5"}]
      }]
    }
  ],
  "definitions": [{"term": "crypto-asset", "text": "'crypto-asset' means...", "citation_id": "003.001.point_5"}]
}
```

Every id is a stable citation string, synthesized from the *printed*
letter/number — it matches how you'd actually cite the provision, not
an arbitrary position in the document.

An FCA Handbook lookup returns the real provision, with its full
hierarchy (sourcebook → chapter → section) and text — see
[`sources/fca/README.md`](sources/fca/README.md) for the shape.

## How it's checked

EU and UK fixtures are checked against committed expected JSON, diffed
against live parser output on real fetched text.
UK output additionally runs through `common/invariants.py`'s
`check_uk_document`: provision counts reconcile against the source's
own declared totals, and every provision's text is checked for both
invented and silently dropped content. Sweden has no such declared
count to check against, so `check_se_document` instead verifies
containment — every text-bearing node in the source corpus must appear
in what the gateway actually serves — plus a separate PDF cross-check
against the regulator's own published text. Upstream freshness is
checked separately via `scripts/check_freshness.py`. A clean run of
any of these proves no invention and no silent drop within what the
check knows how to look for — it does not prove exact byte-for-byte
match to the authentic published text.

## Validation targets

EU: MiCA, DORA, GDPR and PSD2, plus the MiCA secondary legislation.
UK: the Payment Services Regulations 2017, Electronic Money Regulations
2011 and Money Laundering Regulations 2017, with Acts such as
`ukpga/2000/8` also supported. Each is checked against the published
text. That is evidence the approach generalises, not proof it handles
every document; see [`docs/architecture.md`](docs/architecture.md) for
known limitations and what is out of scope.

The default FCA Handbook crawl scope is COBS 4 and all of CASS. Widen
it in `sources/fca/scope.py`, or crawl any other chapter or sourcebook;
see [`sources/fca/README.md`](sources/fca/README.md).

## Sweden (third-party corpus)

Sweden is the one jurisdiction here that publishes **no** machine-readable
structure: statutes come as an untagged text blob, and Finansinspektionen's
FFFS regulations are PDF only. Rather than write a bespoke parser,
`sources/se/` consumes a locally mirrored copy of the structured corpus
published by **[lagen.nu](https://lagen.nu/)** (built on the open-source
[`ferenda`](https://github.com/staffanm/ferenda) engine, BSD-2) — and then
cross-checks it against the regulator's own PDFs.

**This is a third-party, non-official, machine-derived source.** lagen.nu
states plainly that its reformatter can introduce errors, and its text is not
the authentic statute. The corpus is mirrored rather than called, so there is
no runtime dependency on it, and every provision used is checked back against
the published PDF (a spot-check of 1,272 provisions across six
financial-services FFFS found one table-flattening artifact).

Everything in this source is **in Swedish**. FI's English translations are
partial, roughly a year behind, and state on page 1 that they are "not itself
a legal document"; the AML Act has no official English version at all. Nothing
here machine-translates — the Swedish text is the law.

Sweden is wired into the gateway alongside the other sources
(`gateway.cli get "1 kap. 1 § lag (2017:630)"`). About 99% of statutes and all
FFFS map cleanly; parallel-language treaty text is refused rather than
flattened. One behaviour to know before relying on it: a provision awaiting
amendment is returned **twice**, once per date, because consolidated Swedish
text prints it that way — check `in_force_from`/`ceases` before quoting
anything as current. Read [`sources/se/README.md`](sources/se/README.md) in
full first.

**Optional: query Swedish law directly from an agent.** lagen.nu also runs a
public MCP server, which is independent of this repo and needs nothing here:

```bash
claude mcp add --transport http lagen-nu https://lagen.nu/mcp
```

Read-only, no key, no registration. The same third-party caveats apply — it is
a research aid, not an authority.

## Older per-source entry points

The gateway above is the recommended path in; these still work.

```bash
.venv/bin/python -m common.query define crypto-asset                 # exact glossary lookup
.venv/bin/python -m common.query usages consent --regulation gdpr    # every citation using a defined term
.venv/bin/python -m common.query search "safeguarding" "custody"     # full-text search
```

For the FCA Handbook, see [`sources/fca/README.md`](sources/fca/README.md)
for the equivalent lookup/search/validate tools.

## Tests

```bash
.venv/bin/python -m pytest tests/ sources/ common/ -n auto -m "not network and not fca_network"
```

`-n auto` (pytest-xdist) runs one worker per core and gives the same
test ids and outcomes as a serial run. To test a single
source, run just that source's tests: `.venv/bin/python -m pytest sources/<name>/ -n auto`.

Tests run against real fetched text; a test needing a document you
haven't fetched skips cleanly. See
[`docs/architecture.md`](docs/architecture.md) for what to fetch first.
The `-m` flag deselects the handful of tests that hit a real network
API (legislation.gov.uk, FCA Handbook) rather than a local fixture —
drop it deliberately, not by default, if you want those to run too (the
FCA ones need `FCA_HANDBOOK_API_TOKEN` set).

### Fetch these to un-skip tests

A test that needs a document you haven't fetched skips rather than
fails. To run the whole suite, fetch:

- **EU texts** (MiCA, DORA, GDPR, PSD2 and the MiCA Level 2 acts): run
  `scripts/ingest_cli.py` for each (Playwright needed), then
  `scripts/regen_eu_outputs.py`.
- **UK instruments** (the three validated SIs plus the Acts the tests
  use, for example `ukpga/2006/46` and `ukpga/2018/12`): run
  `scripts/ingest_uk_cli.py <ref>`, then `scripts/regen_uk_outputs.py`.
- **FCA Handbook** (any chapter): set `FCA_HANDBOOK_API_TOKEN` in `.env`,
  then run `sources/fca/scripts/ingest.py cobs4` (or any other chapter id),
  or `sources/fca/scripts/sync.py` for the default scope.
- **Sweden**: the lagen.nu mirror (two `curl` commands in
  [`sources/se/README.md`](sources/se/README.md)), then
  `python -m sources.se.scripts.convert`.
- **FCA guidance PDFs**: place them in
  `sources/fca_guidance/tests/fixtures/`, following the URL and sha256
  list in the README there.
- **JMLSG PDFs**: place them in `sources/jmlsg/tests/fixtures/`,
  following the list in the README there.
- Tests that read PDFs also skip if `pdftotext` is missing (see Quick
  start).

`batch_end`-marked tests are also deselected by default: the nested
full-suite run in `tests/test_skip_budget.py` re-runs everything, so run
it once at the end of a batch of changes, not on every run:

```bash
.venv/bin/python -m pytest tests/test_skip_budget.py -m batch_end
```

Committed merge-conflict markers are caught by
`scripts/check_conflict_markers.py`. Enable the tracked pre-push hook once
per clone: `git config core.hooksPath .githooks`.

## Sources and acknowledgements

The legal text this project structures comes from the bodies that
publish it, and — for Sweden — from a third party who had already done
the hard part. Named here because provenance matters more than usual
when the output is law.

**Primary publishers.** [EUR-Lex](https://eur-lex.europa.eu/) (EU
legislation, ELI HTML and the Official Journal PDFs used as
ground truth), [legislation.gov.uk](https://www.legislation.gov.uk/)
(UK legislation, CLML XML) under the Open Government Licence, and the
[FCA Handbook API](https://api.handbook.fca.org.uk) (FCA rules, which
needs your own free API key). Guidance comes from the [EBA](https://www.eba.europa.eu/), [ESMA](https://www.esma.europa.eu/), the FCA and JMLSG, each under its own terms (see "Licence of the data").

**Sweden — [lagen.nu](https://lagen.nu/), with thanks.** Sweden
publishes no machine-readable structure at all: statutes arrive as an
untagged text blob and Finansinspektionen's FFFS regulations as PDF
only. lagen.nu — a non-profit legal-information service running since
2004, built on Staffan Malmgren's open-source
[`ferenda`](https://github.com/staffanm/ferenda) engine (BSD-2) — has
already derived provision-level structure from both, including parsing
FI's PDFs, and publishes the whole corpus openly with no key or
registration. `sources/se/` maps that corpus into this repo's schema
rather than writing a bespoke parser, and cross-checks it against the
regulator's own PDFs. The underlying text originates from
Regeringskansliet's consolidated database; Swedish open legislative
data is sourced from [Sveriges riksdag](https://data.riksdagen.se/).

Under Swedish law, state legal text and agency decisions carry no
copyright and reuse is explicitly encouraged. lagen.nu's own
volunteer-written editorial commentary is *not* used here — only
primary text.

**lagen.nu is not an official source**, and this repo does not treat it
as one: its text is consolidated but not authentic, its structure is
machine-derived by a parser its maintainers say can introduce errors,
and every Swedish document emitted carries an `authority` block saying
exactly that. It is mirrored locally rather than called at runtime, and
verified against source PDFs rather than trusted. See
[`sources/se/README.md`](sources/se/README.md) for the full account.

**None of these bodies endorse this project.** For anything that
matters legally, go to the authentic text — the Official Journal, the
printed SFS, or the publisher's own site.

**Licence of the data.** The MIT licence covers the code only. The
legal text and guidance this code reads keeps its publisher's terms:
legislation.gov.uk material is under the Open Government Licence,
EUR-Lex texts under the EU's reuse policy, EBA guidelines under the
EBA's legal notice and ESMA documents under ESMA's (the ESMA
disclaimer travels with every ESMA output). FCA and JMLSG documents are
under their own terms and are not included. You are responsible for
complying with the terms of whatever you fetch.

## Contributing

Found a regulation, article, or FCA citation this doesn't handle
correctly? A PR is the most useful thing you can send, ideally with
the specific source HTML/citation that broke it, or a failing test.

CI runs on every push and pull request. It runs the test suite and the
skip-budget check, and also checks that `AGENTS.md` is up to date with
`CLAUDE.md` (`python3 scripts/gen-agents.py --check`) and that
`.agents/skills/` mirrors `.claude/skills/`
(`python3 scripts/mirror-skills.py --check`). If you change either
source file, regenerate the copy and commit both.

## More detail

- [`docs/architecture.md`](docs/architecture.md) — how the EU/UK
  parsers (and the Swedish mapper) actually work (schema-first walking, defined-term tagging,
  the verification methodology), directory/env var configuration, and
  the `ingest()` API contract for calling this from another process.
- [`sources/fca/README.md`](sources/fca/README.md) — full FCA Handbook
  API reference: endpoints, known API quirks, error handling, and the
  full-Handbook-mirror playbook.
- [`sources/eba/README.md`](sources/eba/README.md),
  [`sources/esma/README.md`](sources/esma/README.md),
  [`sources/fca_guidance/README.md`](sources/fca_guidance/README.md),
  [`sources/jmlsg/README.md`](sources/jmlsg/README.md) — the guidance
  sources: which documents are ingested, how each PDF is read and
  checked, and the publisher's terms.
- [`sources/se/README.md`](sources/se/README.md) — the Swedish corpus:
  why it is mirrored rather than parsed, the third-party/authority
  caveats in full, the PDF cross-check and what a clean run does and
  does not prove.
