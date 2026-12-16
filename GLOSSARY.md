# lex-parser

Turns EU legislation, UK legislation, FCA Handbook content and regulator guidance into one structured JSON shape that agents can query and cite. Built for the maintainers and their agents; it is a parser and query layer, not legal advice.

This glossary defines the project's own terms (source, gateway, tier, unit and so on) for readers who have not seen the code before.

## Systems

**sources/<pub>/**: one self-contained publisher module (client code, docs, tests), e.g. eu, uk, fca, eba.
**common/**: jurisdiction-neutral code every source uses (schema, tagging, query, invariants).
**output/**: regenerable parsed JSON, never hand-edited.

## Language

**ingest-only**:
A PR that touches no file outside `sources/<pub>/` and `output/`. It adds or refreshes one publisher's documents without changing how anything is parsed.
_Avoid_: data-only, content-only, doc-only

**shared code**:
Anything that is not ingest-only territory: `common/` (the PDF extractor is `common/narrative_pdf.py`), `sources/fca_guidance/extract.py` (the FCA extractor, which `sources/jmlsg` also imports), `scripts/`, `gateway/`, root config. A change here can alter every source's output, so it needs the full suite and a regen.
_Avoid_: core, library code, common code
