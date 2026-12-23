---
name: uk-legislation-parser-loop
description: Use this whenever adding a new UK statutory instrument or Act to lex-parser (fetching from legislation.gov.uk, running the UK parser against it for the first time, or verifying an existing UK document still parses completely). Covers fetch, as-is parse, the check_uk_document invariants as the primary verification gate, known CLML trap patterns, when the fail-loud Body-level guard should trip vs. be refined, and regeneration. Trigger this for any new uksi/ukpga reference, not just when the user says "parse" explicitly — also trigger on "add a new UK instrument/Act", "does X document parse cleanly", "verify this UK document", or "is X done yet".
---

# UK Legislation (CLML) Parser Loop

The discipline for taking a UK statutory instrument or Act from "parses
without an exception" to "provably complete". It differs from
`eurlex-reg-parser-loop`: UK's verification strategy is **mechanical
invariants as the primary gate, not an LLM QA fan-out** (see CLAUDE.md's
"Verification strategy" paragraph in the UK section). CLML states its own
provision count and gives every provision a stable id, which lets
`sources/uk/invariants.py` prove completeness within its own scope rather than
sample it. Read this whole skill even if the as-is parse looks clean: green
invariants are a stronger signal than "zero exceptions" but still not proof
of exact-to-source correctness (see Step 3).

## Step 1 — Fetch

`sources/uk/fetch.py` uses plain `urllib`: no browser, no WAF.
legislation.gov.uk serves `{document}/data.xml` with a normal 200 for both
`uksi` and `ukpga`. This is the opposite of EUR-Lex, which needs
Playwright. **If you reach for Playwright or `requests` on the UK side,
stop and re-read `sources/uk/fetch.py`'s module docstring.**

```bash
.venv/bin/python scripts/ingest_uk_cli.py uksi/2017/752   # or ukpga/2000/8, or a full legislation.gov.uk URL
```

or, via the gateway, which also parses and caches in one call:

```bash
.venv/bin/python -m gateway.cli ingest "ukpga/2000/8" --force   # UK is the one source --force genuinely honours
```

`fetch()` refuses to cache a 200 response that is not CLML (no
`<Legislation` root in the first 2KB), because legislation.gov.uk can
return an HTML error page with a 200 status and caching it would later look
like a parser bug on an empty document. `FetchNotFound` (404) and
`FetchFailed` (anything else, including a non-CLML 200) are the two
exceptions to expect and handle, not catch broadly.

## Step 2 — Parse as-is, expect breakage on an unfamiliar document

Run `sources.uk.clml.load()` (or the CLI above) against the new document
unmodified first. A crash is useful signal about which assumption the new
document violates.

**Primary legislation (an Act, `ukpga/`) differs from a statutory
instrument.** It is larger by an order of magnitude (FSMA 2000 is about
20MB), uses `section`/`Part`/`Chapter` structure rather than `regulation`,
and exercises CLML shapes a small SI does not. Two traps to know:

1. **An unmapped `<Character Name>`.** `sources/uk/clml.py` resolves
   character names in two tiers: an explicit map for names that are not
   literal Unicode names, then `unicodedata.lookup()`. A name neither
   resolves does not abort the parse: the parser substitutes a space and
   tags the element with `UNRESOLVED_CHARACTER_ATTR`, which invariant 8
   (below) reports as a visible problem. Check invariant 8's output rather
   than expecting a crash.
2. **Stray content at Body level.** The Body-level guard exempts
   `<CommentaryRef>` (a footnote-marker pointer with zero text by design,
   and very common in an Act). Any other stray *prose* is captured onto
   `Article.trailing_text` (for example repealed-section placeholders such
   as `". . . . . . . . ."`). A stray `<Tabular>` raises, because there is
   no schema field to hold it.

Before treating a failure as a new bug class, check whether it is a variant
of these. Read the actual CLML around it (`grep` the source XML for the
tag or id named in the exception); do not assume from what other documents
looked like.

## Step 3 — `check_uk_document` is the primary gate, not LLM QA

`sources/uk/invariants.py`'s `check_uk_document(root, data)` runs after every
parse (via `sources.uk.ingest.ingest()`, which turns a non-empty problem
list into `status: "gate_failed"`; the JSON goes to `output/uk/_failed/`, which
the gateway does not read, so it can be inspected without being served). Eight checks, roughly in strength order:

1. **Provision count** reconciles against the source's declared
   `NumberOfProvisions`, adjusted for BlockAmendment-quoted provisions. CLML
   counts a `<P1>` quoted inside a `<BlockAmendment>` (text amending
   *another* instrument) in its total; this instrument's output correctly
   excludes it.
2. **Id completeness**: every id-bearing provision element appears in the
   output exactly once.
3. **Definition completeness**: every own-instrument `<Term>` (same
   BlockAmendment/ExplanatoryNotes/Commentary exclusion as
   `sources/uk/definitions.py`) yields a glossary entry.
4. **Amendment resolution**: every `CommentaryRef` resolves to a non-empty
   note.
5. Regeneration determinism, checked by the test suite (parse twice, diff),
   not by this function.
6. **Text integrity, two directions**, the strongest checks: 6a proves the
   output invents nothing (no node-gluing corruption, checked as a
   word-subsequence against the source subtree); 6b proves it omits nothing
   (no mid-provision truncation). Count-based checks (1-4) pass documents
   that contain real content loss; these do not.
7. **Nothing silently empty**: no Paragraph/Point/Annex may be wholly empty
   unless its source subtree has no text either (a repealed provision is
   legitimate; dropped content is not).
8. **Unresolved `<Character>` glyphs**: surfaces the Step 2 substitution as
   a visible problem.

**What a clean run does NOT prove.** Read `sources/uk/invariants.py`'s module
docstring in full before treating a green run as "verified correct". Known
blind spots: a same-subtree word *substitution* (every swapped-in word
already exists elsewhere in the subtree) can pass both 6a and 6b;
corruption landing exactly on a `;`/`|` separator boundary is untrackable
by design; a source that reuses one id on two elements (`uksi/2011/99` has
two distinct `<P3>`s both `id="schedule-5-paragraph-2-1B-c"`) can mask a
dropped element behind its surviving twin.

**A count-shaped invariant proves presence, not quality.** "Every Term
yields a glossary entry" can be satisfied by an entry whose text is just
the bare term, which is what happens when the definition body cannot be
found (most MLR definitions are inline prose with no `<ListItem>`
ancestor, so `_definition_body` climbs to the nearest enclosing provision
and warns loudly on a bare-term fallback). When you add an invariant, ask
whether wrong-but-present content can satisfy it vacuously.

Read a clean `check_uk_document()` run as "no invention, no dropped run, no
wholly silent unit, within what these eight checks look for", never
"byte-identical to source". Treat it like a strong regression suite, not a
formal proof.

## Step 4 — Trap patterns to check on any new document

- **BlockAmendment id-discriminator.** A provision quoted or inserted
  inside a `<BlockAmendment>` belongs to *another* instrument. The rule: a
  real provision of this instrument carries an `id`; a BlockAmendment-quoted
  one never does. It is implemented independently in at least three places
  (`sources/uk/clml.py`'s provision walk, `sources/uk/definitions.py`'s
  `_is_own_definition_site`, `sources/uk/invariants.py`'s own-term and
  BlockAmendment checks). If you touch one, check whether the others need
  the identical exclusion.
- **CLML depth level-skipping.** Provisions nest as `P1` to `P5`, but a real
  document does not use every level in sequence for every branch. Do not
  assume a fixed depth. `_PROVISION_TAGS` in `sources/uk/invariants.py`
  includes all five levels for this reason.
- **A `<Schedule>` nested inside a `<BlockAmendment>`.** `parse_annexes`
  must not match a quoted schedule substituting text into a different
  instrument. Same rule: a real top-level schedule carries an id derived
  from `DocumentURI`, a quoted one never does.
- **A new stray shape.** Do not reflexively add every new stray tag to the
  known-non-stray set. Check first whether it can carry real text the way
  `<CommentaryRef>` provably cannot (Step 5).
- **Duplicate source ids.** `uksi/2011/99` has two real `<P3>` elements
  sharing one id, a legislation.gov.uk data quirk, not a parser bug.
  `_id_map` in `sources/uk/invariants.py` handles it as a list per id with
  "any candidate matches" tolerance. If a new document's invariant failure
  looks like a false positive, check for a duplicate id first.

## Step 5 — When the fail-loud guard trips: refine, never weaken

The Body-level `NotImplementedError` guard converts silent content loss
into a named, actionable failure (the offending tag plus its nearest
id-bearing ancestor). When it trips on a new document, narrow what counts
as a problem; never remove the check:

- Character: "unmappable" is not fatal, but it is still reported (invariant 8).
- Stray content: "any stray element" is not fatal, but a stray element that
  carries text, or a shape with no schema field (`<Tabular>`), still raises.
  Only elements provably incapable of holding lost content were exempted.

**Before exempting anything, prove it is safe**: count how much text sits on
the stray elements (it should be zero, not "small") and check whether they
ever carry quoted replacement content elsewhere in the corpus. If a stray
tag or character name *can* carry real content, the guard tripping is
correct and the fix belongs in the parser (handle the shape), not in
loosening the guard.

## Step 6 — Fix, then lock in as a test

Fix the root cause in `sources/uk` or `common`, then add a regression test
using real fetched CLML for content correctness, never synthetic XML.
Hand-built snippets are the one exception, for guard-rail and error-path
behaviour no real document exercises (see the synthetic cases in
`sources/uk/tests/test_clml.py` and `sources/uk/tests/test_invariants.py`).
Keep the two kinds visibly separate, as `sources/eu/tests/test_guards.py`
does on the EU side.

## Step 7 — Regenerate

`scripts/regen_uk_outputs.py` unconditionally rewrites every
`output/uk/*.json`. It is unconditional on purpose: a stable diff across
runs is the reproducibility proof, and skip-if-exists would make "no
change" indistinguishable from "did not run". Run it after any change to
`common/`, `sources/uk/` or the CLML source:

```bash
.venv/bin/python scripts/regen_uk_outputs.py
```

Confirm a from-scratch regen is byte-identical to what was committed.
`output/` is regenerable working data, not a source of truth; reading stale
outputs gives wrong conclusions.

## Step 8 — Record it

As in `eurlex-reg-parser-loop`'s last step: the decision and lessons log
(a new structural trap, in its existing format), the task tracker,
`CHANGELOG.md`, and `CLAUDE.md` if the instrument list changed. Nothing
else needs updating for a new instrument: the gateway and the `uk-query`
skill read `output/uk/` directly.

A UK document is done only when `check_uk_document` returns an empty
problem list, you have read that against the blind spots in Step 3, and a
from-scratch regen reproduces it byte-identically.
