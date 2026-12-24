<!-- GENERATED FILE — do not hand-edit. Rebuild with: python3 scripts/gen-agents.py -->

# lex-parser

Converts legislation and regulator guidance into one structured JSON schema at article/paragraph/sub-point (or regulation/section) granularity, behind one gateway. Sources: EU (EUR-Lex), UK (legislation.gov.uk), FCA Handbook, Sweden, Netherlands, Ireland, Canada, Australia, and PDF-only guidance (EBA, ESMA, FCA, JMLSG). Focus: financial regulation (AML, crypto, financial services). The full list, with authority, gate and status per source, is `docs/sources.md` (generated).

**Stack:** Python 3.14, venv at `.venv` (pip is externally-managed via Homebrew: always use the venv, never `pip install` globally). Deps pinned in `requirements.txt`: `beautifulsoup4`, `pypdf`, `pytest` (+ `pytest-xdist`).

**Before changing code, read `docs/engineering-rules.md`:** the rules for parsers, gates, served text, errors and tests, each with the bug it prevents.

## Where things are

- **Use the gateway first** (`.venv/bin/python -m gateway.cli <verb>`, skill `lex-gateway`, reference `gateway/README.md`). Per-source entry points also work.
- `common/`: jurisdiction-neutral shared code (schema, tagging, PDF reading, narrative guidance, invariants). Inventory: `common/README.md`.
- `sources/<name>/`: one self-contained module per source (code, `README.md`, `tests/`). Each README has YAML front matter and fixed headings; **"Read this first" is the canonical list of that source's traps.** `tests/` at the top level holds shared and gateway tests.
- Parser procedures are skills: `eurlex-reg-parser-loop`, `uk-legislation-parser-loop`, `legislation-parser-loop` (nl, ie, au), plus `lex-gateway`, `eurlex-query`, `uk-query`, `fca-handbook-query`.

> **Citing provisions.** Read the `label` field. The dataclass names (`Article`, `Paragraph`, `Point`, `Annex`) are EUR-Lex-flavoured: an `Article` is a *regulation* in a UK statutory instrument and a *section* in a UK Act, a *paragraf* (§) in Sweden. `label` carries the correct citation (`"regulation 5(1)(a)"`, `"section 21(2)"`, `"3 kap. 8 a §"`). Never build a citation from the class name. `number` is a string ("23A", "3:17a"), never an int; closing text after a point list is in `trailing_text`.

## Verification philosophy

Mechanical invariants are the primary gate, not LLM QA: every parse runs a per-source check (`common/invariants.py` and `sources/*/invariants.py`) for counts, unique ids and text containment in both directions, and a failing document is not written: a first ingest that fails leaves the parse under `<output>/_failed/` (the gateway never reads it), and a re-ingest that fails keeps the previously served file and says so (`kept_existing`; guidance publishers too) (outputs and cached sources are written atomically, `common/atomic.py`). **A clean run does not prove exact byte match to the source.** Read it as "no invention, no dropped run, no wholly silent unit, within what the check knows how to look for", a strong regression net, not a formal proof. Each source README states its own blind spots; read them before saying a document is verified. Fail-loud `NotImplementedError` on an unknown element is deliberate: never add it to a skip list to turn a run green.

## Dev and tests

`.venv/bin/python -m pytest tests/ sources/ common/ -n auto` (xdist; same ids and outcomes as serial). One source: `pytest sources/<name>/ -n auto`.

- **Per-change suite** (default and CI): a regression guard only. Whole-document checks run on ONE representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), plus mutation nets and contract tests. CI does not install poppler, so poppler-dependent tests are in the `documents` tier.
- **`-m documents`**: proves a document's JSON complete; run it when adding or re-checking a document, and after any change to guidance parsing. `-m slow`: exhaustive repeats and the default-scheme measurement.
- **Deselected by default** (`pytest.ini`): `network`, `fca_network`, `documents`, `slow`, `batch_end`. Run deliberately with `-m`. `tests/test_skip_budget.py -m batch_end` re-runs the whole suite; run it once at the end of a batch. A test needing a document you have not fetched skips cleanly, so measure any baseline on a clean checkout with the default filters.
- **Poppler output is cached for tests** under `.pytest_cache/poppler/` by the root `conftest.py` (keyed by PDF bytes, arguments and poppler build; read-only calls only). `LEXPARSER_NO_POPPLER_CACHE=1` turns it off. A gateway test that is not about the whole corpus passes `source=`: an unscoped `search` indexes every cached document.
- EU tests use real-text fixtures verified against the PDF; `sources/eu/tests/test_guards.py` is the one deliberate synthetic exception.
- `scripts/check_conflict_markers.py`; the tracked pre-push hook is opt-in per clone (`git config core.hooksPath .githooks`), CI detects after the push (the hook prevents). `scripts/check_skip_budget.py` reproduces CI's pass-count check locally.

## Public repo and secrets

`scripts/check_publishable.py` blocks any commit that adds downloaded law or output (`source_documents/`, `output/`), a PDF outside the EBA/ESMA fixtures (PDFs and archives are recognised by content as well as name), a file over 5 MB, anything but the README in the FCA guidance or JMLSG fixture folders, a `.env` file or a likely secret. It checks every commit in a push or PR (deleting a file later does not remove it from public history), in the pre-push hook and CI. **Never bypass it (`--no-verify`)**; if it fires, rewrite the branch to remove the file. `.env` is gitignored; `FCA_HANDBOOK_API_TOKEN` is the one key, needed only for `sources/fca/`.

**`output/` is regenerable working data, never a source of truth.** Every file is a cached parse, never hand-edited, and stale the moment the producing code changes. After any change to `common/` or a source, run its `scripts/regen_*_outputs.py` (EU, UK, SE, NL, IE, CA, AU, guidance). Each but guidance takes `--only <id>` and `--dry-run` (guidance takes no arguments); a document that fails its gate keeps its old file and the exit code is non-zero. Treat any claim about output content as unverified until regenerated and re-checked.

## Caller traps

Only what a caller would get wrong without it; detail is in the source README's "Read this first". Gateway warnings repeat the dangerous ones at runtime.

### eu
- Fetching EUR-Lex needs a real browser (Playwright): plain `curl`/`urllib` meets an AWS WAF challenge.
- `32024R1503` is `partial` (Article 5 formula is an image with no text): a product decision, not a parser bug.
- A missing Definitions article is a legitimate zero-definitions case in secondary legislation. A generic use of a defined word can be tagged (accepted).
- Every parse is checked against its source (`sources/eu/invariants.py`); a failing ingest is `gate_failed`. Text between two lists is a `.cont_<n>` unit, not a point's text.
- `common/query.py` is EU-only and does not index `output/secondary/` or `output/uk/`; bulk jobs call `parse_*` directly.

### uk
- `label` says "regulation" or "section"; quoted amending text (`BlockAmendment`) belongs to another instrument and is excluded from provisions and glossary.
- One term can have several definition sites (per Part): `define` returns them all. Provision ids can collide (`uksi/2011/99`); `sources/uk/invariants.py` documents the case.
- Check `status` (`repealed`, `prospective`, `repeal_pending`/`insertion_pending`: both texts of a pending substitution are served; `amended_pending`: words inside the unit, `text` is in force now and `pending_text`/`pending_title` the wording after it commences) before quoting as current. A definition limited by its own words tags only inside its scope.
- Tables are flattened to `" | "` text. Point in time: `--date` (stored `<slug>@<date>`). Gate blind spots (separators, word-for-word substitution) are in the README.

### fca
- `chapter_id` is `sourcebook.lower() + chapter number` (`COBS 4.12A.1` is `cobs4`). Needs `FCA_HANDBOOK_API_TOKEN`. Default scope is COBS 4 and all of CASS.
- The gateway returns `not_cached` (with an `ingest` hint) for uncached chapters; only `sources.fca.lookup` goes live. `define` (Glossary) and the whole Handbook need `sources/fca/scripts/bulk.py`. FG/PS/CP guidance is `sources/fca_guidance`, not this.

### se
- A provision awaiting amendment appears **twice** (in force now, `ceases`; replacing it, `in_force_from`): check the dates before quoting.
- Third-party corpus (lagen.nu), not official; it can introduce errors. Text is Swedish, `language` is `"sv"`, nothing is translated. No `define`.
- Guidance inside FFFS is typed `allmanna_rad`, cited through its parent. The FFFS form annex is a synthetic `Annex`; provision-less FFFS are served as body text. Citation is two-level ("1 kap. 2 §", "andra stycket").
- Parallel-language treaty text raises `UnmappedNode` (ingest `unsupported`). The PDF cross-check is one direction only (cannot see a dropped provision); `check_se_document` cannot see reordering. The mirror holds fewer FFFS than FI's own list: check FI's list before saying a regulation does not exist. Mirrored, not called.

### guidance (eba, esma, fca_guidance, jmlsg)
- Results carry `legal_weight` and lifecycle status; amending and consolidated guidelines carry `pending_amendments`. JMLSG is `industry_guidance`, never `hmt_approved_guidance` unless the PDF says so. ESMA's disclaimer must travel with every output.
- FCA and JMLSG licences bar redistribution: no PDF is committed, the user fetches them (JMLSG by hand: the site blocks scripts) and tests skip when absent. FCA guidance reads with poppler (`pdftotext`), not pypdf; poppler is not installed in CI.
- Parent headings are served units (`h-<n>`); `resolved_document` means the act is cached but the cited division is not modelled. No `define`.
- Add a document with `scripts/ingest_guidance.py <ref>`: blocking checks (gate, poppler order, sections vs the PDF; no outline reports NOT PROVED) before anything is written. The landing check is advisory.

### ca
- English only (`language` `"en"`; French equally authoritative, not ingested). Check `status` (`repealed`, `not_in_force`) and `in_force_from` before quoting a unit as current; such provisions are kept, never dropped.
- Quoted amending text (`<AmendedText>`) is a labelled "[quoted text]" point in the not-in-force schedule, never tagged. Glossary entries are real definition sites only. Tables are served as `table_row`. Text printed between list items is its own `-cont-` unit (`kind` `continuation`), in order.
- Only the current consolidation, federal only. The `verify_html.py` website comparison for the Bank Act and PCMLTFA predates the fix for nine Bank Act sections with text that interrupts a list. The nine sections were rechecked against the XML. A fresh website comparison still requires access to the full-text pages.

### nl
- Dutch, `language` `"nl"`, never translated. No `define`. A date BWB has no toestand for is `not_found`, never today's text.
- Check `status` (`vervallen`, `nog_niet_in_werking` with `in_force_from`). Numbers are strings (`3:17a`). "Bpr" is claimed for the Wft Besluit although BWB also uses it for the Binnenvaartpolitiereglement.
- Matches wetten.overheid.nl article for article (all five documents, `verify_html.py`); the page withholds not-yet-in-force text that the XML (and so we) serve, flagged by `status`.
- Type citations any way (`Wft artikel 3A:93`, `1:1, onder bank`, `Hoofdstuk 3.2`): every served label resolves. `validate` returns `in_force` (false for a repealed article that still "exists" as a stub) and `warnings`; units carry `kind`, BWB's remarks in `notes`, `caveats` of ours.
- Scheduled amendments to in-force articles are not marked per article (the toestand has no marker; the site does): see `pending_amendments` and the `get` warning. Wft bijlagen 2/3 are `entry` units under their divisie heading; four entries name non-existent articles (`source_defects.py`).

### ie
- S.I.s are `as_made`: no consolidation exists, later amendments are not reflected. Revised Acts carry `updated_to` and `authoritative: false`; the as-enacted text (`@enacted`) is official. The gateway warns.
- "Data Protection Act 2018" is also a UK Act: a bare title (or `DPA 2018`) is `ambiguous` when both are cached: `result.candidates` lists them, choose with `jurisdiction` or `source`. An Irish answer still carries a warning. "Regulation" is capitalised in S.I. labels.
- Quoted amending text is served under the amending provision only, split at its own markers and labelled through it; points in a definition are labelled `definition of “term”, (a)`. S.I. structure is derived from HTML text markers (no XML exists); source typos are repaired from the PDF and declared in `sources/ie/source_defects.py`, logged in `source_repairs`.
- S.I. provisions can carry `in_force_from` when a commencement clause expressly names the provision and gives a calendar date. Consult the instrument for other commencement rules.

### au
- `authoritative` is false: the Register authorises the PDF, not the Word file. `has_commenced_unincorporated_amendments` means the latest compilation is NOT the law today; the gateway warns.
- Multi-volume compilations are one document; a missing volume fails loudly (`MissingVolume`). Simplified outlines are typed non-operative. APRA standards and AUSTRAC AML/CTF Rules are in scope. No fixture is committed (licence terms unconfirmed).
- `define` entries carry `scope` and `kind` (`signpost` = only points at the real definition); an amendment with `commenced: false` is not in the text (gateway warns); quoted replacement wording is typed `quoted`. The gateway warns that AU does not compute `terms_used`.

## The gateway

`gateway/` is the front door: five verbs (`get`, `search`, `define`, `validate`, `ingest`), one envelope (`status`/`source`/`provisions`/`document`/`result`/`error`/`hint`, always all seven keys, never raises), one CLI. `ingest` is the only verb with side effects. Each adapter in `gateway/adapters/` exposes `NAME`, `CAPABILITIES`, `documents()`, `resolve(ref)`, `document(id)`, `provisions(id)`, `ingest(ref, force=False)` (and `definitions(id)` if it declares `define`). Each also defines `cache_paths()` (document id to its file) and `cache_files()`. Every read verb answers from one SQLite index, `output/.index/lex.sqlite`, built by calling the adapters and brought up to date per changed file (first read of a process, after `ingest` and regen scripts, `gateway.cli reindex`; `LEX_INDEX_CHECK=always`, `LEX_INDEX=off`); it is derived data, never edited, and an adapter without `cache_paths()` is read from its JSON. The registry (`gateway/registry.py`) is a hand-written dict, deliberately.

`gateway/schema.py::response` stamps `jurisdiction` (`JURISDICTIONS`, guidance by issuer) and `layer` on every provision; a new source must add its `JURISDICTIONS` entry and declare `LAYERS` (plus `layer_of` if it mixes legislation and rules). The source packages are unaware the gateway exists: change how a source parses or fetches in that source's package. **Adding a source** means a `gateway/adapters/<name>.py`, one registry line, a `JURISDICTIONS` entry, a `sources/<name>/README.md` from `docs/source-template.md` and a "Caller traps" stub above; `python3 scripts/gen-sources-index.py` then `--check` enforce this.

## Generated files

`AGENTS.md` is generated from this file: edit `CLAUDE.md`, run `python3 scripts/gen-agents.py`, commit both (`--check` verifies). `.agents/skills/` mirrors `.claude/skills/` byte for byte (hand-edit the latter only; `python3 scripts/mirror-skills.py`). `docs/sources.md` is generated from README front matter and the gateway registry (`python3 scripts/gen-sources-index.py`). CI runs all three `--check`s, also on docs-only changes, plus a word budget for this file.
