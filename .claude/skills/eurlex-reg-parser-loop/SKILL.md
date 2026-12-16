---
name: eurlex-reg-parser-loop
description: Use this whenever adding a new EU regulation to lex-parser (fetching from EUR-Lex, running the parser against it for the first time, or verifying an existing regulation still "renders perfectly from scratch"). Covers fetch, as-is parse, real-structure investigation, fixing, whole-document QA fan-out, from-scratch reproducibility check, and logging. Trigger this for any new regulation (or a re-check of MiCA, DORA, GDPR or PSD2), not just when the user says "parse" explicitly — also trigger on "add a new reg", "QA this regulation", "is X done yet", or "verify this renders correctly".
---

# EUR-Lex Regulation Parser Loop

The discipline for taking a regulation from "the parser ran without crashing" to "renders perfectly from scratch". A QA pass that covers some of a document's structure and not all of it declares done too early, so follow every step, even when the as-is parse looks clean. A clean result on a new document is only evidence once the full QA fan-out confirms it.

Before starting, read the project's decision and lessons log if it keeps one. It lists the structural traps already known (unnumbered articles, amendment-article paragraph-id collisions, quoted text in sibling `<div>`s, annex shape variants). A new regulation is likely to hit variants of these, not new categories.

## Step 1 — Fetch

**EUR-Lex needs a real browser.** Plain `curl`/`urllib` is blocked by an AWS WAF challenge, even with a browser User-Agent. Use `scripts/ingest_cli.py`, which drives Playwright (headless is fine):

```bash
.venv/bin/playwright install chromium  # once
.venv/bin/python scripts/ingest_cli.py "Regulation (EU) 2023/1114"   # CELEX number, reference, or EUR-Lex URL
```

- It fetches both the HTML page and the official PDF into `source_documents/<reg>.html` / `<reg>.pdf`.
- **Never retype or reconstruct a pasted document by hand.** If given HTML or text pasted into chat, ask for it to be saved from the browser ("Save As") and given as a path.
- If a manual browser save is needed, "HTML only" (self-contained) is preferred over "Webpage, Complete" (main file plus `_files/` folder). Both carry the same content; do not delete whichever was already saved without asking.
- Record the fetch in whatever index of converted documents the project maintains straight away.

## Step 2 — Parse as-is, expect breakage

Run the existing parser against the new fixture unmodified. Do not rewrite anything pre-emptively; the point is to find which assumptions the new regulation violates. A crash is useful signal.

If a paragraph-numbering `ValueError` fires on an amendment-heavy regulation, first check for an id collision (a quoted div reusing the *amended* document's own paragraph numbering): grep for duplicate `id="NNN.NNN"` values in the raw HTML.

**A clean run (zero exceptions) is not evidence of correctness.** Silent truncation (for example of unnumbered articles) raises nothing. Run every later step in full either way.

Cheap pre-flight checks:
1. Grep the whole document for duplicate `id="NNN.NNN"`-shaped div ids, across the whole file, not one article.
2. Find every "Amendments to Regulation X" / "is amended as follows" / "Repeal of" article and check whether it quotes *replacement text* from another document (high risk) or only *references* another instrument (lower risk).
3. Spot-check the largest numbered or lettered list (for example a definitions article) to exercise the point-key path at real scale.

Amendment articles that quote replacement text are the richest source of edge cases. Give that slice extra scrutiny in Step 5.

## Step 3 — Investigate real structure before assuming

When something breaks or looks off, open the actual HTML and read the markup around it. Never extrapolate from what another regulation looked like. This applies especially to:
- **Annexes.** There are three distinct shapes (Parts plus items, a literal data table, span-only infringement lists). Check which a new regulation uses.
- **Amendment articles**, which quote replacement text from another document: paragraph-id collisions, quoted text in a `<div>` instead of a `<p>`, footnote `<p class="oj-note">` siblings that must be excluded, `N.` versus `(N)` key formats.
- **Every side of every point-list `<table>`, not just before it.** Lead or continuation `<p>`s can come after the list, and a closing sentence after the list must not be glued onto the lead (`trailing_text` carries it). Check whether anything in the container appears after its own table.

Two mechanical code-review checks for any extraction function:
1. Any `if`/`elif` branch in an extraction loop with no final `else`: what falls through unhandled, and should it raise instead of silently vanishing?
2. Any class or tag filter added to fix one function: do sibling functions that collect the same kind of `<p>`/`<div>` need the identical filter?

## Step 4 — Fix, then lock in as a test

Fix the root cause in the parser, not with a fixture-specific hack, then add a regression test. **Content-correctness tests** (does the parsed text match the real regulation) use real fixture text, never synthetic HTML. **Guard-rail and error-path tests** (does the code raise on a malformed shape no real fixture contains) may use a small hand-built snippet. Keep the two kinds visibly separate, as `sources/eu/tests/test_guards.py` does.

## Step 5 — QA fan-out across the WHOLE document, not a sample

This is the most load-bearing step. Bugs that survive a hand-check of a few articles are found this way.

1. Cache the PDF ground truth to text once via `common/pdf_text.py` (`pypdf`, not `pdfminer.six`, which silently drops EUR-Lex print-PDF body text).
2. Split the parsed JSON into slices of about 16-20 items, by article range and separately for recitals. `ceil(count / 18)` slices is a sensible default.
3. Use **`references/qa-fanout-capsule.md`** as the prompt template for every slice. Fill in the placeholders (regulation name and citation, item type, range, absolute file paths, 2-3 kerning-artifact examples from that document's own cached text) and dispatch one cheap-model subagent per slice, in parallel.
4. The slice containing amendment or repeal articles (or any other structurally distinct section from the Step 2 pre-flight) gets the capsule's optional "extra scrutiny" paragraph.
5. Cover recitals and annexes with their own passes. They hold real content.
6. When a subagent flags a mismatch, verify it against the raw HTML before trusting either the PDF or the subagent's framing. `pypdf` has its own extraction artifacts (for example a kerning-driven spurious space in doubled letters), and a subagent can be wrong about a detail. A flagged mismatch is a lead, not automatically a parser bug.

**Do not skip any substructure the document has.** Before calling a pass complete, list every distinct substructure it contains (recitals, articles, paragraphs, points, sub-points, annexes, amendment-article variants) and confirm each was checked.

## Step 6 — From-scratch reproducibility check

Delete every derived or cached file for this regulation (parsed JSON, cached PDF text) and regenerate from the raw HTML and PDF alone (`scripts/regen_eu_outputs.py`). Diff against what was committed. Byte-identical is the bar; anything else means hidden non-determinism or a stale cache masking a bug.

## Step 7 — Record it

Update, as the project keeps them:
1. The decision and lessons log: any new structural trap, in its existing format, and what was explicitly rejected.
2. The task tracker and `CHANGELOG.md`.
3. `CLAUDE.md`, if the fixture list changed.
4. The index of converted documents: flip the regulation's row from fetched-only to parsed and QA'd, or add one.

A regulation is done only when every step is complete for every substructure it has. "The parser ran with no exceptions" is not the bar; "renders perfectly from scratch, fully QA'd, byte-identical on regen" is.
