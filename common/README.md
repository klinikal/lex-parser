# common/: jurisdiction-neutral shared code

Used by every source. Nothing here knows which publisher a document came from. Source packages under `sources/<name>/` import it; the gateway reads their output, not this code. Source-specific behaviour is in each `sources/<name>/README.md` (index: `docs/sources.md`).

## Schema, paths, tagging and query

- `schema.py`: the output dataclasses (Recital, Article, Paragraph, Point, Annex, AnnexPart, Definition, TermUse, Amendment) and the `clean_text()` helper. `number` is a `str`, not an `int`, on provision-bearing nodes: UK amendment-inserted numbering ("23A", "51D") is not an integer. The class names are EUR-Lex-flavoured; read `label` for the citation.
- `tagging.py`: defined-term usage tagging (`terms_used` on Point, Paragraph and Recital). The stemming and matching logic is shared unchanged by `sources/eu` and `sources/uk`; only glossary *extraction* differs per jurisdiction. A point flagged `quoted` (Canadian quoted amending text) is never tagged. A definition can carry a scope (`scopes`: citation_id to provision-id prefixes, read by `sources/uk/scope.py`) and then tags only inside it; capitalised proper names ("Upper Tribunal") and a short idiom list ("take into account") are never tagged as terms; ids in `untagged` are skipped. A generic use of a defined word can be tagged: an accepted, documented limitation. `Paragraph` and `Point` carry `trailing_text` for closing text after a point-list table, so it is not glued onto the lead.
- `query.py`: the `define`/`usages`/`search` interface over top-level `output/*.json`. EU-only by design: it does not index `output/secondary/` or `output/uk/`. The gateway is the way in for everything else.
- `atomic.py`: `write_bytes_atomic`/`write_text_atomic`/`write_json_atomic` (temp file in the same directory, fsync, `os.replace`) for every output and cached source; `write_gated_json` puts a failing parse in `<dir>/_failed/` and leaves any served file alone; `kept_existing` and `failed_parse_note` report that in the ingest result and the not-cached hint.
- `fetching.py`: checks run on a download before it is cached (`check_xml`, `check_html`, `check_pdf`, `check_docx`, raising `BadPayload`), `validate_cached` for a cached file, and `with_retry` (bounded backoff for timeouts, resets, 429/5xx; never a 404).
- `paths.py`: resolves `source_documents/` and `output/`, overridable with `LEXPARSER_SOURCE_DIR` and `LEXPARSER_OUTPUT_DIR`.
- `guidance_relations.py` + `guidance_topic_groups.json`: topic groups for guidance papers. A group is a specific subject, a neutral one-line description and its member papers (a paper may be in several). Each publisher export adds one `related` key to `document` (per group: name, about, the other members with reference, title, document id, `doc_type`, date, newest first) and omits it for a paper in no group. It says nothing about which paper replaces or outranks another, and never touches `lifecycle`. Narrower than `tags`: a member is about the subject in whole or substantial part. `pending` names FCA web pages whose reader is not merged yet; delete an entry once the page is in `sources/fca_web`. Fails the build: unknown slug, duplicate group, fewer than two members, a pending entry that is held or unused.

## PDF reading

- `pdf_text.py`: cached plain-text extraction from the ground-truth PDF with `pypdf`. Used by the EU verify loop and by `sources/se/verify_pdf.py`. `pdfminer.six` silently drops body text from EUR-Lex's print PDFs, so it is not used.
- `headed_fetch.py`: fetch a page that blocks scripts with a visible Chrome (Playwright), one page at a time, never in a parse. Used only by the HTML cross-checks (`sources/ca/verify_html.py`, `sources/nl/verify_html.py`); a site's own click-to-verify box is left for a person to click.
- `table_cells.py`: the cells of a tagged table, cut from a page's words by the PDF's own tags (each word is the cell the marked content under it belongs to; no gap or row-top guess). One cutter for the FCA reader (`FcaLayout.read_tagged_tables`) and the JMLSG reader (`JmlsgLayout.read_tagged_tables`); each adds its own separators and decides which tables are layout.
- `pdf_ops.py` and `pdf_tags.py`: operand-level reading of a PDF page (text, position, effective size, marked-content context, with its own text-state tracker because pypdf's baseline is wrong after `T*`) and of a tagged PDF's table structure. Used only by layouts that opt in to `positional_footnotes` or `tables="tagged"`.

## Narrative guidance (PDF-only regulator guidance)

Shared by `sources/eba`, `sources/esma`, `sources/fca_guidance` and `sources/jmlsg`.

- `narrative_pdf.py`: extracts a declared page region with page furniture and footnote markers removed and every removal counted.
- `narrative.py`: splits that text into the shared schema from a declarative `NumberingScheme` (lowest heading = Article, numbered paragraph = Paragraph, `a)`/`a.`/`i.` = nested Point, `label` "paragraph 14(a)"). A new publisher or a per-chapter "3.10" numbering is a new scheme, not a code change.
- `invariants.py::check_guidance_document`: the gate. Numbering continuity plus two-way containment of served units against the extracted body. It does not prove that the body is right: body and units share one pypdf extraction.
- `ordered.py`: the in-order word comparison against a committed `*.poppler-sequence.txt`, the independent check.
- `landing.py`: where each served unit lands on that same reading. A unit starts where poppler starts a line, no marker that would be the next one opens a line inside a unit, a run of three or more markers at line starts is served as units or declared, and (ESMA's `-layout` reading only) no unit holds a blank-line gap. It is ADVISORY (a `LandingWarning`, never a failure; no per-document exemptions) and is the check for "right words, wrong unit", which leaves the joined word stream unchanged and so passes `ordered.py` and the gate. It reads the line structure of the fixtures (`scripts/diff_guidance_vs_poppler.py --relayout`).
- `sections.py`: the BLOCKING counterpart. The parse's top-level headings must equal the PDF's own outline (else its contents page), titles and order. A document with neither reports `source None` and is listed in its test. FCA is read live with `pdftotext -layout`, so no FCA fixtures are committed.
- `landing_faults.py`: mutates a real output so a unit boundary moves and the words do not.
- `default_scheme.py` with `scripts/measure_default_scheme.py`: a generic "sections plus numbered paragraphs" scheme derived from the PDF's own outline or contents page, and the measurement of how many registered documents pass the blocking bar with it alone. Not used by any registered document; the PDF layout (page range, headers, footnotes) is still declared.

## Invariants

`invariants.py` holds the guidance gate and the helpers more than one gate shares. Each legislation source's gate lives in its own package: `sources/<name>/invariants.py` (`check_uk_document`, `check_se_document`, `check_ca_document`, `check_nl_document`, `check_ie_document`, `check_au_document`). `common/` imports nothing from `sources/`. Each is a strong regression net, not a proof: "no invention, no dropped run, no wholly silent unit, within what the check knows how to look for". Each source README states what its own check does not prove.
