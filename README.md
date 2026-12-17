# lex-parser

lex-parser is Python code that turns legislation and regulatory
guidance into structured JSON, broken down to the level you would cite
(article, paragraph, point; UK regulation or section; guidance
paragraph). It covers EU legislation, UK legislation, the FCA Handbook,
Swedish law, and guidance from the EBA, ESMA, the FCA and JMLSG. All of
them land in one shared JSON shape, and one command-line interface (the
gateway) and one MCP server query across all of them.

You run it from the command line on your own machine. It has no app or
web interface, and it contains no law apart from small samples used for
testing.

## Why

Legislation and guidance are published as long narrative documents in
HTML, XML or PDF, and no two publishers structure them the same way. An
AI agent reading them directly has to hold whole documents in its
context and find the right provision itself, which is slow, uses a lot
of tokens and is easy to get wrong: a missed sub-paragraph, a misread
cross-reference, a citation from memory that doesn't exist.

lex-parser does that work once, ahead of time, and checks it:

- **Structured, citation-level data.** Every provision is its own JSON
  record with a stable id and the label you would cite (`Article
  5(1)(a)`, `regulation 5(1)(a)`, `section 21(2)`). An agent asks for
  the provision it needs instead of reading the whole document.
- **One shape for every source.** EU, UK, FCA, Swedish law and
  guidance all come back the same way, so one set of code or one agent
  prompt works across all of them.
- **Search across everything.** Full-text `search` across every
  source you have ingested at once, `define` for exact glossary
  lookups, with defined terms tagged where they are used.
- **Citation and quote checking.** `validate` confirms a citation exists
  and a quote really appears in it before an agent states it as fact,
  which catches invented or misremembered provisions.
- **Checked against the published text.** Each parse is checked for
  invented and dropped content, and for counts against the source's own
  totals where it declares them (see "How it's checked").
- **Provenance.** UK output records its source URL and dates.
  Guidance output records where and when the PDF was fetched, its
  checksum and its publisher's licence. Swedish output carries an
  authority block stating it is a non-official source.
- **Local and agent-ready.** It all runs on your machine against your
  own copies, from the command line or as an MCP server any agent can
  call.

## How it works

You get the legal text you need, run it through the parser to turn it
into structured JSON, and then query that JSON from the command line or
from an AI agent over MCP. Each parse is checked against the published
text before it is written.

How you get the text depends on the source:

- **EU legislation:** run `ingest` with a reference, such as
  `"Regulation (EU) 2023/1114"`, a CELEX number or a EUR-Lex URL. It
  fetches the text from [EUR-Lex](https://eur-lex.europa.eu/) using a
  real browser (Playwright), because EUR-Lex blocks plain scripted
  requests.
- **UK legislation:** run `ingest` with a legislation.gov.uk reference
  or URL, such as `uksi/2017/752`. It fetches the XML from
  [legislation.gov.uk](https://www.legislation.gov.uk/).
- **FCA Handbook:** you need your own free API key; none is included.
  Register and sign in at
  [handbook.fca.org.uk/handbook-api](https://handbook.fca.org.uk/handbook-api),
  create a token under "Manage Token", and put it in `.env` as
  `FCA_HANDBOOK_API_TOKEN`. Then run the fetch command for the chapters
  you need (see [`sources/fca/README.md`](sources/fca/README.md)).
- **EBA, ESMA and FCA guidance:** run the guidance ingest command with
  the document's reference, such as `EBA/GL/2022/15`. It fetches the
  PDF from the publisher. Only the documents listed in each source's
  README work, because each one has its own hand-built parsing scheme;
  adding a new document means writing one.
- **JMLSG guidance:** download the PDFs yourself in a browser (the
  JMLSG site blocks scripted downloads) and place them as described in
  [`sources/jmlsg/README.md`](sources/jmlsg/README.md).
- **Swedish law:** run the two download commands in
  [`sources/se/README.md`](sources/se/README.md) to mirror the
  [lagen.nu](https://lagen.nu/) corpus, then convert it.

Whatever you download stays under its publisher's terms. FCA and JMLSG
guidance in particular may not be redistributed (see "Licence of the
data" below).

[`ONBOARDING.md`](ONBOARDING.md) sets out every step in order, starting
with the dependencies and how to install them. If you use an AI coding
agent such as Claude Code or Codex, you can point it at that file and
ask it to do the steps for you, for example "follow ONBOARDING.md, then
get and parse MiCA and the UK Money Laundering Regulations".

**Languages.** EU legislation and EBA and ESMA guidance are fetched in
English only. UK, FCA and JMLSG material is published only in English.
Swedish law is in Swedish and is not translated.

## Install

Full prerequisites, including Homebrew on macOS: [`ONBOARDING.md`](ONBOARDING.md).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium    # needed to fetch EU legislation
```

Poppler (`pdftotext`, `pdftohtml`) is needed to read guidance PDFs:
`sudo apt-get install poppler-utils` on Debian or Ubuntu, `brew install
poppler` on macOS. The FCA guidance tests need poppler 26 or later
(older releases read some FCA pages differently); Ubuntu's package may
be too old, in which case install it from conda-forge.

For the FCA Handbook, copy `.env.example` to `.env` and set
`FCA_HANDBOOK_API_TOKEN`.

## Gateway: one interface over everything

The gateway takes a reference, works out which source it belongs to,
and answers from whatever you have already ingested.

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
`document`/`result`/`error`/`hint`) and exits `0` on `status:
"ok"`, `2` on `"partial"` (hits found, some documents unread) and `1` on
everything else. Full verb-by-verb reference, the envelope contract, and the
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

## Per-source commands

The gateway's `ingest` calls these; they also work on their own.

```bash
.venv/bin/python scripts/ingest_cli.py "Regulation (EU) 2023/1114"                  # EU
.venv/bin/python scripts/ingest_uk_cli.py https://www.legislation.gov.uk/uksi/2017/752  # UK
.venv/bin/python sources/fca/scripts/lookup.py "COBS 4.12A.1"                       # FCA Handbook
.venv/bin/python scripts/ingest_guidance.py "EBA/GL/2022/15"                         # guidance, with a check report
```

Each writes structured JSON to `output/` and prints the path.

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

With an API key you can fetch any chapter or sourcebook of the FCA
Handbook (`sources/fca/scripts/ingest.py <chapter>`, such as `cobs4`).
Running `sources/fca/scripts/sync.py` with no arguments fetches a small
starter set, COBS 4 and CASS, which you can change in
`sources/fca/scope.py`. See [`sources/fca/README.md`](sources/fca/README.md).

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

## Older query entry points

The gateway is the recommended way to query; these still work.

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

New law is the most useful contribution: more EU or UK documents, more
regulator guidance, or a new jurisdiction. See
[`CONTRIBUTING.md`](CONTRIBUTING.md) for how to add each, and the rules
on what may be committed. Bug reports are welcome too; include the
citation, URL or document that broke.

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

## Disclaimer

lex-parser is software, not legal advice. Nothing it produces is legal
advice or should be relied on as such. Its output is machine-derived
from published texts and may be incomplete, out of date or wrong, and
the checks described above do not guarantee otherwise. You use it
entirely at your own risk. Always confirm anything that matters against
the authentic text from its publisher, and take professional advice
where you need it. The code is provided "as is", without warranty of
any kind, and the authors accept no liability for any loss arising from
its use; see [LICENSE.md](LICENSE.md).
