# lex-parser

lex-parser turns legislation and regulator guidance into structured JSON, broken down to the level you would cite (article, paragraph, point; regulation or section; guidance paragraph), and answers questions about it from one command-line gateway or one MCP server. It is built for financial regulation: anti-money laundering, crypto-assets and financial services. You run it on your own machine; it has no web interface and contains no law apart from small test samples.

## Sources

| Jurisdiction | What | Format read |
|---|---|---|
| European Union | Legislation (MiCA, DORA, GDPR, PSD2 and secondary acts); EBA and ESMA guidance | EUR-Lex HTML; guidance PDF |
| United Kingdom | Legislation; FCA Handbook; FCA and JMLSG guidance | CLML XML; Handbook API; PDF |
| Sweden | Statutes and Finansinspektionen's FFFS, in Swedish | lagen.nu corpus (third party), checked against PDFs |
| Netherlands | Wft, Wwft and related instruments, in Dutch | BWB XML |
| Ireland | Acts and statutory instruments | eISB XML and HTML, LRC revised Acts |
| Canada | Federal Acts and regulations, English | Justice Canada LIMS XML |
| Australia | Commonwealth Acts and instruments, including APRA standards and AUSTRAC rules | Word compilations |

Authority, fetch route, gate, verbs, status and licence for each source: [`docs/sources.md`](docs/sources.md) (generated). Each source's own README (`sources/<name>/README.md`) opens with "Read this first", the things a caller gets wrong without it.

## Why

Legislation and guidance are published as long documents in HTML, XML or PDF, and no two publishers structure them the same way. An agent reading them whole is slow, expensive and error-prone: a missed sub-paragraph, a misread cross-reference, a citation that does not exist. lex-parser does that work once, and checks it:

- **Citation-level records** with a stable id and the label you would cite (`Article 5(1)(a)`, `regulation 5(1)(a)`, `section 21(2)`).
- **One shape for every source**, so one prompt or one piece of code works across them.
- **Search, glossary and validation.** `search` spans everything you have ingested, `define` gives glossary lookups where a source has one (exact match first, then stated variant, short-form and typo matches), `validate` confirms a citation exists and a quote really appears in it.
- **Checked against the published text.** Each parse runs mechanical checks for invented and dropped content before it is written. A clean run is evidence, not proof of a byte-for-byte match; each source README says what its check cannot see.
- **Provenance.** Output records its source, dates, checksums and licence, and says plainly when a source is not official.

## Install

Full prerequisites: [`ONBOARDING.md`](ONBOARDING.md). In short:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium    # only to fetch EU legislation
```

Reading guidance PDFs needs poppler (`apt-get install poppler-utils`, or `brew install poppler`). The FCA Handbook needs your own free API key in `.env` as `FCA_HANDBOOK_API_TOKEN` (copy `.env.example`). The legal text you fetch stays under its publisher's terms; FCA and JMLSG guidance may not be redistributed.

## The gateway

One interface over every source: give it a reference and it finds the source and answers from what you have ingested.

```bash
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114"
.venv/bin/python -m gateway.cli search safeguarding custody --limit 10
.venv/bin/python -m gateway.cli search "data transfer" --document gdpr    # also --jurisdiction uk, --issuer jmlsg, --layer rules; --jurisdiction all is the default said out loud
.venv/bin/python -m gateway.cli define crypto-asset
.venv/bin/python -m gateway.cli validate "COBS 4.12A.1" --quote "risk warning"
.venv/bin/python -m gateway.cli ingest "uksi/2017/752"     # fetch, parse, check, cache: the only verb with side effects
.venv/bin/python -m gateway.cli sources
# Over MCP, search needs a jurisdiction ("uk", ["uk","eu"] or "all") unless a document is given; layer, issuer and document are optional.
# FCA Handbook rules, guidance and evidential provisions all come back, each labelled in provision_type.
# Every search also counts the whole matched set in result.total and result.facets (layer, jurisdiction, issuer, the ten documents with most hits),
# e.g. "layer": {"guidance": 292, "rules": 191, "legislation": 55}; result.capped says an internal cap cut the count.
# Each hit also has heading (its own heading or null) and within (divisions, outermost first, e.g. ["Part 4", "Chapter 1"]);
# result.not_searched names what is in scope but not held (FCA Handbook chapters not cached): no hit is not proof no rule exists.
.venv/bin/python -m gateway.cli search "COBS 4.12A.1" --mode auto      # a citation is answered as one (the provision and what sits beneath it)
.venv/bin/python -m gateway.cli search "money client" --mode auto      # else the exact phrase, else every word in any order, else the prefix match, else it forgives (typos, a ranked looser match)
# result.answered_by names the leg (citation, phrase, all_words, prefix), result.legs lists each {name, ran, matched}, each hit has match_kind.
# A query made only of common words (the, and, of, to, a, in, or, for, is, with: the list is gateway/common_words.py) is not run:
.venv/bin/python -m gateway.cli search "the"                           # status not_run: add a distinctive word, or quote an exact phrase of two or more words
.venv/bin/python -m gateway.cli search "duty of care"                  # searched exactly: "care" is distinctive, so "of" counts
.venv/bin/python -m gateway.cli search '"shall not"'                   # a quoted phrase of two or more words is always searched as written
```

Every call prints one JSON envelope (`status`, `source`, `provisions`, `document`, `result`, `error`, `hint`) and exits `0` on `ok`, `2` on `partial`, `1` otherwise. Always read `label` for the citation, and read each source's warnings: a Swedish provision awaiting amendment appears twice, Canadian and Dutch units carry a repealed or not-yet-in-force `status`, Irish statutory instruments are as made, not consolidated. Full reference: [`gateway/README.md`](gateway/README.md).

Read verbs answer from a SQLite index of your parsed output (`output/.index/lex.sqlite`), so a call takes milliseconds. It is built on first use (about 12 seconds for 279,000 provisions), follows `ingest` and the regen scripts, and can be deleted at any time; `gateway.cli reindex` rebuilds it on demand.

## Use it from an agent

The same verbs run over MCP stdio. Read-only tools are always on; `ingest` only with `LEX_MCP_ALLOW_INGEST=1`.

```bash
claude mcp add --transport stdio --scope project lex -- /ABSOLUTE/PATH/TO/.venv/bin/python -m gateway.mcp
```

Setup for Claude Code and Codex: [`gateway/README.md`](gateway/README.md#mcp). Agents working in this repo read [`CLAUDE.md`](CLAUDE.md) (mirrored to `AGENTS.md`), which carries the rules and the per-source caller traps, and the skills under `.claude/skills/`.

## Adding and checking documents

Each source has its own ingest command (listed in [`docs/sources.md`](docs/sources.md)); the gateway's `ingest` calls them. Guidance PDFs go through `scripts/ingest_guidance.py <ref>`. Output goes to `output/`, which is regenerable working data and never committed.

```bash
.venv/bin/python -m pytest tests/ sources/ common/ -n auto           # per-change suite
.venv/bin/python -m pytest tests/ sources/ common/ -n auto -m documents   # whole-document checks; run when adding a document
```

Tests use real fetched text; a test needing a document you have not fetched skips cleanly, and each source README's Tests section says what to fetch. The pre-push hook is optional and off by default in every clone, worktree included; to catch a bad push before it is published, run `git config core.hooksPath .githooks` once per clone. CI runs the same publish and conflict-marker checks on every pull request and every pushed branch; it runs after the push, so it detects and fails but cannot prevent (the hook does). The local skip-budget run omits `tests/test_skip_budget.py`, so its counts differ slightly from CI. To reproduce CI's skip-budget check locally: `.venv/bin/python scripts/check_skip_budget.py` (runs the suite), or `--from <saved pytest output>`.

## More detail

- [`docs/sources.md`](docs/sources.md): one row per source, generated.
- [`docs/source-template.md`](docs/source-template.md): the README template for a new source.
- [`docs/architecture.md`](docs/architecture.md): how the parsers work and how they are checked.
- [`common/README.md`](common/README.md): the shared code.
- [`docs/acknowledgements.md`](docs/acknowledgements.md): publishers, lagen.nu and data licences.
- [`CONTRIBUTING.md`](CONTRIBUTING.md): how to add a document or a jurisdiction, and what may be committed.

## Disclaimer

lex-parser is software, not legal advice. Its output is machine-derived from published texts and may be incomplete, out of date or wrong, and the checks described above do not guarantee otherwise. Always confirm anything that matters against the authentic text from its publisher, and take professional advice where you need it. The MIT licence covers the code only; the data keeps its publisher's terms and you are responsible for complying with them. None of the publishers endorse this project. The code is provided "as is", without warranty; see [LICENSE.md](LICENSE.md).

Each source has been tested against the laws listed in its README, not against every law. Laws are drafted differently, and older ones (from the 1950s to the 1980s, say) or ones in an unusual format may parse strangely. Have your agent run the checks and tests on any law you rely on, and if you find a bug or oddity with a particular law, please open a GitHub issue so the code can be fixed.
