---
name: legislation-parser-loop
description: Use this whenever adding a Dutch, Irish or Australian instrument to lex-parser, or checking that an ingested one still parses completely. Dutch (BWB / wetten.overheid.nl: wet, besluit, regeling; "BWBR…", "Wft/Wwft/BGfo"); Irish (Irish Statute Book / eISB and Law Reform Commission Revised Acts; "S.I. No. N of YYYY", "Central Bank regulations"); Australian (Federal Register of Legislation, APRA prudential standards, AUSTRAC AML/CTF Rules; "C2004A…/F2025L…", "CPS 230"). Covers ingest, the per-source gate as the primary check, unknown-element traps, record and regeneration. Trigger on "add a Dutch law", "add an Irish Act/S.I.", "add an Australian Act", or "is X done yet" for any of them. UK and EU have their own loop skills.
---

# Legislation parser loop (nl, ie, au)

The same loop for each: ingest, read the gate result as the primary check, fix a walker deliberately (never a skip list), independent QA for a new document, record, regenerate. What each gate proves and does not prove is in `sources/<name>/README.md` ("Verification gate"); traps a caller must know are in "Read this first" there and in `CLAUDE.md`. Per-document checks go in the `documents` tier, never the default tier.

## nl: Netherlands (`sources/nl`)

1. **Ingest**: `.venv/bin/python scripts/ingest_nl_cli.py <BWBR id | Wft | title> [--date YYYY-MM-DD]`. Status `ok` means `check_nl_document` was clean. `gate_failed` = the parse is in `output/nl/_failed/` (not served; an earlier good file is untouched) because words, numbers or counts differ from the XML (read the message: region, word index, nearest artikel). `unsupported` = the walker met an element it does not model: read the tag and `bwb-ng-variabel-deel` it names.
2. **Unsupported element**: open the cached `source_documents/nl/<slug>.xml` at that place, add the element to `sources/nl/bwb.py` deliberately (a block, an inline, or a structure level) and to the invariant's independent source reader in `sources/nl/invariants.py` if it carries text or a number. Never add it to a skip list to turn the run green.
3. **Check the output is what you think**: `gateway.cli get "<abbr> artikel X, tweede lid" --source nl`; check `status` on vervallen / nog_niet_in_werking units; `document.toestand` says which toestand was served.
4. **Record**: add the instrument to `sources/nl/scope.py` (offline names), a spot-check row in `sources/nl/tests/test_nl_documents.py` (`documents` tier) and the README table. Do not add default-tier tests per document.
5. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_nl_outputs.py` (no network, exits non-zero if any invariant fails).

**Traps:** numbers are strings (`3:17a`, `2:3.0b`, `4:62o.a`, `3:288i1`); a lid with `al` after its list keeps order via `trailing_text`, and so does a lid-less article's closing `al` after a definition's list; an article without leden is one Paragraph per `al`; every served label must be typeable back through `resolve` (the gate fails labels that fold to one citation; run the round-trip test in `-m documents`); BWB's remarks (`opmerkingen-inhoud`) are served as `notes` and counted; a defect in the BWB text goes in `sources/nl/source_defects.py` (the gate wants it declared, and deleted once BWB fixes it), never as an edit to the text; scheduled amendments to in-force articles are not in the XML; `nogniet` provisions are in the toestand but not yet in force; `Bpr` is ambiguous in BWB; the 58 MB WTI is not needed.

## ie: Ireland (`sources/ie`)

1. **Ingest**: `.venv/bin/python scripts/ingest_ie_cli.py <act/2010/6 | si/2018/6 | "S.I. No. 6 of 2018" | URL>`. Acts default to the LRC revised XML (`@enacted` for the official as-enacted text); S.I.s are always as made (eISB serves HTML only, no XML, no consolidation). A gate failure writes nothing and names the check, the document region and the nearest provision.
2. **S.I. structure is derived from text markers**, so most new-document failures are nesting: a list read as a quoted "-q" blob, continuation text after a list, roman (i)/(v)/(x) against letters after (h)/(u)/(w). Fix the rule in `sources/ie/sihtml.py` generally, never per regulation, and re-run every cached S.I.
3. **Source typos**: when eISB's text differs from the official PDF, repair only where the PDF shows the correct form (`repair_blocks`), recorded in `parse_notes.source_repairs`. Never edit text the PDF does not support.
4. **Check the output is what you think**: `gateway.cli get "<ref> Regulation 5(1)(a)" --source ie`; read `result.warnings` (as made / LRC not authoritative / ambiguous title) and `jurisdiction`.
5. **Independent QA for a new document**: compare the JSON against `pdftotext -layout` of the eISB PDF (S.I.s) or the LRC revised HTML (Acts): coverage of every provision number, nesting and labels of a spread sample, definitions. The gate does not prove nesting depth.
6. **Record**: add the short title to `ALIASES` in `sources/ie/resolve.py` (and to `AMBIGUOUS_TITLES` if another jurisdiction has an Act of the same name), add it to `scripts/regen_ie_outputs.py` and the README table; per-document checks go in `test_documents.py` (`documents` tier), never the default tier.
7. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_ie_outputs.py`, twice; output must be byte-identical and every document must pass.

**Source defects:** the official PDF is ground truth. Every defect in the eISB HTML/XML repaired from the PDF (typo, lost apostrophe, merged row, picture-only text) is declared once in `sources/ie/source_defects.py` (location, source says, PDF says, kind); the gate fails if the PDF-evidenced repairs differ from it. A typo the PDF prints too is `kept_as_printed`. A later amending instrument's PDF wins over the entry.

**Traps:** quoted amending text belongs to the other instrument (no provisions, no glossary entries); "Regulation" is capitalised in Irish S.I.s; a bare "and"/"or" line joins the item above; repealed shells are served as "[…]" with their repeal note.

## au: Australia (`sources/au`)

1. **Ingest**: `.venv/bin/python scripts/ingest_au_cli.py <title id | register id | title | URL> [--date YYYY-MM-DD]`. The client picks the compilation in force (or on `--date`), fetches every Word volume and the PDF rows, and refuses if a volume is missing. A gate failure writes to `output/au/_failed/` and returns `gate_failed` naming the check and section.
2. **Unknown paragraph style**: the walker raises `NotImplementedError` naming the style. Map it deliberately in `sources/au/opc.py` (or `apra.py` for standards without semantic styles); never add it to a skip list. Older compilations use different simplified-outline styles (`BoxList`/`BoxPara`).
3. **Images**: a `<w:drawing>` with alt text (formulas) is served from its alt text; one without is counted, never dropped silently.
4. **Check the output is what you think**: `gateway.cli get "<ref> section 12A(1)(a)" --source au`; read `result.warnings` (unauthorised Word rendering, unincorporated amendments, point in time) and `jurisdiction`.
5. **Independent QA for a new document**: compare against `pdftotext -layout` of the authorised PDF of the same register id (each volume): every section number in order across volume boundaries, a spread sample of text and labels, definitions, continuation text attached to the item that owns the list. Diff old vs new outputs after any walker change; continuation-text rules regress easily.
6. **Record**: add to `scripts/regen_au_outputs.py` and the README table; per-document checks in `test_documents.py` (`documents` tier) only.
7. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_au_outputs.py`, twice; byte-identical, every document passes.

**Traps:** section letter suffixes do not sort alphabetically (9AA, 9AB, 9A); Notes, Examples and Penalties belong to their provision; simplified outlines are non-operative; the Register authorises the PDF, not the Word file; `hasCommencedUnincorporatedAmendments` means the latest compilation is not the law today.
