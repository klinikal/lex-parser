# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Added

- UK documents report the publisher's unapplied effects (#191): amendments legislation.gov.uk has recorded but not yet folded into the revised text. Each sits on the unit it affects as `unapplied_effects` (affecting instrument and provision, type, in-force date, `in_force` / `pending` / `undated`), and the document has an `unapplied_effects` summary with counts and the effects that name no provision or a provision not in the text. Re-run `scripts/regen_uk_outputs.py` to populate it.
- Document facts gain `unapplied_effects` (UK: the counts, only where the publisher lists any) and `fetched_at` (FCA: the day the chapter was fetched), so a caller can ask which documents have amendments in force and not yet in the text, and LexHub can date each chapter (klinikal/lex-hub#143). Undo: revert; the index rebuilds itself.

### Changed

- Dependency updates: `mcp` 1.28.1 to 1.30.0 (clears five published advisories), `pytest` 9.1.1 to 9.2.0, `pytest-xdist` 3.8.0 to 3.9.0. `pypdf` 6.14.2 to 6.16.1, the newest version found to read the committed PDFs identically; it still has 27 published advisories (was 33). From 6.17.0 the text read changes (7.2.0, the first version clear of all of them, left three guidance documents unable to build); see the next entry. Undo: revert.
- `pypdf` 6.16.1 to 7.4.2 (#203), clearing those advisories. It spaces words better, so nearly every split-word repair the EBA and ESMA layouts declared was dead and is removed, and a few footnote hints and declared lines changed spacing. On the 29 committed EBA and ESMA documents, unit ids, labels, counts and order are unchanged and three served strings differ in spacing only; `text_sha256` and the recorded `word_repairs` change, and EBA GL 2024/11 records four more `wrapped_hyphens`, all kept. The 40 FCA and JMLSG documents, whose PDFs are not committed, regenerate identically. Regenerate guidance outputs with `scripts/regen_guidance_outputs.py`. Undo: revert and re-run it.

### Fixed

- UK provisions are no longer flagged as out of date for amendments that will never be applied (klinikal/lex-hub#143). legislation.gov.uk marks some listed amendments as not needing to be applied, usually because the amending provision was revoked before it took effect; these were counted as `in_force` and put on the provision. They are now on no unit and in no count, and are listed for the document in `unapplied_effects.not_to_be_applied` with the publisher's note. Re-run `scripts/regen_uk_outputs.py`. Undo: revert and re-run it.
- The FCA bulk load no longer stops when the API sends two dated versions of one provision (DISC 2A.2.1 on 2027-01-01): it keeps the later one and names the other in the report and in `_meta.superseded_versions`. Any other repeated name still stops it.
- A dated UK version (`<slug>@<date>`) has its unapplied effects judged on its own date, not the day the output was generated (#194): an amendment that commenced after the version date is `pending` on it, no longer `in_force`. `unapplied_effects.as_at_basis` says which date was used. Undated documents are unchanged. Undo: revert this change and re-run `scripts/regen_uk_outputs.py`.
- Three UK documents ingest (#195): `ukpga/2002/29` (Proceeds of Crime Act 2002), `ukpga/2000/11` (Terrorism Act 2000) and `uksi/2019/855` (Russia sanctions regulations). Each publisher oddity is tolerated only in the shape seen and is recorded in the output; see `sources/uk/README.md`. New: a document-level `unresolved_commentary_refs` (only when present); Terrorism Act Schedule 9 Part I "Notes" paragraphs are labelled `Schedule 9, Part I, “Notes”, paragraph 1`; the repealed paragraphs of Proceeds of Crime Act Schedule 1 take their number from the id. No unit id and no existing document's output changes.
- A `202` bot-challenge answer from legislation.gov.uk (`x-amzn-waf-action: challenge`) now fails with an error that says so, not a generic fetch failure.
- `scripts/compare_fca_held_vs_live.py` saves after every chapter and resumes with the same command; a chapter that errors is named in the report and retried next time instead of ending the run, and an unfinished report says INCOMPLETE. `--sourcebooks DISP` now includes its appendices, schedules and transitional provisions, and a code with nothing held is an error.

## [1.6.0] - document facts, pending statuses, annex labels, December clean-up

### Added

- Document facts in the index for EU, UK, guidance and FCA documents (#156, #171): `get` returns them as `document.facts`, and `sources --source <name>` and `catalogue` list them. Each key is present only when the source states it. EU: `celex`, `act`, `title`, `date`, `source_check`. UK: `title`, `type`, `made`, `laid`, `coming_into_force` as stated, the ISO forms `made_date`, `laid_date`, `coming_into_force_date`, `enacted_date`, plus `valid_date`, `source_url` and the derived `all_provisions_repealed`. Guidance: title, reference, issuer, type, weight, lifecycle status, `published` and `updated` with their precision and basis, `applies_from`, `responses_close`. FCA: `title`, `sourcebook`, `timeline_date`. **`get` contract change:** `document` is now `{"facts": ...}` on every call for these sources, where it was `null` below document granularity. An existing index re-indexes by itself.
- EU annex items have labels a person can cite (#156): 597 units across eight documents carried their internal id as the label; the label is now the annex, the Part, Section and headings the document prints above the item, and the point as printed, for example "Annex III, SECTION A, Disorderly trading conditions, point 3". A dash item is "unnumbered item (position N)". Annex items also carry the printed `marker`. No unit id changed. The EU gate rebuilds each label from the source with its own reader and fails on a dropped heading. Regenerate: mica, 32017R0565, 32024R2902, 32014L0065, 32025R0299, 32025R0292, 32015L2366 (and `psd2`), 32025R1126.
- Plain names for the payments Approach Document: "Approach Document", "FCA Approach Document", "Payment Services Approach Document", "payments approach document", "PSRs Approach Document" and "Payment Services and Electronic Money Approach Document" resolve to it, with or without a pinpoint ("Approach Document 10.7"). A second held document claiming a name would make the answer `ambiguous`.
- A search confined because the query names a held document says so in the hint and says how to search every document.

### Changed

- **The payments Approach Document has its own id, `fca-payments-approach`** (#165). It was registered as `fca-fg17-6` with reference "FG17/6", a number the PDF does not print and which belongs to a different FCA paper. The old id still resolves, with a hint naming the document and the new id. A lookup of "FG17/6" answers not held (`result.reason` `not_held`) and names the Approach Document's id in the hint. Paragraph ids and labels are unchanged. Regenerate the output under the new id and remove `output/guidance/fca/fca-fg17-6.json`.
- UK: a sub-unit carries `amended_pending` only when its own text changes; it no longer inherits it from its parent (#169). `repealed`, `prospective`, `repeal_pending` and `insertion_pending` still inherit. An item that is only the replacement wording of a pending substitution is `insertion_pending`: this flags six units that were served with no warning or the wrong one (FSMA s 131AB(1) and s 347(8A), Financial Promotion Order art 2(1)). The UK gate checks the flag against the source in both directions. Regenerate the UK outputs.
- A name followed by a pinpoint is split for names of up to 12 words, so a long order title with an article number resolves ("Financial Services and Markets Act 2000 (Regulated Activities) Order 2001 article 60").

### Fixed

- A guidance re-ingest that fails (download, gate or error) keeps the file being served and reports `kept_existing`; the failing parse goes to `_failed/`. It used to delete the served file (#175).
- EU ingest of an act already held under a short name refreshes that file and no longer writes a second copy under `ondemand/`; `get` warns when one act is cached under two ids (#156). Remove `output/ondemand/32015L2366.json`, the duplicate of `psd2`.

## [1.5.1] - FG26/4, December 2026 version

### Changed

- FG26/4 is the FCA's December 2026 version (#166): 6.3, 6.8, 6.10, 7.5 and the template tables changed; no id did. The FCA serves only the new file and the March one no longer passes the gate, so fetch the PDF again (`python -m gateway.cli ingest "FG26/4" --force`) before regenerating guidance.
- `scripts/ingest_guidance.py` parses each document once instead of twice (#178).

### Fixed

- A fetched FCA or JMLSG guidance PDF and its fetch record are written through a temp file and rename, like every other source, so an interrupted write cannot leave a damaged file (#167).
- `python -m gateway.cli --help` names every source and guidance publisher (#177).

### Internal

- Guidance code tidied, with every guidance output byte-identical before and after (#138): the EBA, ESMA, FCA and JMLSG fetch and ingest flow is one implementation (`common/guidance_fetch.py`, `common/guidance_ingest.py`, #174); the end of the guidance gate is ten named checks (#173); `common/xref.py` is now `gateway/xref.py`, and a test stops `common/` importing from `sources/` or `gateway/` (#177); eight FCA tests that repeated an EBA test are gone (#176); three guidance gate checks that no CI test reached now have one (#179).

## [1.5.0] - thirteen more FCA papers

### Added

- Thirteen more FCA papers: FG20/1, FG21/1, FG23/3, FG26/10, PS19/3, PS19/22, PS23/6, the consultations GC26/7 and GC26/9, two Dear CEO letters (5 March and 7 October 2024), the February 2025 payments portfolio letter and the March 2026 payments priorities report. All are tagged, with one new topic, `financial-promotions`.
- Diagrams in FCA papers are said, not scrambled (`FcaLayout.figures`, `extract.Figure`): a flow chart, decision tree or timeline whose meaning is in its arrows is left out of the served text (counted as `extraction.excluded.figure_lines`, its words recorded as removed text) and described instead. The paragraph that holds the caption gains a `figures` entry (`caption`, `pdf_page`, `reproduced: false`, a short `description` written by lex-parser, 200 characters at most, a note that it is ours and not the FCA's, and a `source_url` to the PDF page); the description is never part of `text`, so the quote checker does not pass it as the FCA's. The gateway carries the key. The gate rejects a declared figure whose caption is not found. First applied to PS19/22 (Figure 1), PS23/6 (Figures 1-3), FG21/1 (Figures 1-2, replacing its loose-letter declaration) and FG26/10 (the two charts). Every other unit, id and label of these papers is unchanged. Then to the papers already held: CP26/37 (Figures 1-3), FG26/3 and FG26/4 (flow charts held as images, which were missing from the text without a word), FG26/7 (the branch-model chart), PS21/3 (the timeline), PS26/11 (the icon matrix on p65), PS26/12 (Figure 1), PS26/13 (the p72 timeline) and FG17/6 (the close-links diagram and Figures 1-4; Figures 2-4 keep their box text, which reads in order). Their other units, ids and labels are unchanged too.
- Topic groups for guidance (`common/guidance_topic_groups.json`): each guidance document lists the other papers on the same subject under `document.related`, newest first. It says nothing about which paper replaces another.

### Changed

- Table reader for FCA and JMLSG PDFs (`common/table_cells.py`, one cutter for both readers; `FcaLayout.read_tagged_tables` and `cell_order_pages`, `JmlsgLayout.read_tagged_tables`): a table is read cell by cell from the PDF's own table tags, each word going to the cell the marked content under it belongs to, so a wrapped cell no longer interleaves with its neighbour, whatever the gap between columns or where a centred label sits. It repairs the tables of FG17/6, FG21/1, FG22/5, FG26/3, FG26/4, FG26/6, FG26/7, CP26/37, PS19/22, PS23/6, PS25/12, PS26/2, PS26/9, PS26/10, PS26/11, PS26/12, PS26/13 and JMLSG Parts II and III (Part II 8.5 and the later risk tables, FG26/4 6.9, 4.12 and 4.13). FCG's good and poor practice boxes are read as one box across a page break. A documents-tier check (`common/tests/test_table_cells_documents.py`) proves each tagged cell of every FCA and JMLSG II/III table is served whole, in order and under its own column, figures and blank cells included; a cell's column is the one its tags give it. Ids and labels are unchanged except in JMLSG Part II: a table in 20.29 whose label cell was read as a heading and its tail as a unit of its own (`s-305.u54`, "Investment") is now one table in 20.29. The two retired numbers are not reused (`NumberingScheme.retired_positions`, `retired_unnumbered`), so every other id names the text it did.

## [1.4.0] - text checked against its source

### Added

- Forgiving terms (#93): `define` (and the term leg of `search(mode="auto")`) finds a defined term through a hyphen, space or case variant, a short or long form (`common/term_abbreviations.json`, exported data) or a small typo, says how in `result.matched`, answers several plausible terms `ambiguous`, and never a bare `not_found` (`result.reason` `no_term_match`, `result.nearest`, hint). FCA `not_searched` no longer says "only N chapters" once the whole Handbook (Glossary cached) is held; the FCA warning's chapter count no longer counts the Glossary.

- Common names and abbreviations (#92, with #102's `EMRs`, `PSRs`, `MLRs`): `common/instrument_aliases.json` holds them once (FSMA, MLR 2017, EMRs, PSRs, FPO, UK GDPR, DPA 2018, MiFID II, MiFIR, NIS2, EMD2, PSD 2 and the Swedish `betaltjänstlagen` family); lex-hub reads the same file. An alias, an exact title (a Swedish title without its SFS number too) resolves in `get`, `validate`, `search(document=)` and the citation leg of `search(mode="auto")`, so `get "MLR 2017 regulation 28"` and `search "FSMA 2000 section 19" --mode auto` reach the provision. `sources` lists the aliases of the cached documents. A cited provision whose act is not recognised is reported in `result.legs[0].unplaced` and `hint`; a query that names one cached act adds `result.names_document`.
- New status `ambiguous`: a name (title or abbreviation) carried by more than one cached document is never answered with one of them. `result.candidates` lists each (`source`, `document_id`, `title`, `jurisdiction`, `year`, `use`), `hint` shows how to choose, exit code non-zero. `get` and `validate` take `jurisdiction` (verb, CLI, MCP); `source` and the search filters choose too; an id is never ambiguous. MCP instructions and docstrings teach it.
- Topic tags for guidance (#90, wave 1): a controlled vocabulary (`common/guidance_vocabulary.json`: `instruments`, `firm_types`, `topics`), a `tags` field on the guidance registries (`GuidanceTags`: tags, `source_note`, one-line `about`), `python -m common.guidance_tags untagged`, and `document.tags` in each guidance output (regenerate to pick it up). Guidance provisions and search hits carry `tags`. `search` takes `topic`, `firm_type` and `instrument` (any id of a facet, all facets given; an unknown id is refused) and `result.facets` counts them. New read verb `catalogue` (CLI and MCP): the guidance held with reference, title, about and tags, filterable, plus the vocabulary. The MCP instructions now teach a four-step research path. All 56 guidance documents are tagged and a test requires it; the vocabulary grew to cover the crypto, SM&CR, resilience and market-abuse documents. `index.SCHEMA` is 7 (guidance units carry `tags`), so existing indexes rebuild once. Tags, `about` and the vocabulary are exported data (`document.tags`, `common/guidance_vocabulary.json`) for lex-hub to read. `scripts/regen_guidance_outputs.py` also writes the vocabulary to `output/guidance/vocabulary.json`; lex-hub reads `document.tags` in each guidance JSON plus that file. Four FCA outputs (CP26/37, FG26/3, FG26/4, FG26/7) were written from the hand-placed licensed fixtures, so their `retrieved_at` is null until fetched. A tag filter on MCP `search` replaces the need for `jurisdiction`. See `common/TAGGING.md`.

- Forgiving search (#93). `search(mode="auto")` now has seven legs: after `citation`, `phrase`, `all_words` and `prefix` come `embedded` (a citation written inside a question, "is MiCA Article 143 in force", answers as that citation; `result.cited_within`), `corrected` (a word held nowhere, 5+ letters, read as the nearest held word: one edit up to 7 letters, two beyond; `result.corrections`) and `any_words` (a ranked BM25 match on at least two of the rarer words, searched first inside the act the question names; `result.matched_on`, `result.named_documents`). The last three are labelled looser in `match_kind` and `hint`, and never run for a short query written as a citation. A double-quoted phrase inside a query is searched as that phrase. `result.unmatched_terms` lists words held nowhere. On the 66 comparison questions of #92, of the 22 that returned nothing, 19 now return a ranked, corrected or cited answer and 3 still return nothing, each with a reason and a hint. No schema change; the vocabulary is read from the FTS5 table the search already uses, so the index and `LEX_INDEX=off` give identical answers.
- Every `not_found` and `not_run` search carries `result.reason` (`only_common_words`, `filtered_out`, `not_held`, `provision_not_found`, `no_act_named`, `one_distinctive_word`, `no_token_match`) and a `hint` naming the next call; `filtered_out` adds `result.unfiltered` (total and facets without the filters). In the default mode only these keys are added to an answer that found nothing; every answer that found something is unchanged.
- Search defaults are written once in `gateway/defaults.py` (default mode, limit, what `auto` tries in order, what is searched with no filter, the ignored words, the reason codes); the gateway README ("Search defaults") and the MCP instructions quote it, and a test fails if either drifts.

- Short names for the Regulated Activities Order (#117): `RAO`, `RAO 2001`, `Regulated Activities Order` and `Regulated Activities Order 2001` resolve to `uksi/2001/544`, held in `common/instrument_aliases.json` next to the FPO entry, so `get "RAO art 9M"` reaches the provision.
- UK: a unit with an enacted but not yet commenced word substitution carries `pending_text` (the wording once it commences) and status `amended_pending`; `text` stays the wording in force. Definitions carry `status` and `pending_text` too, and an article title `pending_title`. `get` and search hits return the fields and `get` warns when a result holds `repeal_pending`, `insertion_pending` or `amended_pending` units (#128, #151).
- UK: `unextracted_definitions` on the document lists a defined term whose body could not be extracted; a non-empty list fails the gate (#128).
- Index: `refresh()` returns a result object (`ok`, `changed`, `failed`, `message()`); `ingest` reports `result.index` and a warning when the index could not be refreshed (#130).
- FCA Handbook: App, Sch, TP and Annex citations and hyphenated sourcebooks resolve; a chapter id that cannot be derived by rule is found in the cache (#119, #145). Ingest of a cached chapter reports `cached_as_of`.
- Publish check: wider key patterns, an entropy check on values assigned to key-like names (with a `publish-check: allow <reason>` marker for the entropy rule only), path rules anywhere in the tree and in any case, PDFs and archives detected by content, a 5 MB blob limit, merge commits scanned (#135). A `publish-scan` workflow checks every pushed branch.
- Skip budget: a floor on passed tests as well as the ceiling on skips; usable locally from a saved pytest output (#135).
- `common/atomic.py`: output and cache files are written through a temp file and rename (#133).
- Regen and ingest scripts share one runner: arguments are parsed before any work (`--help` no longer starts a regeneration), `--only <id>` and `--dry-run` on every regen script except guidance, a failing document is reported and the run continues, exit code 1 on any failure (#133).
- EU: a runtime gate (`sources/eu/invariants.py`): every parse is compared with its EUR-Lex source by an independent reader, word for word and in order, per recital, article, point and annex, before it is written; exclusions are structural and counted, and reported in each document as `source_check`. A failing parse returns `gate_failed` and is kept under `_failed/` (#148).
- EU: text printed between two lists of a paragraph is served as its own unit in print order (`<owner id>.cont_<n>`, `kind` `continuation`, label "<owner label>, continued"), no longer after the last list. Seven `-closing` ids are replaced by `.cont_1` ids (DORA Art 36(1), PSD2 Art 3(1)(l), MiFID II Arts 2, 4 and 58, 32025R1142 Art 6) (#148).
- `docs/engineering-rules.md`: the rules for changing parsers, gates, served text, errors and tests, each with the bug that led to it (#154).
- Mechanical checks for four of the engineering rules (`tests/test_engineering_rules.py`, #154): no output or cache file is written in `sources/` or `gateway/adapters/` except through `common/atomic.py`; a gate module imports nothing new from its own parser; every regen and ingest script goes through `scripts/_runner.py` and does no work at import; and in CI `scripts/check_new_skips.py` fails when a test starts to skip without fetched data (`tests/skip_baseline.txt` lists the ids that may).

### Changed

- The `any_words` leg ignores question and function words (English, Swedish, Dutch: `gateway/forgiving.py`, apart from the `not_run` list), answers only when two non-ignored words are in one provision, and sets `result.weak_match`; with one word left it is `not_found`, reason `one_distinctive_word`. The plain search is named `mode="plain"` (`"default"` is still accepted).
- MCP `search` defaults to `mode="auto"` (forgiving by default); pass `mode="plain"` for the plain search. The verb and CLI default is unchanged, so the recorded 1.3.0 calls are as before.
- `search(mode="auto")` answers `result.legs` with seven entries, not four, and a query that found nothing at all as typed may now answer through a looser leg (`status` `ok`, `answered_by` `corrected` or `any_words`). A `not_run` answer gains `result.reason`.
- A parse that fails its gate is not written where the gateway reads: UK, Irish, Canadian, Dutch and Swedish ingest run the gate first and return `gate_failed` (was `incomplete`, reported as ok); the failing parse is kept under `output/<source>/_failed/`. A failing re-ingest keeps the previously served file and says so (`kept_existing`) (#133).
- Gateway: an adapter read fault is status `error`, not `not_found`; a read fault in one document no longer loses the other legs of a search (`partial`, `result.skipped`); every verb returns an envelope for any input; a negative or non-integer `limit`/`offset` is an error; `search(limit=None)` is an error (#131).
- Index: the freshness stamp includes a per-source fingerprint of the code that produces the units (a parser or adapter change re-indexes that source without a manual schema bump) plus inode and ctime; a document that failed to index is remembered until its file or the code changes. Schema 9: one full rebuild on first use (#130).
- UK labels: schedule Part labels keep roman numerals in capitals ("Part II", was "Part Ii"); definition entries are labelled by their term (`…, “term”`), `definition N` only for an entry with no term, and no label ends in empty brackets. No unit id changed (#127).
- Swedish: repealed provisions and bare general-advice blocks carry their printed number (no "None §"); ids that contained "None" are replaced; "3 kap 1 §" without the dot resolves (#126, #109).
- Dutch and Australian undated caches are re-fetched after 7 days; offline, the stale cache is served with a warning (#133).
- Per-source gates for UK, Sweden, Canada and the Netherlands moved from `common/invariants.py` to `sources/<name>/invariants.py`; `common/invariants.py` no longer imports from `sources/` (#138).
- CI runs once per change (`pull_request` and pushes to `main`); the docs-only shortcut excludes Markdown that tests read (#115, #135).
- The `CLAUDE.md` word budget is 2225 (was 2200) (#154).
- The skip-count ceiling in `scripts/check_skip_budget.py` is replaced by the per-test baseline above; the floor on passed tests stays (#154).

### Fixed

- Citation forms (#122, fixes #120, #121): an explicit `provision` that is a bare number ("73ZA", "3") now resolves in `get` and `validate` to the instrument's own provision kind (article of an Order, regulation of Regulations, section of an Act, rule of Rules, `Article` of an EU act), as the same number inside the reference did; a schedule is never read from a bare number; two kinds holding the number is `ambiguous` with `result.candidates`; a number that matches nothing is still `not_found`. `SI 2026/1219`, `S.I. 2026/1219` and `SI 2026 No. 1219` (with or without a provision, in `get`, `validate`, `ingest` and the citation leg of `search`) resolve to `uksi/2026/1219`; `SSI`, `WSI` and `SR` resolve to `ssi`, `wsi` and `nisr`, never `uksi`; an instrument not held is `not_cached`. Ireland no longer reads `SI 2026/1219` as S.I. 1219 of 2026 (its year must be 19xx or 20xx). No index schema or exported data change; lex-hub ports the resolver changes (`sources/uk/resolve.py`, `sources/ie/resolve.py`) the bare-number step in `gateway/verbs.py`, and the `BARE_KINDS` constants in `gateway/adapters/uk.py` and `gateway/adapters/eu.py`.

- FCA Handbook citations at section or chapter level (#118; `BCOBS 2.3`, `SYSC 8.1`, `PRIN 2A.7`, `BCOBS 2`) were `not_found` though the chapter is held: the API names rules only, so no unit carried the section or the chapter. Each rule now carries its section and its chapter as `ancestor_refs`, so `get`, `validate` and the citation leg of `search` answer a section as its rules in reading order (8.1 never takes 8.10; `SYSC 8.1.-2`, `PRIN 3.2.1A`, `PRIN 3.2.2-A` belong to their section) and a chapter or its document id as the whole chapter under the usual limit rules. A section the chapter lacks stays `not_found`, and the hint lists the sections it holds (`search` reports it as `provision_not_found`). A `validate` quote on a section is checked across all its rules. Exact rule citations, with or without an R/G/E/D/UK suffix, answer as before. `index.SCHEMA` is 8, so existing indexes rebuild once. Not handled: sections of `App`, `Sch`, `TP` and Annex material, and `get "DISP App 5.1"`, which `derive_chapter_id` does not read.

- UK: schedule paragraphs inside a `PsubBlock` are kept (#116). The Regulated Activities Order (`uksi/2001/544`) Schedule 2 Part 4 wraps paragraphs (a) and (b) in a `PsubBlock`, which the CLML reader did not treat as a structural wrapper, so they were dropped and the ingest reported `incomplete`. `PsubBlock` is now a structural wrapper (`sources/uk/clml.py`).

- Guidance paragraphs by bare number (#102): `get "FG17/6 10.7"`, `get "FG17/6" provision="10.7"` and `validate` with either now resolve to paragraph id `p10.7`, as `p10.7` and "paragraph 10.7" already did (all four publishers: FCA, ESMA, EBA, JMLSG, on the index and JSON paths). The id is unique in a document, so the number is unambiguous; a bare number that is also an Annex or chapter paragraph is `ambiguous`, with the candidate ids, never a silent pick. A guidance `not_found` now carries a `hint` naming the forms. `validate` of a citation that matches nothing is now `not_found` (still `result.exists: false`), not `ok` with no provisions, and `validate "FG17/6 p10.7"` splits the reference as `get` does. The short names of #102 (EMRs, PSRs, MLRs) were already done in #92.
- With the UK and the Irish Act both cached, `get "Data Protection Act 2018 section 1"` answered `ok` from the Irish Act and `source="uk"` failed; it is now `ambiguous`, and `jurisdiction="uk"` returns the UK section. Recorded calls that used to pick silently and now answer `ambiguous`: a title or abbreviation shared by two cached documents (today only `Data Protection Act 2018`, `DPA 2018`, and `Proceeds of Crime Act 2002` where a UK and an Australian copy are both cached). Every other call that answered `ok` is unchanged.
- `define` accepts document and jurisdiction filters through the verb, CLI and MCP, preserving every distinct definition site in order. EU definitions use one canonical cache identity per act/version; duplicate slug/CELEX entries are removed. Search hits append source-provided `status`, `in_force_from` and `ceases` when known, across both read paths and all search modes (#95).
- FCA Handbook citations accept trailing R, G, E, D and UK type markers in `get`, `validate` and the citation leg of `search(mode="auto")`. A mismatched recorded type adds a warning while returning the same provision; matching types leave the answer unchanged. Exact cached labels take precedence, preserving lettered provision numbers; genuinely ambiguous exact/type readings warn (#94).
- EU on-demand outputs are now included in regeneration, so a stale explicitly ingested act cannot retain missing provision labels after the base acts are refreshed. CELEX and official-citation Article 10 lookups work after regeneration; an uncached EU instrument with a cached same-number Directive, Regulation or Decision names those alternatives in the hint without substituting them (#91).
- EU: text inside a wrapper `<div>` of a paragraph or annex is kept (MiCA Art 6(3) and Art 51(3) mandatory statements; the 32025R1126 Annex I form); the original-act walker raises on an element it does not handle (#125).
- UK: preliminary and explanatory-note text keep word boundaries and punctuation spacing (#106); a definition in a bare `<P>` is extracted (#128); old and new wording of a pending substitution are no longer run together (#128).
- Irish S.I.s: a line opening with a decimal is not a regulation heading; the revised and as-enacted texts of an Act no longer share a cache entry; repair offsets; a plural commencement list sets each provision's date (#129).
- FCA Handbook client: transient failures are retried with backoff, a bulk pull carries on past a failed chapter and stops after five consecutive failures; gateway ingest honours `force` and never replaces a bulk-loaded chapter with a plainer one; prune removes only chapters the tree no longer lists (#132).
- Index: a refresh that cannot take the write lock is reported and retried; two lookups use an index (definitions by document, unit extras) (#130).
- Guidance: a declared word repair that never applies fails the gate; six stale entries removed; an unreadable contents page is reported as such (#136).
- Speed: a PDF page's content stream is parsed once per document; Australian multi-volume Acts are loaded once; the tagger computes the longest term once per index; term canonical forms are cached; citation resolution reads the name table once per call and honours `sources` (#137, #131).
- Tests: the default suite no longer walks the whole corpus in three fixture sets (about 170 s to about 110 s); the contributor command keeps the default filters (#134).
- EU: MiCA Art 144 and 145 keep their quoted amending paragraph (new ids `144.002`, `145.002`); a second subtitle line of an article is part of its title (86 titles in 32017R0565) (#148).

### Removed

- `common/freshness.py`, `scripts/check_freshness.py` and their test (inert: the manifest they read never existed) (#138).

## [1.3.0] - search you can target

### Added

- `search` narrows by `document` (any reference `get` accepts), `jurisdiction` (a name or a short code such as `uk`, `eu`) and `issuer` (`eba`, `esma`, `fca`, `jmlsg`): verb arguments, repeatable CLI flags (`--document`, `--jurisdiction`, `--issuer`) and MCP tool arguments, one value or a list. They intersect with each other and with `source`, apply before `limit`, never widen (an unresolvable or uncached document, an unknown jurisdiction or issuer and filters that cannot overlap are refused, naming what was asked), and are echoed in `result.scope` with the counts taken inside it. Calls without them are unchanged (fixes #54).
- `layer` (`legislation`, `rules`, `guidance`): each adapter declares it per document, the index stores it as `documents.layer`, and every provision a verb returns carries it right after `jurisdiction`. `search` narrows by it (verb argument, repeatable `--layer`, MCP argument; one value or a list), intersecting with `source`, `jurisdiction`, `issuer` and `document`, before `limit`, an unknown value an `error` listing the valid ones, echoed in `result.scope.layers`. Part of #78.
- MCP `search` requires `jurisdiction` (one, several or `"all"`) unless `document` is given, refused otherwise with the jurisdictions held; the verb and CLI keep the broad default and also accept `"all"`. FCA Handbook search hits now carry `provision_type` (Rules, Guidance, Evidential Provisions), as `get` already did; information only, never a filter. Part of #78.
- Every `search` answer carries `result.total`, `result.capped` and `result.facets`, counted over the whole matched set (not the page, whatever `limit`): `layer`, `jurisdiction` and `issuer` map a value to a count, `documents` lists the ten with most hits. `capped` is true only when the count reached the internal cap (`index.MATCH_CAP`, 500,000), when `total` is that cap and `facets` is null. Index and JSON paths agree; calls otherwise answer as before. Part of #78.
- Every `search` hit carries `heading` (the provision's own heading, null where the source gives none) and `within` (labels of the divisions it stands in, outermost first), read from the parsed tree; `result.not_searched` lists `{source, document_id, reason, detail}` for what is in scope but not held (FCA Handbook chapters not cached), distinct from `result.skipped`. No other verb changes. Part of #78.
- `search` takes `mode="auto"` (verb argument, `--mode auto`, MCP `mode`): the first of four legs that matches anything answers. A query list that is all citations to provisions inside the filters (a reference that resolves to a provision, or an act and a provision side by side such as `MiCA Article 59`) is answered as `get` would (the provision and what sits beneath it, in document order); else the exact phrase; only if nothing holds it, every word in any order; only if nothing holds those, the existing prefix behaviour where a source has it. `result.answered_by` names the leg (null if none matched), `result.legs` lists `{name, ran, matched}`, each hit carries `match_kind`, and `total`, `capped` and `facets` describe the answering leg. Filters apply inside every leg; a citation outside them is searched as words. Without `mode` the answer is byte-identical to before (the recorded calls, 12477, compared on the real cache). Closes #78.
- `search` does not run a query made only of common words ("the", "of the", "and or"): status `not_run` (a new status; nothing was looked for), `error` and `hint` say what to add, `result.ignored_terms` and `result.ignored_queries` name what was left out. The words are ten English function words in one hand-kept list, `gateway/common_words.py` (`the and of to a in or for is with`), meant to be extended; nothing is measured or stored (no `SCHEMA` change). A phrase with any other word is searched exactly (`"duty of care"`); a quoted phrase of two or more words is always searched as written (`"shall not"`); in a list the usable queries run and the rest are listed; the all-words leg of `mode="auto"` leaves common words out and lists them. `validate` is unaffected. Fixes #85.

### Changed

- MCP callers: `search` now needs `jurisdiction` (one, several, or "all") unless `document` is given; a call without it is refused with a message that says what to pass. The verb and CLI still default to every jurisdiction.
- `verbs.search` given a bare string treats it as one query instead of searching its characters.
- A `search` made only of common words (`gateway/common_words.py`) now answers `not_run`; of the 12,495 recorded calls on the real cache, 7 change (all `the`: with limit 3, 100, `source` se, `jurisdiction` uk, `layer` legislation with `source` se and uk, `document` mica and gdpr, and `mode` auto), index on and `LEX_INDEX=off` alike. Every other recorded call is byte-identical.
- Documents tier speed: the JSON-path search (used when the index is off or cannot answer) keeps each document's search rows between builds while no cached file has changed, so a document is read once per process instead of once per source filter (`verbs._build_index`, `_digest`). Every answer is byte-identical (the recorded calls, 12495, on the real cache, index on and `LEX_INDEX=off`); a changed, added or removed file, or a replaced reader, drops the kept rows. The real-cache index-versus-JSON test takes about half the time.
- The index layout is `SCHEMA` 6 (1.2.0 was `SCHEMA` 1): `documents` gains `jurisdiction`, `issuer` and `layer`; `units` gains `rep` (the id repeats in its document, so facets count in one pass); `units.data` carries `_place` (heading and within), served by the new index `units_doc_unit` on `units (doc, unit_id)`. An existing index is rebuilt on first use; no user action.

### Fixed

- `search(document=...)` takes an FCA chapter by id or reference (`cass13`, `COBS 4`, `cobs4`): a cached chapter scopes the search to it, an uncached one is `not_cached` with the ingest hint (`fca.names_document`, `verbs._scope`); a provision (`COBS 4.2.1`) is still refused.
- `get` of an act and a provision side by side (`Regulation (EU) 2016/679 Article 6`, `MiCA Article 59`, `Article 6 GDPR`, `Financial Services and Markets Act 2000 s 21`) returns that provision as `provision=` would, instead of the whole act or `not_found`; an act whose tail matches no provision is `not_found` naming the tail (tails recognised: article, section, regulation, rule, paragraph, recital, annex, schedule, chapter, part, title, artikel and Swedish `N kap.` / `N §`; a tail of another shape is not split off) (`verbs._split_reference`, sharing `_act_and_provision` with `search` mode auto). An explicit `provision=` wins; the recorded calls (12495, real cache, index on and off) answer as before.
- `search(limit=0)` with matches is `ok` with `total` and `facets` and no hits (default and auto mode), not `not_found`; zero matches stays `not_found`; `get(limit=0)` still means all (`verbs._answer`).
- The fca adapter claims a reference only when its code is a real FCA Handbook sourcebook (`sources/fca/sourcebooks.py`), so `PSD2` reaches the EU directive and `FSMA 2000` is `not_found` instead of a misleading fca `not_cached`. An explicit `source="fca"` still resolves any code (fixes #76).
- `get`/`validate` with `provision="art 59"`, `"article 59"` or `"art. 59"` reach `Article 59` (likewise `s`/`s.`/`sec` for `section`, `reg`/`reg.` for `regulation`): a provision that matches no id, label or ancestor reference exactly is matched ignoring case, spacing and a standard abbreviation of its first word, and only when exactly one spelling in the document folds to it (`Article 5(1)` never folds to `Article 5`, `s 7` never to `Schedule 7`); Swedish, Dutch and guidance labels are matched exactly as before; the index and the JSON agree (part 4 of #71).
- `get "Financial Services and Markets Act 2000"` and `"The Payment Services Regulations 2017"` reach the cached `ukpga/2000/8` and `uksi/2017/752`: a UK title is matched exactly (case, spacing, a leading "The" and a final "." ignored; no prefix match), only after every source has declined the reference as typed, and not when any other cached document of a source that records a document title (not EU or FCA, whose acts are cited by number or chapter) carries the same title (or Ireland claims it by name); references that resolve today are unchanged (part 3 of #71).
- `get "MiCA"`, `"GDPR"`, `"DORA"` reach the cached `mica`, `gdpr`, `dora`: an EU short name is matched ignoring case, only after every source has declined the reference as typed and only when exactly one cached id folds to it; references that resolve today are unchanged (part 2 of #71).
- An EU CELEX or official citation (`32023R1114`, `Regulation (EU) 2023/1114`, directive forms) reaches a cached act stored under a friendly id such as `mica`, with no private conversion index: parsed EU documents now record their own `celex` (read from the act's title), and `resolve` finds the one cached document that records it. Two ids recording one CELEX are not guessed between. Existing outputs need `scripts/regen_eu_outputs.py` to gain the field (part 1 of #71).
- `get` with an explicit Swedish `provision=` such as `"3 kap. 8 A §"` now matches the same provision as the reference form, case-folding the letter as the reference path does; other sources are unchanged (fixes #65).
- `get`, `search` and `validate` answers that include an ESMA provision now carry ESMA's required disclaimer, once, as a string in `result.warnings`; it was only in the stored JSON's `document.licence`. Answers without an ESMA provision are unchanged (fixes #67).
- `get "FCG 3.2.1"` reaches the Financial Crime Guide: the Handbook adapter claimed it and returned `not_cached`; guidance now resolves the bare form and is checked first (fixes #56).
- Guidance provisions now carry their `jurisdiction`: the lookup was case-sensitive and missed the upper-case `issuer` the adapter serves, so it was always `null` (fixes #53).
- Guidance reference matching is ASCII-only: `Annex ı`, `(ı)` and `ſection` no longer resolve to `Annex I` and friends through Python case-folding (fixes #59).
- Swedish FFFS 2015:10 and 2015:21 no longer carry a stray Tamil vowel sign (U+0BC5) where the source PDF had an en dash ("3–8 §§", "andra–fjärde"); `sources/se/nodes.py` reads it back as the dash (fixes #58).
- Swedish pinpoints match the paragraf letter case-insensitively: `3 kap. 8 A §` now finds `8 a §` in `get` and `validate` (fixes #57).

## [1.2.0] - persistent index

### Added

- **Persistent gateway index**: every read verb now answers from one SQLite file, `output/.index/lex.sqlite`, instead of reading JSON. A warm `search` takes milliseconds, a command-line `search` about 0.1s (it was 6.5s), and `get`, `validate` and `define` no longer open the document. The JSON files stay the record of each parse and the index is derived from them through the adapters; delete it and it is rebuilt. Answers are identical to the old path (`tests/test_index.py` compares them byte for byte).
- `gateway.cli reindex` (`--full` rebuilds from nothing); the index also follows `ingest` and every `scripts/regen_*_outputs.py`. `LEX_INDEX_CHECK=always` checks before every call, `never` skips the first-use check, `LEX_INDEX=off` reads the JSON, `LEX_INDEX_PATH` moves the file.
- `search` accepts several sources (`--source uk --source nl`; a list over MCP).
- `sources` reports `result.index`: whether the index is built, its size and when it was last brought up to date.
- Adapters define `cache_paths()` (document id to its file), and optionally `shared_files()` and `facts()`.

### Changed

- A missing, damaged or locked index never reaches the caller: it is rebuilt, or the call reads the JSON and says why in `result.index`.
- The Australian `resolve` no longer opens every cached document to match a title or register id (about 0.27s on every unscoped call that reached it).
- `LEX_SEARCH_NO_CACHE` only affects the JSON fallback now; `LEX_INDEX_CHECK=always` replaces it. The Swedish scope is no longer bounded by search cost (`docs/architecture.md`, `sources/se/README.md`).

## [1.1.0] - four new jurisdictions

### Added

- **Netherlands**: Wft, Wwft and related instruments in Dutch, from the official BWB XML. Units carry their status (`vervallen`, not yet in force), BWB remarks and pending amending acts. Search puts the definition of the queried term first and matches Dutch compound words by prefix.
- **Ireland**: Acts (Law Reform Commission revised text where published, otherwise as enacted) and statutory instruments as made, from the Irish Statute Book. Statutory instruments are checked against the publisher's PDF, and a deferred provision carries the date its instrument sets.
- **Canada**: federal Acts and regulations in English, from Justice Canada's XML. Repealed and not-yet-in-force provisions carry a status; schedule tables are served row by row under the printed item number.
- **Australia**: Commonwealth Acts and legislative instruments, including APRA prudential standards and AUSTRAC rules, from the Federal Register's Word compilations, with point-in-time versions and amendment history from the endnotes.
- Gateway: `ca`, `au`, `ie` and `nl` sources for `get`, `search`, `validate` and `ingest`; `define` for `ca`, `au` and `ie`.
- `docs/sources.md`, a generated table of every source's authority, fetch route, checks, verbs and licence.

### Changed

- `search` hits carry a plain-text excerpt in `text` as well as the marked `snippet`.
- A search query SQLite cannot parse returns an `error` envelope instead of raising.
- `search` keeps its in-memory index between calls in one process and rebuilds it whenever an output file has changed, so repeat searches (an MCP session, for example) no longer re-read every document. `LEX_SEARCH_NO_CACHE=1` rebuilds on every call.

### Known limits

- Canada: only 2 of the 9 documents have been compared with the Justice Laws website, and that comparison predates the list-order fix; the site blocks scripted requests.
- Netherlands: the article-by-article website comparison has not been repeated since the Wft label changes, for the same reason. Per-article pending-amendment flags are not available from the XML; a document-level list is given instead.
- Australia: the Word compilation is not the authorised version (the PDF is). `terms_used` is not computed. Some non-operative units (form lines, simplified-outline paragraphs) share a label and are listed in `document.advisories`; cite those by `id`.
- Ireland: statutory instruments are as made, not consolidated.
- ESMA guidance: unit `s2.3.r4` of one definitions table keeps a column separator inside its text.
- Sweden: a small set of provisions whose source prints the same label twice is pinned by an explicit list.

## [1.0.1] - fixes

### Fixed

- **Sweden**: provisions with no id of their own get unique ids; list items the source misreads as provisions are folded back into their provision; nested points carry their parent's number in the label.
- **UK**: Money Laundering Regulations 2017 status, definition scope, regulation 3(1) points and quoted text; drafting labels such as ("A") are no longer read as definitions; `regen_uk_outputs` rewrites every fetched document, Acts and dated versions included; a connection dropped mid-download is reported as a fetch failure.
- **Guidance**: question boxes are one sentence, not table cells; placement repairs; FCA landing declarations are read at ingest.
- **Gateway**: citation scope and evidence aligned across sources; EU closing text preserved; UK provision paths validated.

### Changed

- The test suite is split into a per-change tier and a document-verification tier (`-m documents`).
- A publish check blocks downloaded law, parsed output, restricted PDFs and likely secrets from every push and pull request.

## [1.0.0] - initial release

### Supported

- **EU legislation** from EUR-Lex: regulations and directives (ELI HTML), including consolidated texts, parsed to article, paragraph and sub-point level with annexes, recitals and defined-term tagging.
- **UK legislation** from legislation.gov.uk (CLML XML): statutory instruments and Acts, with amendment provenance, glossary extraction and point-in-time versions (`--date YYYY-MM-DD`).
- **FCA Handbook** through the FCA's own API (your own token needed): citation lookup, search over cached chapters, and citation and quote validation.
- **Sweden**: SFS statutes and Finansinspektionen's FFFS regulations, mapped from a mirrored third-party corpus (lagen.nu) and cross-checked against the regulator's PDFs.
- **Regulator guidance** read from PDFs: EBA, ESMA, FCA non-Handbook guidance and JMLSG. The FCA and JMLSG PDFs are not included; you fetch them yourself under the publishers' terms.
- **Gateway** (`gateway.cli`): `get`, `search`, `define`, `validate` and `ingest` over every source, with one response envelope and source auto-detection.
- **MCP server** (`gateway.mcp`): the same verbs over MCP stdio. `ingest` is only registered when `LEX_MCP_ALLOW_INGEST=1`.
- Mechanical completeness checks on every parsed document, so a clean run means no invented text and no silently dropped text within what each check looks for.
