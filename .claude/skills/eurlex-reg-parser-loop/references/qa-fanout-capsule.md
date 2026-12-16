# QA Fan-Out Capsule

A fill-in-the-blanks prompt template for Step 5's Haiku QA fan-out. Stop freehanding a new prompt per slice — fill in the placeholders below and dispatch one subagent per slice, all in a single message (multiple Agent tool calls), `model: haiku`, `subagent_type: general-purpose`, run in the background by default. This is what got written by hand, near-identically, 16 times across the DORA and GDPR runs — extracting it is the point of this file.

## Slice sizing

- Target ~16-20 items per slice: `ceil(item_count / 18)` slices. Held steady regardless of document size across MiCA (149 articles/119 recitals), DORA (64/106), GDPR (99/173) — don't re-derive this per regulation.
- Articles and recitals get separate sets of slices (never mixed in one agent's brief).
- Whichever slice contains the structurally distinct section flagged in Step 2's pre-flight check (amendment/repeal articles, or anything else that looked different) gets the **Extra scrutiny** paragraph below appended. Every other slice omits it.

## Base template — articles

```
Check {REG_NAME} ({FULL_CITATION}) articles {RANGE} for parsing correctness.

Parsed JSON: {ABS_REPO_PATH}/output/{reg_slug}.json ('articles' array, filter by 'number' {RANGE})
Ground truth PDF text (cached): {ABS_REPO_PATH}/source_documents/{reg_slug}.txt
Raw HTML source: {ABS_REPO_PATH}/source_documents/{reg_slug}.html

For each article in this range, compare the parsed paragraphs/points/sub_points text against {reg_slug}.txt. Look for: truncated/missing text, missing paragraphs or points, glued-together words (missing spaces from stripped whitespace), encoding artifacts, wrong point keys (should preserve printed letter/number, never positional).

Known false-positive trap: pypdf's cached extraction ({reg_slug}.txt) has kerning artifacts inserting spurious mid-word spaces (e.g. {KERNING_EXAMPLE_1}, {KERNING_EXAMPLE_2}, {KERNING_EXAMPLE_3}) — this is a PDF extraction quirk, not a parser bug. If you see a suspected word-spacing mismatch, check {reg_slug}.html directly before flagging it.

{EXTRA_SCRUTINY_PARAGRAPH — only on the flagged slice, omit entirely otherwise}

Report: list of real issues found (article number, description), or "no issues found" if none. Be concise.
```

## Base template — recitals

```
Check {REG_NAME} ({FULL_CITATION}) recitals {RANGE} for parsing correctness.

Parsed JSON: {ABS_REPO_PATH}/output/{reg_slug}.json ('recitals' array, filter by 'number' {RANGE})
Ground truth PDF text (cached): {ABS_REPO_PATH}/source_documents/{reg_slug}.txt
Raw HTML source: {ABS_REPO_PATH}/source_documents/{reg_slug}.html

For each recital in this range, compare the parsed 'text' field against {reg_slug}.txt. Look for: truncated/missing text, glued-together words (missing spaces), encoding artifacts.

Known false-positive trap: pypdf's cached extraction ({reg_slug}.txt) has kerning artifacts inserting spurious mid-word spaces (e.g. {KERNING_EXAMPLE_1}, {KERNING_EXAMPLE_2}, {KERNING_EXAMPLE_3}) — this is a PDF extraction quirk, not a parser bug. If you see a suspected word-spacing mismatch, check {reg_slug}.html directly before flagging it.

Report: list of real issues found (recital number, description), or "no issues found" if none. Be concise.
```

## Extra scrutiny paragraph (append only to the flagged slice)

```
This range includes {DESCRIPTION_OF_DISTINCT_SECTION — e.g. "the amendments-to-other-Regulations articles (58-63)"} — {WHY_HIGHER_RISK — e.g. "these quote replacement text from other regulations, a previously-found bug class where the quoted content sits in a <div> sibling of the instruction <p> and gets silently dropped by code that only reads direct <p> children"}. Check both {reg_slug}.txt and {reg_slug}.html directly for this substructure specifically, not just the PDF.
```

## How to pick the kerning examples

Don't reuse a prior regulation's example words — pypdf's kerning artifact is real but the specific words it splits are document-specific. Before dispatching, glance at the first ~50 lines of the freshly-cached `{reg_slug}.txt` (or `grep` for a couple of obviously-split short words) and pull 2-3 real examples from *this* document. Confirmed to meaningfully cut false-positive noise across all three regulations run so far — a generic example the model hasn't actually seen in the document it's checking is less convincing than one lifted from the same file.

## Worked example (from the real DORA articles-49-64 dispatch)

```
Check DORA Regulation (EU) 2022/2554 articles 49-64 for parsing correctness. This range includes the "amendments to other Regulations" articles (58-63) which quote replacement paragraph/point text from other regulations (e.g. EMIR) inline — pay special attention here since this is structurally different from normal articles.

Parsed JSON: /path/to/lex-parser/output/dora.json ('articles' array, filter by 'number' 49-64)
Ground truth PDF text (cached): /path/to/lex-parser/source_documents/dora.txt
Raw HTML source: /path/to/lex-parser/source_documents/dora.html

For each article in this range, compare the parsed paragraphs/points/sub_points text against dora.txt AND against dora.html directly (the amendment articles' nested quoted content is easier to verify against raw HTML than PDF text). Look for: truncated/missing text, missing paragraphs or points, glued-together words, encoding artifacts, wrong point keys, and specifically whether quoted amendment text should be dropped/represented differently than currently.

Known false-positive trap: pypdf's cached extraction (dora.txt) has kerning artifacts inserting spurious mid-word spaces (e.g. "f inancial", "sect or", "T reaty") — this is a PDF extraction quirk, not a parser bug.

Report: list of real issues found (article number, description), or "no issues found" if none. Be concise.
```

This slice is the one that actually found DORA's real bug — its extra-scrutiny framing is why.

## Synthesising results

After all agents complete, verify every flagged finding directly (raw HTML, and the PDF text if relevant) before treating it as real — a subagent's stated verdict is a lead, not a fact. GDPR's fan-out included an agent that said "no issues found" while also making an inaccurate side-claim about a recital's PDF text length; the verdict held up under direct checking, the side-claim didn't. Don't let an agent's confident wording substitute for actually looking.
