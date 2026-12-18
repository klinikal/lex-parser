---
name: ie-legislation-parser-loop
description: Use this whenever adding an Irish Act or statutory instrument (Irish Statute Book / eISB, Law Reform Commission Revised Acts) to lex-parser, or checking an ingested one still parses completely. Covers resolve, fetch, the two walkers (Act XML, S.I. HTML), check_ie_document as the primary gate, source repairs and regeneration. Trigger on "add an Irish Act/S.I.", "S.I. No. N of YYYY", "irishstatutebook.ie", "revisedacts.lawreform.ie", "Central Bank regulations", "is X done yet" for an Irish instrument.
---

# Irish legislation loop (sources/ie)

1. **Ingest**: `.venv/bin/python scripts/ingest_ie_cli.py <act/2010/6 | si/2018/6 | "S.I. No. 6 of 2018" | URL>`. Acts default to the LRC revised XML (`@enacted` for the official as-enacted text); S.I.s are always as made (eISB serves HTML only, no XML, no consolidation). A gate failure writes nothing and names the check, the document region and the nearest provision.
2. **S.I. structure is derived from text markers**, so most new-document failures are nesting: a list read as a quoted "-q" blob, continuation text after a list, roman (i)/(v)/(x) against letters after (h)/(u)/(w). Fix the rule in `sources/ie/sihtml.py` generally, never per regulation, and re-run every cached S.I.
3. **Source typos**: when eISB's text differs from the official PDF, repair only where the PDF shows the correct form (`repair_blocks`), recorded in `parse_notes.source_repairs`. Never edit text the PDF does not support.
4. **Check the output is what you think**: `gateway.cli get "<ref> Regulation 5(1)(a)" --source ie`; read `result.warnings` (as made / LRC not authoritative / ambiguous title) and `jurisdiction`.
5. **Independent QA for a new document**: compare the JSON against `pdftotext -layout` of the eISB PDF (S.I.s) or the LRC revised HTML (Acts): coverage of every provision number, nesting and labels of a spread sample, definitions. The gate does not prove nesting depth.
6. **Record**: add the short title to `ALIASES` in `sources/ie/resolve.py` (and to `AMBIGUOUS_TITLES` if another jurisdiction has an Act of the same name), add it to `scripts/regen_ie_outputs.py` and the README table; per-document checks go in `test_documents.py` (`documents` tier), never the default tier.
7. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_ie_outputs.py`, twice; output must be byte-identical and every document must pass.

Traps: quoted amending text belongs to the other instrument (no provisions, no glossary entries); "Regulation" is capitalised in Irish S.I.s; a bare "and"/"or" line joins the item above; repealed shells are served as "[…]" with their repeal note.
