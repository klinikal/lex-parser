---
name: au-legislation-parser-loop
description: Use this whenever adding an Australian Commonwealth Act or legislative instrument (Federal Register of Legislation, including APRA prudential standards and AUSTRAC AML/CTF Rules) to lex-parser, or checking an ingested one still parses completely. Covers resolve via the Register API, Word compilation fetch (multi-volume included), the OPC-style and APRA walkers, the sources/au gate and regeneration. Trigger on "add an Australian Act", "C2004A…/F2025L…", "legislation.gov.au", "CPS 230", "AML/CTF Rules", "is X done yet" for an Australian instrument.
---

# Australian legislation loop (sources/au)

1. **Ingest**: `.venv/bin/python scripts/ingest_au_cli.py <title id | register id | title | URL> [--date YYYY-MM-DD]`. The client picks the compilation in force (or on `--date`), fetches every Word volume and the PDF rows, and refuses if a volume is missing. A gate failure writes to `output/au/_failed/` and returns `gate_failed` naming the check and section.
2. **Unknown paragraph style**: the walker raises `NotImplementedError` naming the style. Map it deliberately in `sources/au/opc.py` (or `apra.py` for standards without semantic styles); never add it to a skip list. Older compilations use different simplified-outline styles (`BoxList`/`BoxPara`).
3. **Images**: a `<w:drawing>` with alt text (formulas) is served from its alt text; one without is counted, never dropped silently.
4. **Check the output is what you think**: `gateway.cli get "<ref> section 12A(1)(a)" --source au`; read `result.warnings` (unauthorised Word rendering, unincorporated amendments, point in time) and `jurisdiction`.
5. **Independent QA for a new document**: compare against `pdftotext -layout` of the authorised PDF of the same register id (each volume): every section number in order across volume boundaries, a spread sample of text and labels, definitions, continuation text attached to the item that owns the list. Diff old vs new outputs after any walker change; continuation-text rules regress easily.
6. **Record**: add to `scripts/regen_au_outputs.py` and the README table; per-document checks in `test_documents.py` (`documents` tier) only.
7. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_au_outputs.py`, twice; byte-identical, every document passes.

Traps: section letter suffixes do not sort alphabetically (9AA, 9AB, 9A); Notes, Examples and Penalties belong to their provision; simplified outlines are non-operative; the Register authorises the PDF, not the Word file; `hasCommencedUnincorporatedAmendments` means the latest compilation is not the law today.
