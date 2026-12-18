---
name: nl-legislation-parser-loop
description: Use this whenever adding a new Dutch regulation (BWB / wetten.overheid.nl, e.g. a wet, besluit or regeling) to lex-parser, or checking that an ingested one still parses completely. Covers resolve, fetch of the toestand, parse, check_nl_document as the primary gate, the NotImplementedError trap patterns and regeneration. Trigger on "add a Dutch law", "BWBR…", "Wft/Wwft/BGfo", "ingest wetten.overheid.nl", "is X done yet" for a Dutch instrument.
---

# Dutch legislation loop (sources/nl)

1. **Ingest**: `.venv/bin/python scripts/ingest_nl_cli.py <BWBR id | Wft | title> [--date YYYY-MM-DD]`. Status `ok` means `check_nl_document` was clean. `incomplete` = JSON written but words, numbers or counts differ from the XML (read the message: region, word index, nearest artikel). `unsupported` = the walker met an element it does not model: read the tag and `bwb-ng-variabel-deel` it names.
2. **Unsupported element**: open the cached `source_documents/nl/<slug>.xml` at that place, add the element to `sources/nl/bwb.py` deliberately (a block, an inline, or a structure level) and to the invariant's independent source reader in `common/invariants.py` if it carries text or a number. Never add it to a skip list to turn the run green.
3. **Check the output is what you think**: `gateway.cli get "<abbr> artikel X, tweede lid" --source nl`; check `status` on vervallen / nog_niet_in_werking units; `document.toestand` says which toestand was served.
4. **Record**: add the instrument to `sources/nl/scope.py` (offline names), a spot-check row in `sources/nl/tests/test_nl_documents.py` (`documents` tier) and the README table. Do not add default-tier tests per document.
5. **Regenerate** after any parser change: `.venv/bin/python scripts/regen_nl_outputs.py` (no network, exits non-zero if any invariant fails).

Traps: numbers are strings (`3:17a`, `2:3.0b`); a lid with `al` after its list keeps order via `trailing_text`; an article without leden is one Paragraph per `al`; `nogniet` provisions are in the toestand but not yet in force; `Bpr` is ambiguous in BWB; the 58 MB WTI is not needed.
