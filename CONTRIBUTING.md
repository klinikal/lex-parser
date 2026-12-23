# Contributing

Contributions are welcome, especially new law: more EU or UK documents,
more regulator guidance, or a new jurisdiction. Bug reports with the
reference that broke (a citation, a URL, a document id) are just as
useful.

Read [`CLAUDE.md`](CLAUDE.md) first. It is the full contract for how the
code is organised and checked, and it is written for people and AI
agents alike. If you use an AI coding agent, point it at `CLAUDE.md`
and at the skill for the kind of change you are making (listed below).

## Ground rules

- **Read [`docs/engineering-rules.md`](docs/engineering-rules.md) before
  writing code.** It lists the rules for parsers, gates, served text,
  errors and tests, each with the bug that led to it.
- **Never commit source documents or output you may not redistribute.**
  `source_documents/` and `output/` are gitignored for this reason. FCA
  and JMLSG guidance PDFs, and any text taken from them, must not be
  committed. If a test needs one, it skips when the file is missing (see
  how `sources/jmlsg/tests/` does it).
- **The publish check enforces this.** CI runs `scripts/check_publishable.py`
  over every commit of every pull request, and a second small workflow
  runs it on every pushed branch. Both run after the push, so they detect
  and fail but cannot prevent; the pre-push hook is the preventive control.
  Known limits: a secret split across lines or built from concatenated
  strings, an encoded (base64) secret, and law saved as `.xml`/`.html`/`.json`
  outside the blocked directories are not detected. A legitimate high-entropy
  value can carry a trailing `publish-check: allow <reason>` comment.
  To catch a mistake before it is published, opt in once per clone with
  `git config core.hooksPath .githooks` (it is off by default, in worktrees
  too); the pre-push hook then runs the same check on what you push.
  `.venv/bin/python scripts/check_skip_budget.py` reproduces CI's skip and
  pass-count check locally (the local run leaves out `tests/test_skip_budget.py`, so its counts differ slightly from CI).
- **A parse has to pass its checks against the published text.** Don't
  loosen a check to make a document pass; fix the parser, or declare the
  difference explicitly the way the existing documents do.
- **Fail loud.** A document shape the parser doesn't understand should
  stop with an error, not drop content silently.
- **Run the tests** before opening a pull request:
  `.venv/bin/python -m pytest tests/ sources/ common/ -n auto`.
- **Keep the generated copies in step.** If you change `CLAUDE.md`, run
  `python3 scripts/gen-agents.py`; if you change `.claude/skills/`, run
  `python3 scripts/mirror-skills.py`. Commit both sides. CI checks this.

## Adding an EU regulation or directive

Most EU acts parse with no code changes: run
`.venv/bin/python -m gateway.cli ingest "<reference>"` and check the
result. To add one as a verified, tested document, follow
[`.claude/skills/eurlex-reg-parser-loop/SKILL.md`](.claude/skills/eurlex-reg-parser-loop/SKILL.md):
fetch, parse, investigate the real structure, fix, check the whole
document, and add a fixture.

## Adding a UK statutory instrument or Act

Same idea: try `ingest` first. To add it as a verified document, follow
[`.claude/skills/uk-legislation-parser-loop/SKILL.md`](.claude/skills/uk-legislation-parser-loop/SKILL.md).
The `check_uk_document` checks in `sources/uk/invariants.py` are the main
gate.

## Adding a guidance document (EBA, ESMA, FCA, JMLSG)

Each guidance document has its own module under
`sources/<publisher>/documents/` and a parsing scheme beside it
(`scheme_*.py`). Copy the nearest existing document, then run
`scripts/ingest_guidance.py "<reference>"` until every blocking check
passes. The full loop is in
[`sources/eba/README.md`](sources/eba/README.md) ("Adding a
guideline"), and each publisher's README has its specifics.

A new guidance publisher is one line in the `PUBLISHERS` table in
`gateway/adapters/guidance.py`, plus its own `sources/<publisher>/`
package modelled on the existing ones.

## Adding a new jurisdiction or source

1. Create `sources/<name>/`: a self-contained package that fetches (or
   reads) the source, parses it into the shared JSON shape, checks the
   result against the published text, and has its own tests and README.
   It should not import anything from `gateway/`.
2. Add `gateway/adapters/<name>.py`, implementing the adapter protocol
   described in `CLAUDE.md` (the "Gateway" section).
3. Add one line to the `ADAPTERS` dict in `gateway/registry.py`.
4. Document the source's licence and authority in its README and in
   "Sources and acknowledgements" in the main README.

`sources/se/` is a good model for a jurisdiction that has no
machine-readable structure of its own, and `sources/uk/` for one that
does.

## Pull requests

Keep each pull request to one document or one change. Say which
document(s) you checked it against and paste the check output.
