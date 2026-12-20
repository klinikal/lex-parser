---
name: uk-query
description: Use this whenever answering a question about the content of a parsed UK statutory instrument or Act (output/uk/*.json — Payment Services Regulations 2017, Electronic Money Regulations 2011, Money Laundering Regulations 2017, or any future one added there) — "what does regulation 5(1)(a) say", "how is X defined in the PSRs/EMRs/MLRs", "cite the provision on Y", or any factual question that should be answered from the actual instrument text rather than general knowledge. Trigger on "what does regulation/section X say", "how is [term] defined in [UK instrument]", "cite the provision on", "find the regulation about", or any factual question about PSR/EMR/MLR (or a future UK instrument's) content. For an EU regulation (output/*.json), use eurlex-query instead — this skill only knows about output/uk/.
---

# Querying Parsed UK Legislation

`output/uk/*.json` is queried through **`gateway.cli`** (`gateway/gateway.py`), not
`common/query.py`. That is a decision, not a default — see "Why the
gateway, not `common/query.py`" below before reaching for anything else.

```bash
.venv/bin/python -m gateway.cli get "uksi/2017/752" --source uk --provision "regulation 5(1)"
.venv/bin/python -m gateway.cli define "beneficial owner" --source uk
.venv/bin/python -m gateway.cli search safeguarding "segregation of client funds" --source uk --limit 10
.venv/bin/python -m gateway.cli validate "uksi/2017/692" --provision "regulation 6(1)" --quote "..."
```

> **Citing provisions.** Read the `label` field on every hit. The dataclass
> names (`Article`, `Paragraph`, `Point`, `Annex`) are EUR-Lex-flavoured
> and are **not** the legally
> correct words for UK material — what this codebase calls an `Article` is
> a *regulation* in a UK statutory instrument and a *section* in a UK Act.
> `label` carries the correct citation for every jurisdiction
> (`"regulation 5(1)(a)"`, `"section 21(2)"`). Never build a citation from
> the class name or from `id` (an internal key) — see `common/schema.py`
> and `CLAUDE.md`'s citation rule.

## Why the gateway, not `common/query.py`

`common/query.py` indexes only the top-level `output/*.json`, in one flat
`{regulation-slug: parsed-json}` namespace. A UK document id
(`uksi/2017/752`) is not a bare slug, so folding UK in would collide the
two namespaces or need per-source branching. UK does not need its own query
module either: its output has the same shape as the EU tree
(`common/schema.py`, `common/tagging.py`). `gateway/adapters/uk.py` already
reads `output/uk/*.json`, and the `get`/`search`/`define`/`validate` verbs
work against it (tests: `tests/test_lex_adapter_uk.py`,
`tests/test_lex_get.py`, `tests/test_lex_search.py`,
`tests/test_lex_define_validate.py`).

**UK queries go through `gateway.cli`/`gateway.verbs`, scoped with
`--source uk` (or `source="uk"` from Python).**
`tests/test_lex_define_validate.py::test_define_surfaces_every_uk_per_part_redefinition`
covers the per-Part redefinition behaviour described below.

## Definition lookups: UK legitimately has more than one definition site per term

Unlike the EU side's single-glossary assumption, a UK instrument can
redefine a term per-Part with a genuinely different meaning —
`sources/uk/definitions.py` extracts every distinct definition *site*,
not one entry per term. In the Money Laundering
Regulations output, 41 of 241 defined terms have more than one site
(`"beneficial owner"` alone has 7, one per Part that gives it a
different scoped meaning), each carrying its own `citation_id`
disambiguated by the enclosing provision id
(`term-beneficial-owner-regulation-6-3`, etc.).

**This means `gateway.cli define <term> --source uk` can legitimately return
more than one hit for the same term** — that is not a bug or duplicate
data, it is UK drafting practice. Don't collapse to the first result;
read every entry's `citation_id`/`text` and, if the caller's question is
about a specific Part or context, match on that rather than assuming
"the" definition.

```bash
.venv/bin/python -m gateway.cli define "beneficial owner" --source uk
```

Also note (from `sources/uk/definitions.py`'s own docstring): usages of a
defined term are **not** marked in the source CLML the way glossary
sites are — no `<Term>` element carries a `Ref` attribute pointing back
to where it's used. `common/tagging.py`'s stemmed string-matching tags
`terms_used` on every Paragraph/Point exactly as it does for EU, but
there is no gateway verb exposing that tagging directly (the gateway has
no `usages` verb, unlike `common/query.py`'s EU-only one) — for "where
is X used" on a UK document, either read the parsed
`output/uk/<slug>.json` directly and inspect each unit's `terms_used`
field, or use `gateway.cli search <term> --source uk` as a full-text
approximation (less precise: it matches raw text, not the pre-verified
stemmed tagging).

## The gateway's other verbs, UK-scoped

- **`get`** — cache-only read. `--source uk` auto-detects anyway from a
  `uksi/`/`ukpga/` id, but pass it explicitly when scripting to fail
  loudly on a typo'd reference rather than silently falling through to
  another source's resolver. `--provision` accepts either the citation id
  (`"regulation-5-1-a"`) or the printed label (`"regulation 5(1)(a)"`).
  Add `--granularity document` for the full nested tree instead of the
  flat provision list.
- **`search`** — full-text (SQLite FTS5) over every cached UK document's
  flattened provisions. Do your own query expansion first, same
  convention as the EU side: pass multiple candidate phrasings as
  separate arguments, don't rely on the literal words of the question.
- **`validate`** — check a citation/quote before asserting it as fact.
  Name `--provision` or the quote is checked against the *whole
  instrument*, which will happily "verify" a quote lifted from the wrong
  regulation — the same document-vs-provision-scope trap `gateway/README.md`
  documents for EU.
- **`ingest`** has `"uk"` in `sources/uk`'s capabilities and genuinely
  honours `--force` (unlike the EU/FCA adapters) — see
  `uk-legislation-parser-loop` for when to reach for it instead of `get`.

## Scope and limits

- Three UK instruments are the validation targets: Payment
  Services Regulations 2017 (`uksi/2017/752`), Electronic Money
  Regulations 2011 (`uksi/2011/99`), Money Laundering Regulations 2017
  (`uksi/2017/692`). Acts (`ukpga/...`) are supported too.
  `gateway.cli sources` reports what is cached; check it rather than assuming.
- `get`'s oversized-result gate applies here too: omitting `--limit` on a
  document with more provisions than the default page returns
  `status: "too_large"` with no provisions, not a silent partial answer.
  `--limit 0` is the explicit "give me everything" override.
- No semantic/vector search, same as the EU side. If `search` with
  reasonable query expansion doesn't surface something, say so rather
  than guessing.
- `document`/`result`/`error`/`hint` — read the whole envelope, not just
  `provisions`; `hint` names the exact next call for `not_cached` and
  `too_large`, `unsupported` is a legitimate answer (a capability
  gap), not a failure to retry, and `not_run` is a search refused for
  being only common words (add a distinctive word; nothing was looked for).
