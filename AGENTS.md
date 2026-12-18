<!-- GENERATED FILE — do not hand-edit. Rebuild with: python3 scripts/gen-agents.py -->

# lex-parser

Converts EU legislation (EUR-Lex, ELI HTML schema), UK legislation (legislation.gov.uk, CLML XML), Swedish law, Dutch law (BWB toestand XML), FCA Handbook content and regulator guidance (PDF) into a shared structured JSON schema at article/paragraph/sub-point (or regulation/section) granularity, behind one gateway. EU validation targets: MiCA, DORA, GDPR, PSD2 and the MiCA secondary legislation. UK validation targets: the Payment Services Regulations 2017, Electronic Money Regulations 2011 and Money Laundering Regulations 2017.

**Stack:** Python 3.14, venv at `.venv` (pip is externally-managed via Homebrew — always use the venv, never `pip install` globally). Deps pinned in `requirements.txt`: `beautifulsoup4` (HTML parsing, `html.parser` builtin backend — no lxml needed), `pypdf` (PDF ground-truth text extraction — `pdfminer.six` silently drops body text from EUR-Lex's print-PDFs, so it is not used), `pytest`.

**Package layout.** Each source is a self-contained module under `sources/<name>/` (client or parser code, `README.md`, `tests/`). `tests/` at the top level holds shared and gateway tests.
- `common/` — jurisdiction-neutral shared code, used by every source:
  - `schema.py` — output dataclasses (Recital, Article, Paragraph, Point, Annex, AnnexPart, Definition, TermUse, Amendment) + `clean_text()` helper. `number` is a `str` (not `int`) on provision-bearing nodes — UK amendment-inserted numbering ("23A", "51D") isn't representable as an int.
  - `tagging.py` — defined-term usage tagging (`terms_used` on Point/Paragraph/Recital) — the stemming/matching logic, shared unchanged by `sources/eu` and `sources/uk`; only glossary *extraction* differs per jurisdiction; a point flagged `quoted` (Canadian quoted amending text) is never tagged
  - `query.py` — query interface (`define`/`usages`/`search`) over `output/*.json`
  - `paths.py` — resolves `source_documents/`/`output/`, overridable via `LEXPARSER_SOURCE_DIR`/`LEXPARSER_OUTPUT_DIR`
  - `pdf_text.py` — cached plain-text extraction from the ground-truth PDF (`pypdf`); used by the EU verify loop and by `sources/se/verify_pdf.py` to cross-check the Swedish corpus against Finansinspektionen's own PDFs
  - `narrative_pdf.py` / `narrative.py` — regulator guidance that is only a PDF (EBA Guidelines first, then ESMA, FCA and JMLSG guidance; the FCA's licence bars redistributing its text, so no FCA or JMLSG PDF ships with the repo; the user fetches them, see the fixture READMEs). `narrative_pdf.py` extracts a declared page region with page furniture and footnote markers removed and every removal counted; `narrative.py` splits it into the shared schema from a declarative `NumberingScheme` (lowest heading = Article, numbered paragraph = Paragraph, a)/a./i. = nested Point, `label` "paragraph 14(a)"). A new publisher or per-chapter "3.10" numbering is a new scheme, not a code change
  - `ordered.py` — the in-order word comparison against a committed `*.poppler-sequence.txt`. `landing.py` — where each served unit LANDS on that same reading: a unit starts where poppler starts a line, no marker that would be the next one opens a line inside a unit, a run of 3+ markers at line starts is served as units or declared, and (ESMA's -layout reading only) no unit holds a blank-line gap. It is ADVISORY (a `LandingWarning`, never a failure; no per-document exemptions) and is the check for "right words, wrong unit", which leaves the joined word stream unchanged and so passes `ordered.py` and the gate; it reads the line structure of the fixtures (`scripts/diff_guidance_vs_poppler.py --relayout`; the tokens never change). `sections.py` is the BLOCKING counterpart: the parse's top-level headings must equal the PDF's own outline (else its contents page), titles and order; a document with neither reports `source None` and is listed in its test. FCA is read live with `pdftotext -layout` (the extractor already needs poppler), so no FCA fixtures are committed. `landing_faults.py` mutates a real output so a unit boundary moves and the words do not.
  - `invariants.py::check_guidance_document` — the gate for narrative PDFs: numbering continuity plus two-way containment of served units against the extracted body. Its docstring lists what a clean run does not prove (notably: body and units share one pypdf extraction)
  - `pdf_ops.py` / `pdf_tags.py` — operand-level reading of a PDF page (text, position, effective size, marked-content context, with its own text-state tracker because pypdf's baseline is wrong after `T*`) and of a tagged PDF's table structure; used only by layouts that opt in to `positional_footnotes`/`tables="tagged"`
  - `invariants.py` — mechanical completeness checks run on every parsed UK document (`check_uk_document`) and every Swedish one (`check_se_document`) — see the UK and Sweden sections below for what these do and don't prove
- `sources/eu/` — EUR-Lex (EU) parser:
  - `core.py` — schema-first walker for recitals/articles/paragraphs (ID-keyed, not generic recursion)
  - `points.py` — recursive table-walker for lettered/numbered/dash-bulleted sub-points (no native id in the ELI schema); handles nesting to at least 3 levels (letter → roman numeral → dash bullet)
  - `annexes.py` — walker for Annexes (3 distinct shapes: Parts+items, literal data table, infringement lists)
  - `definitions.py` — defined-terms glossary *extraction* only (tagging moved to `common/tagging.py`)
  - `export.py` — dumps full parsed output (recitals/articles/annexes/definitions) to JSON
  - `resolve.py`/`fetch.py`/`ingest.py` — on-demand ingest entry point (reference/URL/CELEX → CELEX → fetch via Playwright → parse)
  - Full reference: `sources/eu/README.md`
- `sources/uk/` — self-contained UK statutory-instrument (CLML XML) parser, same output shape:
  - `clml.py` — walker for articles ("regulation"/"section" unit noun), annexes ("Schedule"), preliminary text, explanatory notes
  - `amendments.py` — Amendment provenance (Addition/Repeal/Substitution) + commentary-ref text resolution; excludes BlockAmendment-quoted provisions (they belong to another instrument, not this one)
  - `definitions.py` — glossary extraction from `<Term>` elements, own-instrument-only (excludes BlockAmendment-quoted terms), preserving every distinct definition *site* rather than deduplicating by term text (UK instruments legitimately redefine a term per-Part with a different meaning)
  - `export.py`, `resolve.py`/`fetch.py`/`ingest.py` — mirrors the EU shape; fetch needs no browser (see UK section below)
  - Full reference: `sources/uk/README.md`
- `sources/eba/` — EBA Guidelines (PDF only). `documents/` registry (one auto-discovered module per document), `scheme.py` body region + numbering, `fetch.py` (refuses non-PDF responses), `export.py`/`ingest.py` (the gate runs before anything is written; output `output/guidance/eba/<slug>.json` with a `document` block), `scripts/ingest_guidance_cli.py`, `scripts/regen_guidance_outputs.py`. Fixture PDF under `sources/eba/tests/` (EBA permits reproduction with acknowledgement). Documents ingested: see `sources/eba/README.md`. Amending and consolidated guidelines carry `pending_amendments` per unit; `scripts/diff_guidance_vs_poppler.py` is the independent (poppler) check every new guideline must also pass; full reference `sources/eba/README.md`
- `sources/esma/` — ESMA guidelines (PDF only), same shape as `sources/eba`. Documents ingested: see `sources/esma/README.md` (guidelines, plus Opinions as `doc_type: opinion`, `legal_weight: non_binding`). Its PDFs are tagged, so their layouts read by position (`PdfLayout(positional_footnotes=True, tables="tagged" | "geometry")`): sizes derived from the document, page numbers from the PDF's page-number artifact, one served unit per row of the PDF's own table structure, headings cross-checked against the bold/italic lines. Opt-in per document (2922, 1039, 2032 and 3172 only): `PdfLayout.block_starts` + `NumberingScheme.closing_blocks` serve a closing paragraph after a list of points as its own `<article>.u<k>` unit with a per-article-ordinal label, and the gate fails any unit that runs across the start of such a block. Licence disclaimer required on transformed republication is in each output. Full reference `sources/esma/README.md`
- `sources/fca_guidance/` — FCA non-Handbook guidance (PDF only; FG/PS/CP). Separate from `sources/fca/`. Reads with poppler (`pdftotext`/`pdftohtml`; not installed in CI, so every test that needs poppler is in the `documents` tier) because pypdf cannot read FCA's inter-word spaces; shares `common/narrative.py` and `check_guidance_document`. Documents ingested: see `sources/fca_guidance/README.md`. Per-document layout opt-ins (bold read from markup, regular-weight headings, `block_order_pages` for landscape diagram tables, `(colour, italic)` heading keys, declared response boxes and footnotes) are declared on the document and described there. FCA licence bars redistributing its text: the fixture PDFs are not committed (`sources/fca_guidance/tests/fixtures/README.md` lists each with URL and sha256; tests skip when absent) and the user is responsible for the FCA's terms. Full reference `sources/fca_guidance/README.md`
- `sources/jmlsg/` — JMLSG guidance (PDF only), same shape as `sources/fca_guidance` (imports its `read_pages`; shares `common/narrative.py` and `check_guidance_document`). A Word export with a margin column of legal sources (served in `margin_notes`), footnotes and flat annexes. The site blocks scripted fetches, so PDFs are placed by hand (`fetch.py::place`). `legal_weight` is `industry_guidance`, never `hmt_approved_guidance` unless the PDF says so. JMLSG's disclaimer bars reproduction without consent: the fixture PDFs are not committed (`sources/jmlsg/tests/fixtures/README.md` lists each with URL and sha256; tests skip when absent) and the user is responsible for JMLSG's terms. Documents ingested: see `sources/jmlsg/README.md` (full reference too)
- `sources/fca/` — FCA Handbook API client (client code, `README.md`, `tests/` and its own `scripts/`): `fetch.py` (auth, retry/backoff, typed errors), `citation.py` (chapter_id derivation, no I/O), `tree.py` (sourcebook discovery), `crawl.py` (fetch+cache one chapter or a whole sourcebook, chapter_id path validation), `lookup.py` (one-call citation lookup, cache-first then live API), `query.py` (FTS5 search over cached chapters, deliberately separate from `common/query.py`), `validate.py` (existence + quote-match check for agent-produced citations)
- `scripts/ingest_guidance.py <ref>` — the one-command guidance ingest (EBA, ESMA, FCA, JMLSG): resolves the publisher, fetches, parses, runs the blocking checks (gate, poppler order, top-level sections vs the PDF, metadata) and the advisory landing check, writes a one-page `report.md`, and writes the output JSON only if nothing blocking failed, via the same writer a plain ingest uses (byte-identical). A document with no outline or contents page reports sections NOT PROVED, never PASS. `scripts/diff_guidance_vs_poppler.py` exposes `compare()` for it.
- `common/default_scheme.py` + `scripts/measure_default_scheme.py` — a generic "sections + numbered paragraphs" scheme derived from the PDF's own outline or contents page (headings = entries that are body lines; no point rules; emphasised lines that are not entries are prose), and the measurement of how many registered documents pass the blocking bar with it alone. Not used by any registered document; the PDF layout (page range, headers, footnotes) is still declared. Run the script for the current rate.
- Entry points: `scripts/ingest_cli.py` (EU), `scripts/ingest_uk_cli.py` (UK), `sources/fca/scripts/ingest.py` + `sources/fca/scripts/lookup.py` (FCA Handbook)
- `source_documents/<slug>.html` + `<slug>.pdf` — real EUR-Lex fetch captures (MiCA CELEX 32023R1114, DORA (EU) 2022/2554, GDPR (EU) 2016/679, PSD2 (EU) 2015/2366), the source of truth. `<slug>.txt` and `output/<slug>.json` are regenerable caches (a from-scratch regen is byte-identical)
- `source_documents/samples/mica_sample.html` — small hand-picked slice for fast iteration (not authoritative)
- `source_documents/secondary/<celex>.html`+`.pdf` — the 37 MiCA secondary-legislation instruments (Delegated/Implementing Regulations). `output/secondary/<celex>.json` are the regenerable parsed outputs
- `scripts/batch_parse_secondary.py` — deterministic driver: parses every `source_documents/secondary/*.html`, writes `output/secondary/<celex>.json`, caches PDF text, prints a pass/fail report. It overwrites every output unconditionally (no skip-if-exists): a stable output across runs is the reproducibility proof, and skipping would make "no change" indistinguishable from "did not run"
- `output/uk/<slug>.json` holds the parsed UK instruments.

**Dev:** `.venv/bin/python -m pytest tests/ sources/ common/ -n auto` (`pytest-xdist`, pinned in `requirements.txt`; one worker per core). To test one source: `pytest sources/<name>/ -n auto`. Same test ids and outcomes as a serial run. `tests/` holds shared and gateway tests; each source's own tests live under `sources/<name>/tests/` (see that folder's `README.md`).

**Tests.** EU tests use real-text fixtures verified against the actual PDF, not synthetic HTML. `sources/eu/tests/test_guards.py` is the one deliberate exception: small hand-built synthetic snippets for error-path and guard-rail behaviour (see its module docstring). A test that needs a document you have not fetched skips cleanly. Because skips change the pass count, measure any baseline on a clean checkout with the default filters active, never on a tree a previous run has populated.

- **Two tiers, two jobs.**
  - *Per-change suite* (the default run and CI, `.venv/bin/python -m pytest tests/ sources/ common/ -n auto`): a regression guard only, "did this code change break anything?". Each whole-document check (gate, sections, metadata, landing, gateway `get`) runs on ONE representative document per publisher (`REPRESENTATIVE` in `common/tests/guidance_support.py`), plus the mutation nets, the ingest and gateway envelope contracts, the publish check and the invariants tests. CI does not install poppler, so the independent poppler word-order check and the guidance-ingest tests (which run it) are in the `documents` tier; run `-m documents` locally after any change to guidance parsing.
  - *Document verification* (`-m documents`): proves a document's JSON correct and complete. Run it when adding or re-checking a document: `.venv/bin/python -m pytest tests/ sources/ common/ -n auto -m documents` (or `-m "documents or not documents"` for both tiers). It holds every other registered document's run of the whole-document checks and the per-document test modules. The ingest-time checks themselves (`scripts/ingest_guidance.py`, `check_uk_document`, the parser-loop skills) are unchanged and still run on every ingest.
  - `slow` (`-m slow`): an exhaustive repeat of a check the default run does once (every declared list of EBA/GL/2021/02, not one) and the default-scheme measurement (`tests/test_default_scheme.py`). Run when changing that code.
- **Network-hitting tests are deselected by default** via `pytest.ini`'s `addopts` (which also deselects `batch_end`, `documents` and `slow`). Run them deliberately with `-m network` / `-m fca_network`. (The EU live-fetch test is separately guarded by `LEXPARSER_LIVE_FETCH_TEST=1`.)
- **`batch_end`-marked tests are deselected by default** (`pytest.ini` addopts). `tests/test_skip_budget.py::test_script_runs_clean_on_this_tree` re-runs the whole suite in a nested pytest, so it is not part of per-change runs; run it once at the end of a batch of changes with `.venv/bin/python -m pytest tests/test_skip_budget.py -m batch_end` (a command-line `-m` replaces the addopts one, so this selects only `batch_end` tests).
- Conflict-marker check: `.venv/bin/python scripts/check_conflict_markers.py`; enable the tracked pre-push hook once per clone with `git config core.hooksPath .githooks`.
- **Public repo: publish check.** `scripts/check_publishable.py` blocks any commit that adds downloaded law or output (`source_documents/`, `output/`), a PDF outside the EBA/ESMA fixtures, anything but the README in the FCA guidance or JMLSG fixture folders, a `.env` file, or a likely secret. It checks every commit in the push or PR, because deleting a file later does not remove it from public history. It runs in the pre-push hook and in CI. CI skips the install and test run when a change touches only `.md` files (no test reads one); the publish and generated-copy checks still run, so the required `test` check still reports. Never bypass it (`--no-verify`); if it fires, remove the file from the commits (rewrite the branch) before pushing.

**Defined terms.** Each EU regulation's own glossary is extracted and tagged wherever used (`sources/eu/definitions.py` + `common/tagging.py`). A generic use of a defined word can be tagged; this is an accepted, documented limitation. A missing Definitions article (normal for secondary legislation, which inherits definitions from its parent regulation) is a legitimate zero-definitions case, not an error. `Paragraph` and `Point` carry a `trailing_text` field for closing text that follows a point-list table, so it is not glued onto the lead.

**`output/` is regenerable working data, not a source of truth.** Every file under `output/` is a cached parse of the corresponding source document, never hand-edited, and stale the moment the parser code that produced it changes. `scripts/regen_eu_outputs.py`, `scripts/regen_uk_outputs.py` and `scripts/regen_se_outputs.py` (and `regen_nl_outputs.py` for Dutch) unconditionally rewrite every EU, UK and Swedish output file respectively; run the matching one after any change to `common/` or that source. Stale outputs drift unnoticed and produce wrong conclusions when read, so treat any claim about output content as unverified until it has been regenerated and re-checked, not read off disk.

## UK legislation (`sources/uk/`, see `sources/uk/README.md`)

Converts UK statutory instruments and Acts from legislation.gov.uk's CLML XML into the same shared JSON shape `sources/eu` emits. Entry point: `scripts/ingest_uk_cli.py <url or id>`. Fetching needs no browser: legislation.gov.uk serves `data.xml` with a plain 200 (`sources/uk/fetch.py`, stdlib `urllib` only, for both `uksi` and `ukpga`).

Validated instruments: Payment Services Regulations 2017 (`uksi/2017/752`), Electronic Money Regulations 2011 (`uksi/2011/99`), Money Laundering Regulations 2017 (`uksi/2017/692`). Primary legislation (Acts such as `ukpga/2000/8` and `ukpga/2018/12`) is supported too.

> **Citing provisions.** Read the `label` field. The dataclass names
> (`Article`, `Paragraph`, `Point`, `Annex`) are EUR-Lex-flavoured and are
> *not* the legally correct words for
> UK material — what this codebase calls an `Article` is a *regulation* in a
> UK statutory instrument and a *section* in a UK Act. `label` carries the
> correct citation for every jurisdiction (`"regulation 5(1)(a)"`,
> `"section 21(2)"`, `"Article 5(1)(a)"`). Never build a citation from the
> class name.

**Verification strategy: mechanical invariants as the primary gate, not LLM QA.** `common/invariants.py`'s `check_uk_document` runs after every parse: provision counts reconcile against the source's own declared totals (excluding BlockAmendment-quoted provisions: CLML wraps text amending *another* instrument in `<BlockAmendment>`, and the quoted provisions inside it are full P1/P2/P3 elements the raw count includes but this instrument's output must not), every id is present and unique, every glossary term carries definition text rather than falling back to the bare term, every amendment note resolves to something non-empty, and every provision's parsed text is verified against its source subtree both for invented content and for silently dropped spans. The text-integrity check is the strongest: count-only checks pass documents that contain real content loss.

**What a clean invariant run does NOT prove:** exact byte match to source. Documented blind spots: the text-integrity check treats `;`/`|` as untrackable separator boundaries, so corruption landing exactly on a separator is invisible to it; a narrow class of word-for-word substitution where every substituted word already occurs elsewhere in the same subtree can pass both the no-invention and no-omission directions simultaneously. Read a clean run as "no invention, no dropped run, no wholly silent unit, within what these checks know how to look for", not "verified correct". It is a stronger bar than count reconciliation, but a bar, not a guarantee: treat it like a strong regression suite, not a formal proof.

**Known limitations:** table row/column structure inside a schedule is flattened into `" | "`-separated text rather than preserved as structured rows and columns (a scope-limiting decision, reversible if a document shows tables need first-class structure). A deliberate fail-loud `NotImplementedError` at Body level (naming the offending tag and nearest id-bearing ancestor) fires if the walker meets a document shape it does not handle, rather than silently dropping content. Point-in-time versions are supported (`--date YYYY-MM-DD`, whole instrument, stored as `<slug>@<date>`; see `sources/uk/README.md`). Out of scope: pre-1988 PDF-only legislation, Northern Ireland/Scotland-specific document classes.

**UK regulation loop:** `.claude/skills/uk-legislation-parser-loop/SKILL.md` encodes the fetch → parse → invariants-as-primary-gate → trap-pattern check → record discipline for adding any new UK statutory instrument or Act. It differs from the EU loop because the UK side's verification has no LLM QA fan-out equivalent.
**UK querying:** UK documents are queried through the `gateway/` gateway (`gateway.cli ... --source uk`), not `common/query.py` (EU-only by design, see its docstring) or a UK-specific module. See `.claude/skills/uk-query/SKILL.md` for the reasoning and the per-Part multiple-definition-site behaviour `define` surfaces.

## EU secondary legislation, loops and fetching

The 37 MiCA secondary-legislation instruments are each small enough to be reviewed whole rather than sliced. `32024R1503` is `partial`: its Article 5 formula is an embedded image with no text alternative in the source, a content gap needing a product decision (accept or OCR), not a parser bug.
**Regulation loop:** `.claude/skills/eurlex-reg-parser-loop/SKILL.md` encodes the fetch → parse → QA fan-out → verify → record discipline for adding any new regulation.
**Querying:** `common/query.py` (`define`/`usages`/`search`, see `.claude/skills/eurlex-query/SKILL.md`) is the query interface over every top-level `output/*.json`. It does not index `output/secondary/` or `output/uk/`. Bulk tasks (such as the secondary-legislation import) should call `parse_recitals`/`parse_articles`/`parse_annexes` directly rather than `export.to_json()` if they don't need definitions tagging.

**Secrets:** `.env` is gitignored; never commit it. `FCA_HANDBOOK_API_TOKEN` (see the FCA Handbook API section below) is the one key required, needed only for `sources/fca/`.

**Fetching EUR-Lex pages needs a real browser.** Plain `curl`/`urllib` is blocked by an AWS WAF challenge (HTTP 202, empty body), and a spoofed User-Agent does not help. Drive Playwright (headless is fine): the browser solves the challenge and the document comes back with a 200. `sources/eu/fetch.py` does this.

## FCA Handbook API (`sources/fca/`)

A different shape from EU and UK: the FCA Handbook API (`https://api.handbook.fca.org.uk`) already returns structured JSON, so `sources/fca/` is fetch, cache and query, not a parser. Every source is a self-contained module, so client code, docs, tests and scripts all live under `sources/fca/`. The agent-facing skill sits at `.claude/skills/fca-handbook-query/SKILL.md` because Claude Code and Codex only discover skills at that path (mirrored to `.agents/skills/` for Codex, see "Instruction-file and skill generation" below).

Full reference: `sources/fca/README.md` (the official docs are gated behind login and thin).

**Citation lookup, one call, no tree walk.** `chapter_id` is derivable: `sourcebook.lower() + chapter_number` (letter suffix kept, no separator), so `COBS 4.12A.1` → `cobs4`. `sources.fca.lookup.lookup()` uses this directly, cache-first. `sources/fca/scripts/lookup.py "COBS 4.12A.1"`.

**Scope.** Any user with an `FCA_HANDBOOK_API_TOKEN` can reach the whole Handbook. The default crawl scope (`sources/fca/scope.py`, synced by `sources/fca/scripts/sync.py`) is COBS 4 and all of CASS; `output/fca/cobs/cobs4.json` is the fixture the FCA tests run against. Widen the scope in `scope.py`, or crawl a chapter (`crawl_chapter`) or a whole sourcebook (`crawl_sourcebook`). The README's "Full Handbook mirror" section is the playbook for the whole Handbook; it is slow, so run it deliberately.

**Uncached citations.** `sources.fca.lookup.lookup()` and `validate.check_citation()` read the cache first, then call the live API and cache that one chapter. The gateway does not: `get` and `validate` return `not_cached` with a hint to run `ingest` for that citation (which crawls and caches the chapter), and `search` covers cached chapters only.

FCA *guidance* PDFs (FG/PS/CP) are a different source, `sources/fca_guidance/`, not part of this module.

**Known API quirks:** an unknown `chapter_id` returns `400`, not `404`; a past `timeline_date` returns `422`, not `400`. `sources.fca.lookup.lookup()`'s tree-walk fallback triggers only on `FcaNotFound`/`FcaInvalidRequest`, deliberately not the base `FcaApiError`, so an auth, rate-limit or server error propagates instead of becoming a misleading "not found". Same discipline in `validate`: a real API failure raises rather than reporting `exists: False`.

**Querying:** `sources.fca.query.search()` is FTS5 over whatever is cached under `output/fca/`, deliberately separate from `common/query.py` (which assumes the EU/UK recital/article/point tree; FCA's cache is a flat per-chapter provision list).

**Validating an agent-produced citation or quote:** `sources.fca.validate.check_citation("COBS 4.12A.1", quote="...")` checks existence and, if a quote is given, that it is a genuine substring of the real provision text (HTML-stripped, entity-decoded, whitespace-normalised). It catches hallucinated citations and misquotes.

Technical Standards and Glossary endpoints exist on the API but are not built into `sources/fca/`. The Glossary's `filter_by` param 500s regardless of value, an API bug; avoid it if you add glossary support.

## Sweden (`sources/se/`): third-party corpus, verification only

The one source that publishes **no** machine-readable structure: Swedish statutes come as an untagged text blob (both `rkrattsbaser.gov.se` and `data.riksdagen.se`) and Finansinspektionen's FFFS regulations are PDF only in both languages. There is no Swedish CLML equivalent, so provision-level structure is always *derived* by somebody's parser, never read off the source. That also removes the UK side's strongest tool: there is no `NumberOfProvisions` to reconcile against.

**Gateway.** `gateway/adapters/se.py` plus one line in `registry.py`. Verbs: `get`, `search`, `validate`, `ingest`. **No `define`:** Swedish statutes define terms but lagen.nu does not mark them up, so a glossary would have to be invented; the verb is omitted rather than answered emptily, as `sources/fca` does.

**Sweden is not a black-sheep jurisdiction in the schema.** The mapping needs only two optional `Article` fields beyond the shared schema (`in_force_from`/`ceases`, below). `sources/eu/tests/test_eu_regen.py`'s `NEW_KEYS` set is where such an addition is recorded. Everything else Swedish is carried by `label`, which exists so a jurisdiction's own citation form survives without renaming EUR-Lex-flavoured classes: a `paragraf` (§) is an `Article`, and `label` says "3 kap. 8 a §".

**The one behaviour a caller must know.** Consolidated Swedish text prints a provision TWICE when an amendment is pending: the version in force now (`ceases`) and the version replacing it (`in_force_from`), both under the same printed number, and in the source the future twin has **no id of its own**. Both are returned, each dated, and the future twin is keyed by its effective date so the pair stays addressable apart. Returning one silently would answer "what does 2 § say" with a date-dependent guess. This is the same id-collision case `common/invariants.py` documents for UK (`uksi/2011/99`); Sweden meets it on its first document.

**FFFS emit no `bilaga` nodes.** The form annex is a trailing run of top-level text after the last paragraf, and it is a large share of all FFFS text (93% of FFFS 2019:22). Everything after the last provision becomes a synthetic `Annex` (each `rubrik` opens an `AnnexPart`, so the form's section headings survive); text *between* provisions attaches as `trailing_text`. The adapter serves both, so `get`/`search`/`validate` see them. Gluing the run onto the last provision's `trailing_text` would misattribute a form to an unrelated § and hide it from the gateway.

**Provision-less documents are served.** Many FFFS (65 of 171) have no `paragraf` at all (whole regulations of allmänna råd). Their text is structured as the document's own body (`Annex.type == "text"`); preamble and transitional provisions are served as units; headings travel as `title`.

**The mapping invariant.** `common/invariants.py::check_se_document` requires every text-bearing node in the lagen.nu tree to appear in what the gateway adapter serves. It is containment, not counts, because text can exist in the export under a key the adapter never reads. It runs on every document `convert.py` and `ingest.py` write, reading the file back through the adapter, and fails the run otherwise. `redaktionell` (lagen.nu's own notes) is the one named exclusion. It cannot see reordering or duplication.

**Binding versus non-binding survives the mapping.** FFFS mix *föreskrifter* with non-binding *allmänna råd* under one numbering series, and most guidance blocks sit INSIDE a provision. Guidance is emitted as its own provision, typed `allmanna_rad` and cited through its parent (`Allmänna råd till 1 kap. 2 §`). `_paragraphs()` RAISES on any child type it does not recognise rather than filtering, because a quiet filter drops guidance text while every count still reconciles.

**Citation is two-level and both levels are addressable.** "1 kap. 2 §" is the whole provision, "1 kap. 2 § andra stycket" one sub-paragraph; a single-stycke provision collapses the two rather than emitting a duplicate. Section numbering restarts per chapter, but only a minority of statutes have chapters, so both the bare and chapter-qualified forms are normal.

**Scope is bounded by search cost, not disk.** `output/se/` holds the in-scope documents (all FFFS, every statute they are made under, and a seed of framework acts), not the whole mirror. The gateway rebuilds its FTS index in memory per call, deliberately, so a search cannot serve a stale answer; corpus size is therefore paid per query (about 0.3s for the converted scope against 13-15s for the whole mirror). The scope lives in `sources/se/scope.py` (statutes derived from `bemyndigande`, plus verified framework acts, needed because `bemyndigande` names the ordinance, never the act above it). `scripts/regen_se_outputs.py` is a thin wrapper over the converter so the scope is declared once. Widening is a one-line change, and out-of-scope documents still ingest on demand.

**Coverage.** About 99% of statutes and all FFFS map. The failures are parallel-language convention text (a treaty enacted with authentic English/French/Swedish side by side): these raise `UnmappedNode` and ingest returns `unsupported`, because a provision with no single authoritative language cannot be flattened to one without silently picking a version of the law. Graphics with no text alternative are dropped but **counted** in `graphics_omitted`, the same gap `sources/eu` records for 32024R1503.

**The corpus is third-party.** `sources/se/` consumes the structured corpus published by lagen.nu (the `ferenda` engine, BSD-2). It is not official and carries no authority: lagen.nu's own disclaimer says its reformatter *"kan också införa fel"* (can also introduce errors), and its text derives from a consolidated database that itself warns of errors. This is the same class of risk as our own parsers, not a lesser one, which is why it is cross-checked rather than trusted.

**Mirrored, not called.** `source_documents/se/{sfs,foreskrift}.ndjson.gz` are fetched once and treated as cached source documents, like a fetched EUR-Lex HTML capture. No runtime dependency on lagen.nu. Licence is clean for this scope: Swedish state legal text and agency decisions carry no copyright and reuse is encouraged; the volunteer-written `kommentar`/`begrepp` editorial sources are deliberately **not** taken. The mirror holds fewer FFFS than FI's own list (and nothing recent), so check FI's list before concluding a regulation does not exist.

**The cross-check.** lagen.nu tags every node with the source PDF `page` it came from, which allows a mechanical check without structural ground truth: take each provision's words and ask whether they appear on the page it claims, reusing `common/pdf_text.py`. It is **one direction only**: it catches invented, moved or mangled text, but cannot see a provision dropped entirely, and it checks lagen.nu's artifact, not our mapping of it (that is what `check_se_document` is for). Read a clean run exactly as `common/invariants.py` asks its UK result to be read: "no invented words, within what this check knows how to look for", not "verified correct". `sources/se/tests/` deliberately corrupts a real provision three ways and asserts each is caught, because a checker that reports nothing is indistinguishable from one that does nothing.

**Swedish is canonical; there is no English to lean on.** FI's English FFFS PDFs say on page 1 *"This translation is furnished for information purposes only and is not itself a legal document"*, cover only part of the in-force base regulations, and lag by about a year. SFS 2017:630 has no official English version, and Sweden runs no systematic translation programme. Nothing here machine-translates, and `document.language` is always `"sv"` so Swedish text can never be mistaken for English.

Full detail, including the mirror commands and the spot-check results: `sources/se/README.md`.

## Canada (`sources/ca/`, see `sources/ca/README.md`)

Federal Acts and regulations from Justice Canada's consolidated LIMS XML (`justicecanada/laws-lois-xml`, Open Government Licence - Canada), **English only**. Closest analogue is `sources/uk`: fetch, walker, glossary, historical notes as `Amendment`s, and a mechanical invariant as the gate. Entry point `scripts/ingest_ca_cli.py <B-1.01 | SOR/2002-184 | URL>`; `scripts/regen_ca_outputs.py` re-parses the cached XML. Fetching needs no browser: `sources/ca/fetch.py` resolves the repository head to a commit and reads the file from raw.githubusercontent.com at that commit, recording it in `document.source_commit`.

- **Language.** `document.language` is `"en"`; French is equally authoritative and not ingested yet (`authoritative_languages` says so). Never present the English text as the only authoritative one.
- **Citing.** Read `label`: "section 5(1)(a)(i)" for Acts and regulations alike, `section 2, definition of “bank”` for a definition, "Schedule II" for a schedule. The shared class names are not Canadian words.
- **Schema.** Canadian marginal notes and statuses live in `sources/ca/schema.py` subclasses (`CaArticle`/`CaParagraph`/`CaPoint`: `title`, `status`), not in `common/schema.py`, so other jurisdictions' output is unchanged.
- **Repealed and not-in-force provisions are kept, never dropped or merged.** `status` is `"repealed"` (the "[Repealed, ...]" stub stays as text), `"not_in_force"` (`in-force="no"`, or a future `lims:inforce-start-date`, also held in `Article.in_force_from`) or `""`. The gateway serves `status`/`title`/`in_force_from` on every unit: check `status` before quoting a unit as current law. Quoted text of not-yet-in-force amendments (`<AmendedText>`) is a labelled "[quoted text]" point inside the "Amendments not in force" schedule, never in the body or glossary. Glossary entries are real definition sites only (a cross-reference such as "the definition foreign bank in section 2" is not one) and carry `status` ("repealed" definitions stay, marked, and tag nothing).
- **Verification.** `common/invariants.py::check_ca_document` is order-sensitive node-by-node word-SEQUENCE containment in both directions (served nodes must also come in source document order), schedules compared node by node (part title/trailing/notes, then one record per item, nested point and table row), every CALS table cell checked in order against the structured `tables`, plus counts, unique ids, non-empty definitions and statuses. Read a clean run like the UK one ("no dropped, invented, moved or reordered words per node", not "verified correct"). Blind spots: nesting level (a node moved to another parent at the same document position), word order inside one quoted `<AmendedText>` block relative to its children, identical siblings exchanged, and any error in the XML itself. `sources/ca/verify_html.py` cross-checks sections against the official Justice Laws HTML page (documents tier) but is NOT yet run: the site serves scripted clients a Cloudflare challenge (see README).
- **Tables.** `CaAnnexPart.tables` (`sources/ca/schema.py`) holds each CALS table as `header_rows`/`rows` of cell strings with `spans` (colspan/rowspan); the flattened `" | "` row items remain for search/validate. The gateway serves it as `table_row` on each row unit.
- **Known limits.** Row-level in-force dates inside a table are not carried; only the current consolidation exists (no point-in-time: whether Justice Laws offers previous versions as XML could not be checked, see README); federal only (securities and OSFI/FINTRAC guidance are separate sources). The source's own typos are reproduced (the Bank Act prints "abona fide").
- **Tests.** Default run: `sources/ca/tests/test_ca.py` (one committed slice, in memory). `-m documents`: `sources/ca/tests/test_ca_documents.py` over every cached document. The fixture is OGL-Canada text, allowed by the publish check (only PDFs, `source_documents/` and `output/` are blocked).

## Netherlands (`sources/nl/`, see `sources/nl/README.md`)

Dutch national legislation from the Basis Wettenbestand (BWB, wetten.overheid.nl), **in Dutch**, handled like Sweden on language (`document.language` is `"nl"`, nothing translated, no `define`) and like UK on parsing (structured XML walker, mechanical invariant as the gate). Entry point `scripts/ingest_nl_cli.py <BWBR0020368 | Wft | URL> [--date YYYY-MM-DD]`; `scripts/regen_nl_outputs.py` re-parses the cached XML. Fetching needs no browser: the SRU service (`zoekservice.overheid.nl`) names the toestand, `repository.officiele-overheidspublicaties.nl` serves it.

- **Versions.** A toestand is keyed by geldigheidsdatum + zichtdatum; we always send zichtdatum = today, geldigheidsdatum = today or `--date` (stored as `<BWBR>@<date>`). `document.toestand` records which toestand was served (validity and zicht periods, id, URL). A date BWB holds no toestand for is `not_found`, never today's text.
- **Citing.** Read `label`: `artikel 3:17a, tweede lid, onderdeel b`. Numbers are strings (`3:17a`, `2:3.0b`). Ids use `/`. Every served label is unique within a document (checked): definitions are cited by term (`artikel 1:1, onder "aanbieden"`), unnumbered text by counted place (`tweede alinea`, `tabel 1`, `ongemarkeerd onderdeel (positie 2)`: positions, not printed numbers), a repeated article number by date (`artikel 3:267d (vervallen per 2019-01-01)`). `vervallen` articles carry `ceases`.
- **`status` on a unit must be read before quoting.** `vervallen` articles are kept as "Vervallen" stubs; `nog_niet_in_werking` articles are in the consolidation but not yet in force (`in_force_from`).
- **Definitions are not extracted.** Terms are italic `nadruk` text with no definition marker, so a glossary would be guessed; `define` is omitted, definitions are served as ordinary units.
- **Verification.** `common/invariants.py::check_nl_document` compares the ordered word sequence of each source region (intitulé, aanhef, body, bijlagen, footnotes, closing) with what the gateway adapter serves, plus ordered numbering, counts and unique ids; it runs on every ingest and regen. Unknown elements raise `NotImplementedError` naming the tag and nearest `bwb-ng-variabel-deel`. Not proved: that a list sits under the same lid as in the source when the word order is unchanged; BWB's own consolidation.
- **Known limits.** Tables flattened (`" | "`); graphics counted not served; footnotes served as separate units with an inline `[noot N]` marker; only article-level amendment provenance. "Bpr" is claimed for the Besluit prudentiële regels Wft although BWB also uses it for the Binnenvaartpolitiereglement.
- **Tests.** Default run: `sources/nl/tests/test_nl.py` (one verbatim Wft slice, in memory). `-m documents`: `test_nl_documents.py` over every cached instrument. Skill: `.claude/skills/nl-legislation-parser-loop/SKILL.md`.

## Ireland (`sources/ie/`, see `sources/ie/README.md`)

Irish Acts and statutory instruments, English text. Two official sources: the Irish Statute Book (eISB, Office of the Attorney General: Acts as enacted and S.I.s as made, ELI URIs) and the Law Reform Commission's Revised Acts (administrative consolidations). Entry point `scripts/ingest_ie_cli.py <act/2010/6 | si/2018/6 | "S.I. No. 6 of 2018" | short title | URL>`; `scripts/regen_ie_outputs.py` re-parses the cache. Plain `urllib`, no browser. Licence: Oireachtas (Open Data) PSI Licence (CC BY 4.0).

- **Two walkers.** Acts: `xmlact.py` over the eISB/LRC XML (`legislation.dtd`: id-keyed `<sect>`, subsections derived from leading "(1)" markers; LRC `<?change type=...?>` spans become `Amendment`s, type taken from the F-note's verb). S.I.s: eISB serves NO XML for S.I.s, only flat HTML with no structural markup, so `sihtml.py` derives the whole structure from text markers ("PART 1", "N. (1)", "(a)", "(i)"); this is the riskier path.
- **Versions, never silently current.** S.I.s are `version: "as_made"`: Ireland publishes no consolidation of S.I.s anywhere, so later amendments are not reflected. Revised Acts carry `updated_to` and `authoritative: false` (the LRC disclaims accuracy); the as-enacted text is the official one (`act/2010/6@enacted`). The gateway warns on both.
- **Citing.** `label`: "section 25(1)(a)" (Acts), "Regulation 5(1)(a)" (S.I.s, capitalised as Irish S.I.s print it).
- **Source repairs.** Where eISB's HTML/XML has a typo the official PDF does not (`vis--vis`, "25st", glued "(i)the", a stray ">"), the text is corrected from the PDF and every change is recorded in `document.parse_notes.source_repairs`; the gate re-derives the list. Typos with no PDF counterpart are kept.
- **Quoted amending text** (text an amending instrument inserts into another one) is served under the amending provision, never as this instrument's provisions or glossary entries (same rule as UK `BlockAmendment`).
- **Verification.** `check_ie_document` (`sources/ie/invariants.py`): Acts against their XML (every TOC section once, two-way text containment, unique ids, amendment type/note agreement counted), S.I.s by block tiling against the HTML, their own contents list and the eISB PDF text, plus numbering continuity, no bare "and"/"or" units, no empty nodes. Not proved: nesting depth when the word order is unchanged.
- **Ambiguous titles.** "Data Protection Act 2018" is also a UK Act. A bare title still resolves to Ireland (`AMBIGUOUS_TITLES` in `resolve.py`), and every answer from that document carries a warning naming the UK Act.
- **Tests.** Default run: `sources/ie/tests/test_ie.py` (committed slices of eISB XML/HTML, CC BY). `-m documents`: `test_documents.py` over every cached document. Skill: `.claude/skills/ie-legislation-parser-loop/SKILL.md`.

## Australia (`sources/au/`, see `sources/au/README.md`)

Commonwealth Acts and legislative instruments (including APRA prudential standards and the AUSTRAC AML/CTF Rules) from the Federal Register of Legislation. Entry point `scripts/ingest_au_cli.py <C2006A00169 | F2025L01026 | register id | title | URL> [--date YYYY-MM-DD]`; `scripts/regen_au_outputs.py` re-parses the cache.

- **Fetch.** The Register's public OData API (`api.prod.legislation.gov.au/v1`, no key) gives titles, versions and files but no provision structure. The parse target is the Word (.docx) compilation, whose OPC paragraph styles are semantic (`ActHead2-5`, `subsection`, `paragraph`, `paragraphsub`, `Definition`, `Penalty`, `notetext`, `ENote*`); stdlib `zipfile` only. Prudential standards (`apra.py`) have no semantic styles and use automatic Word numbering, which `docx.py` computes.
- **Versions.** Point in time via the API's `asat` (`<id>@<date>`). Multi-volume compilations (Corporations Act and Regulations, 7 volumes each) are read as one document; a missing volume fails loudly (`MissingVolume`).
- **Authority.** The Register authorises the PDF, not the Word file, so `authoritative` is false and `pdf_is_authorised` is recorded. `has_commenced_unincorporated_amendments` means the latest compilation is NOT the law today; the gateway warns.
- **Citing.** `label`: "section 12A(1)(a)(i)"; instruments use their own unit noun (rule "9-4(3)", APRA "paragraph 21(a)"). Notes, examples and penalties stay on their provision, typed; simplified outlines are served typed as non-operative.
- **Verification.** `sources/au/invariants.py`: sections against each volume's own contents list in order, no section lost or duplicated at a volume boundary, two-way text containment between the .docx paragraphs and what is served (counted exclusions: contents, endnotes, headers), schedule and body headings checked against what is served, unique ids, no empty-key point parenting labelled points. Endnote amendment history becomes `Amendment` provenance where it names a provision still in the text; the rest is counted.
- **Licence.** The Register states Creative Commons; the exact terms could not be confirmed (JavaScript page), so no fixture is committed.
- **Tests.** Default run: `sources/au/tests/test_au.py` (synthetic .docx built in memory). `-m documents`: `test_documents.py`. Skill: `.claude/skills/au-legislation-parser-loop/SKILL.md`.

## The gateway (`gateway/`)

`gateway/` is the front door for every source in this repo — the
recommended way in for a new caller. The per-source entry
points (`scripts/ingest_cli.py`, `scripts/ingest_uk_cli.py`,
`sources/fca/scripts/lookup.py`, `common/query.py`) also work. Full reference: `gateway/README.md`. Agent-facing skill:
`.claude/skills/lex-gateway/SKILL.md`.

Five verbs (`get`, `search`, `define`, `validate`, `ingest`), one
response envelope (`status`/`source`/`provisions`/`document`/`result`/
`error`/`hint`, always all seven keys, never raises), one CLI
(`.venv/bin/python -m gateway.cli <verb> ...`). `ingest` is the only verb
with side effects.

**The adapter protocol.** Each source in `gateway/adapters/` (`eu.py`,
`uk.py`, `fca.py`, `se.py`, `nl.py`, `guidance.py`, `ca.py`, `ie.py`, `au.py`) exposes the same small surface: `NAME`,
`CAPABILITIES` (a frozenset of which verbs it answers), `documents()`,
`resolve(ref)`, `document(document_id)`, `provisions(document_id)`,
`ingest(ref, force=False)`, plus `definitions(document_id)` for
whichever adapters declare `"define"` in `CAPABILITIES` (currently
`eu.py`, `uk.py`, `ca.py`, `ie.py` and `au.py`; `fca.py` has no Glossary endpoint, so it
omits both `"define"` and `definitions()`). It's a duck-typed
protocol, not a formal `ABC` — nothing enforces the shape beyond the
registry importing and calling it directly.

**The registry (`gateway/registry.py`) is deliberately a hand-written
dict** (`eu`, `uk`, `fca`, `se`, `guidance`, `ca`, `nl`, `ie`, `au`), not a plugin protocol —
no entry-point discovery or dynamic import.

**Jurisdiction on every answer.** `gateway/schema.py::response` stamps `jurisdiction` on every provision any verb returns (`JURISDICTIONS`, guidance by issuer), and `list_sources` reports it per source, so a caller never infers it from a source code or a short title. A new source must add its entry (a contract test enforces it).

**Guidance** (`gateway/adapters/guidance.py`) reads cached EBA, ESMA, FCA and JMLSG guidance
from `output/guidance/<issuer>/`; a new publisher is one line in its `PUBLISHERS` table. A paragraph citation includes its points;
results carry legal weight, lifecycle status, title and legislation references extracted in document order. `resolved_document` means the act is cached but a
cited division is not modelled. Parent headings are served units (`h-<n>`; ids are stable citations). Guidance has no `define`.

**Adding a source means two things: a new `gateway/adapters/<name>.py`
implementing the protocol above, plus one line in `registry.py`'s
`ADAPTERS` dict.** Update selection and metadata handling if the new source needs them.

**The source packages are unaware the gateway exists.** The gateway reads
their cached output (`output/*.json`, `output/uk/*.json`,
`output/fca/*/*.json`, `output/se/`, `output/guidance/`) and calls their
`ingest`/`resolve` entry points; it adds a layer on top and does not
duplicate their logic. Change how a source parses or fetches in that
source's package; the gateway picks up the result the next time it reads
the cache.

## Instruction-file and skill generation

`AGENTS.md` is generated from this file — do not hand-edit it. This
file (`CLAUDE.md`) is the hand-edited source. To change the contract:
edit `CLAUDE.md`, run `python3 scripts/gen-agents.py`, and commit both
files together (`python3 scripts/gen-agents.py --check` verifies
freshness without writing). Claude Code
and Codex read the same content; add a labelled
`<!-- harness:claude -->`/`<!-- harness:codex ... -->` block (see the
script's own docstring) the first time a passage genuinely needs to
differ, rather than forcing the two files apart by hand. CI checks that `AGENTS.md` is up to date.

`.agents/skills/` mirrors `.claude/skills/` byte-for-byte so Codex (or
any agent that reads `.agents/skills/` natively) discovers the same
skills Claude Code does. `.claude/skills/` is the hand-edited source —
after adding or editing a skill, run `python3 scripts/mirror-skills.py`
(`--check` to verify without writing). Every skill lives at this
top-level path, never nested inside a `sources/<name>/` folder — Claude
Code and Codex only discover skills at the conventional root.
