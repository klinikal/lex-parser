# Engineering rules

Rules for anyone changing this code, person or coding agent. Each one is
here because breaking it produced a real bug in this repository; the
example under each rule is that bug. `CLAUDE.md` says how the code is
organised and what a caller must know. This file says how to change it
without repeating a mistake already made once.

Where a rule has a mechanical check, the check is named. Prefer adding a
check to adding a rule.

## What is served

### 1. Served `text` is quotable law and nothing else

`text`, `title`, `trailing_text` and a definition's text hold the words
the source prints, in the source's order. No markers, no glyphs, no
editorial joins. Anything this project adds (a pending wording, a
status, a note, a caveat) goes in its own field.

*The bug:* a pending word substitution was first served inside the text
as `paragraphs 3 to ⟦11 ⇒11A⟧ of Schedule 1`. A quote of that provision
could never match the law. It is now `text` (in force), `pending_text`
(once commenced) and a status (#128).

### 2. A unit holds only what the source prints in that unit

Text that sits between two lists, or after a list, belongs to the
paragraph, not to the point before it. Serve it as its own unit in print
order (a continuation), never appended to a neighbour.

*The bug:* the sentence introducing a second list in DORA Art 36(1) was
attached to point (b) of the first list, so point (b) was served with a
sentence that is not part of it (#148).

### 3. Labels are citations

A label must be a citation a reader could use, and unique within its
document. Never build one with a generic string helper (`str.title()`
turned "PART II" into "Part Ii"). An unnumbered unit gets a documented
positional form, never empty brackets. A new label form is written down
in the source README before it ships. `number` is a string.

*The bug:* 784 UK labels read "Part Ii", and 39 different units were all
labelled "Schedule 1, Part Ii, paragraph 28()" (#127).

### 4. Ids are citations too: never shift one

Fixing a parser may add ids. It must not change an id that was right.
Every PR that re-parses documents states the ids added, removed and
changed, measured by a diff of old and new output.

## Parsers and gates

### 5. A walker raises on a text-bearing element it does not handle

Do not iterate over a fixed list of child tags and ignore the rest.
Handle what you know, raise on anything else that carries text, and
never add an element to a skip list to make a run pass.

*The bug:* the EU walker read only `<p>` and `<table>` children of a
paragraph. A wrapper `<div>` was skipped, and MiCA Art 6(3), 51(3), 144
and 145 lost text for months (#125, #148).

### 6. Every source has a gate, and the gate reads the source itself

A gate (`sources/<name>/invariants.py`) compares the parse with the
source using its own reader. It must not call the parser's walker, and
it must not share the helper that formats the thing it checks, or it
will agree with the parser's bugs.

*Check:* `tests/test_engineering_rules.py` (no gate imports its parser modules; the few existing shares are listed and justified there).

*The bug:* the UK gate computed the expected Part label with the same
`.title()` call as the parser, so it passed every wrong label (#127).
The EU source had no gate at all (#148).

### 7. Say what the gate cannot see

A passing gate means "nothing wrong within what this check looks for".
Each source README lists its blind spots. Do not write "verified" for a
property the gate does not test, and add a mutation test for every
property it does: change the parse in memory and assert the gate fails.

### 8. A declared exception must be used, and counted

A repair, exclusion or tolerance declared for a document is applied by
matching. One that matches nothing fails the gate. Exclusions are
defined by structure (an element class, a position), not by a text
pattern wide enough to swallow law, and their size is reported.

*The bug:* six declared word repairs had stopped matching anything and
were silently accepted (#136).

### 9. Gate first, then write, through the shared writer

A document is written to the directory the gateway reads only after its
gate passes, through `common/atomic.py` (temp file, then rename). A
failing parse goes to `_failed/` and never replaces a good file. No
module writes an output or cache file directly.

*Check:* `tests/test_engineering_rules.py` (an AST scan of `sources/` and `gateway/adapters/` for direct writes).

*The bug:* five sources wrote the file first and gated afterwards, and a
failing parse was reported to the caller as `ok` (#133).

## Errors

### 10. A fault is never "not found", never "ok", never silent

`not_found` means the thing is absent. A read error, a lock timeout or a
failed fetch is an `error` with its cause. A broad `except` must record
or return the fault; it must not return an empty result. A function
whose caller needs to know whether it worked returns that, not `None`.

*The bugs:* an unreadable document answered "provision not found" (#131);
an index refresh that could not take its lock returned `None`, the
caller reported success, and a newly ingested document stayed invisible
(#130).

### 11. Do the work once, and prove a cache is used

Parse a file once per document and pass the result along. A cache is
keyed on something that changes when its input changes, holds a
reference to what it describes, and has a test that fails if it stops
being used.

## Tests

### 12. A default-tier test runs with no fetched data

CI has no `output/` and no `source_documents/`. A test in the default
tier uses a committed real-text fixture or builds a small document in
`tmp_path`; it never skips because data is missing. Whole-document and
exhaustive checks go in the `documents` or `slow` tier.
*Check:* `scripts/check_new_skips.py` in CI (a test that skips without data must be in `tests/skip_baseline.txt`, which only shrinks), and the skip budget (`scripts/check_skip_budget.py`).

This is a CI check, not a unit test. The baseline is regenerated, never edited by hand to admit a skip: in a
checkout with no `output/` or `source_documents/`, run the suite with `--junitxml=junit.xml`, then
`python scripts/check_new_skips.py --junit junit.xml --update`. A change that removes or re-tiers tests
regenerates the baseline in the same pull request. The script refuses to run where data is present.

*The bug:* three pull requests passed locally and failed CI because
their new tests skipped, or failed, without data.

### 13. A test must be able to fail

Show a regression test failing on the code before the fix. Delete a test
that restates a constructor or ends in a condition that is always true.
A gateway test that is not about the whole corpus passes `source=` or
restricts the registry: an unscoped call reads every cached document.

### 14. No real sleeping, no network

Retry and backoff take their delay from one patchable place; tests
assert the delays requested and never wait for them. Network tests are
marked and deselected by default.

### 15. Few tests, each for a reason

One parametrised test over the sources beats the same test copied into
each source. A new test names the bug it guards. If a change makes the
default suite slower, say by how much.

## Scripts

### 16. Parse arguments before doing any work

A script that regenerates or ingests uses `scripts/_runner.py`: `--help`
prints usage and exits, an unknown argument is an error, a failing
document is reported and the run continues, and the exit code is
non-zero if anything failed.

*Check:* `tests/test_engineering_rules.py` (each script uses the runner, does no work at import, and `--help` exits 0 writing nothing).

*The bug:* `--help` on any regen script started a full regeneration.

## Pull requests

### 17. Report what you measured

Counts, timings and "no change" claims in a pull request come from a
command that was run, and the description says which. "Byte-identical"
means a `diff` was empty. List what was not done.

### 18. Do not edit `CHANGELOG.md` in a feature branch

Parallel branches collide there. Put the proposed line in the pull
request; the changelog is updated once when a batch merges.

### 19. Check the combination

Before a batch of branches is called done, merge them together and run
the suite with data and without. Two green branches can fail together:
one removes a name the other still imports.
