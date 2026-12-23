<!-- GENERATED FILE: do not hand-edit. Rebuild with: python3 scripts/gen-sources-index.py -->

# Sources

One row per source, built from the front matter of each `sources/<name>/README.md` and from the gateway code. Caller traps are in `CLAUDE.md` ("Caller traps") and in each README's "Read this first"; this index carries none. To add a source, copy [`source-template.md`](source-template.md).

| Source | Jurisdiction | Covers | Lang | Authority | Fetch | Verbs | README rows | Tests | Status | Fixtures committed |
|---|---|---|---|---|---|---|---|---|---|---|
| [`au`](../sources/au/README.md) | Australia (Commonwealth) | Australia (Commonwealth Acts and legislative instruments) | en | official-consolidation | urllib | define, get, ingest, search, validate | 7 | default, documents | validated | no |
| [`ca`](../sources/ca/README.md) | Canada (federal) | Canada (federal Acts and regulations, English) | en | official-consolidation | urllib | define, get, ingest, search, validate | 9 | default, documents | validated | yes |
| [`eu`](../sources/eu/README.md) | European Union | EU legislation (EUR-Lex) | en | official | playwright | define, get, ingest, search, validate | 5 | default | validated | yes |
| [`fca`](../sources/fca/README.md) | United Kingdom | FCA Handbook API | en | official | api-key | define, get, ingest, search, validate | n/a | default, fca_network, slow | validated | yes |
| [`ie`](../sources/ie/README.md) | Ireland | Ireland (Irish Statute Book, Law Reform Commission) | en | official-as-enacted | urllib | define, get, ingest, search, validate | 14 | default, documents, network | validated | yes |
| [`nl`](../sources/nl/README.md) | Netherlands | Netherlands (BWB, wetten.overheid.nl), in Dutch | nl | official-consolidation | urllib | get, ingest, search, validate | 5 | default, documents | validated | yes |
| [`se`](../sources/se/README.md) | Sweden | Sweden (lagen.nu mirror, checked against regulator PDFs) | sv | third-party | urllib | get, ingest, search, validate | n/a | default | validated | yes |
| [`uk`](../sources/uk/README.md) | United Kingdom | UK legislation (legislation.gov.uk, CLML XML) | en | official-consolidation | urllib | define, get, ingest, search, validate | 3 | default, network | validated | yes |
| [`guidance/eba`](../sources/eba/README.md) | European Union | EBA guidelines (PDF only) | en | publisher-guidance | urllib | get, ingest, search, validate | 10 | default, documents, network, slow | validated | yes |
| [`guidance/esma`](../sources/esma/README.md) | European Union | ESMA guidelines, opinions and statements (PDF only) | en | publisher-guidance | urllib | get, ingest, search, validate | 19 | default, documents, network | validated | yes |
| [`guidance/fca`](../sources/fca_guidance/README.md) | United Kingdom | FCA non-Handbook guidance (FG, PS, CP; PDF only) | en | publisher-guidance | urllib | get, ingest, search, validate | 37 | default, network | validated | no |
| [`guidance/fca_web`](../sources/fca_web/README.md) | United Kingdom | FCA web pages (good and poor practice, multi-firm reviews, statements) | en | publisher-guidance | urllib | get, ingest, search, validate | n/a | default | experimental | no |
| [`guidance/jmlsg`](../sources/jmlsg/README.md) | United Kingdom | JMLSG guidance (PDF only) | en | publisher-guidance | manual-placement | get, ingest, search, validate | 3 | default | validated | no |

## Gates

What each source's automatic check proves, and what a clean run does not.

| Source | Gate | Proves | Does not prove |
|---|---|---|---|
| `au` | `sources/au/invariants.py::check_au_document` | Sections equal each volume's own contents list in order with none lost at a volume boundary; two-way text containment between the .docx paragraphs and what is served; schedule and body headings; unique ids. | That the Word compilation equals the authorised PDF; nesting where text order is unchanged. |
| `ca` | `common/invariants.py::check_ca_document` | Order-sensitive node-by-node word-sequence containment in both directions, every CALS table cell in order, counts, unique ids, non-empty definitions and statuses. | Nesting level (a node moved to another parent at the same document position), word order inside one quoted AmendedText block relative to its children, identical siblings exchanged, and any error in the XML itself. |
| `eu` | none | Parsed counts and text reconciled against committed oracle JSON and the Official Journal PDF text (verify loop, whole-document QA fan-out); generic invariants in tests. | Exact byte match to the authentic Official Journal text; embedded images (32024R1503 Article 5 formula) have no text. |
| `fca` | none | Existence of a citation and, with a quote, that the quote is a genuine substring of the real provision text (validate). | Anything about chapters not cached; the module caches the API's own JSON and does not parse. |
| `ie` | `sources/ie/invariants.py::check_ie_document` | Acts: every TOC section once and two-way text containment against the XML; S.I.s: block tiling against the HTML, its contents list and the eISB PDF text; numbering continuity, no empty nodes. | Nesting depth when the word order is unchanged; anything about later amendments to S.I.s. |
| `nl` | `common/invariants.py::check_nl_document` | The ordered word sequence of each source region (intitule, aanhef, body, bijlagen, footnotes, closing) equals what the gateway adapter serves, plus ordered numbering, counts and unique ids. | That a list sits under the same lid as in the source when the word order is unchanged; BWB's own consolidation. |
| `se` | `common/invariants.py::check_se_document` | Every text-bearing node of the lagen.nu tree appears in what the gateway adapter serves (containment, not counts); a separate PDF page cross-check finds invented, moved or mangled words. | Reordering or duplication; a provision dropped entirely (the PDF check is one direction only); anything about lagen.nu's own errors beyond the PDF spot-checks. |
| `uk` | `common/invariants.py::check_uk_document` | Provision counts reconcile with the source's declared totals, unique ids, glossary terms carry text, amendment notes resolve, and every provision's text is checked for invention and silent drops. | Exact byte match: corruption landing exactly on a `;` or `\|` separator is invisible, and a word-for-word substitution using only words already in the subtree can pass. |
| `guidance/eba` | `common/invariants.py::check_guidance_document` | Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page. | That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline. |
| `guidance/esma` | `common/invariants.py::check_guidance_document` | Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page. | That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline. |
| `guidance/fca` | `common/invariants.py::check_guidance_document` | Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page. | That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline. |
| `guidance/fca_web` | `sources/fca_web/check.py::problems` | Every word of the page's article is served once and in order (a second reading by the standard library's tokenizer), and the chapters equal the list in the page's own metadata. | What an image shows, or that a chart's data was drawn as printed. |
| `guidance/jmlsg` | `common/invariants.py::check_guidance_document` | Numbering continuity and two-way containment of served units against the extracted body, a poppler word-order comparison, top-level sections equal to the PDF's own outline or contents page. | That the PDF text itself is right: body and units share one pypdf (or poppler) extraction. Advisory landing check only flags units in the wrong place; sections report NOT PROVED where the PDF has no outline. |

## Entry points and limits

| Source | Ingest | Regenerate | Licence | Skill | Limits |
|---|---|---|---|---|---|
| `au` | `scripts/ingest_au_cli.py` | `scripts/regen_au_outputs.py` | Creative Commons (terms not confirmed; no fixture committed) | `legislation-parser-loop` | Word file not authorised (the PDF is); latest compilation may include unincorporated amendments |
| `ca` | `scripts/ingest_ca_cli.py` | `scripts/regen_ca_outputs.py` | Open Government Licence - Canada | none | English only; current consolidation only; federal only |
| `eu` | `scripts/ingest_cli.py` | `scripts/regen_eu_outputs.py` | EU reuse policy (EUR-Lex) | `eurlex-reg-parser-loop` | 32024R1503 partial (formula image); generic use of a defined term can be tagged |
| `fca` | `sources/fca/scripts/ingest.py` | `sources/fca/scripts/sync.py` | FCA Handbook API terms (token required) | `fca-handbook-query` | Technical Standards not loaded; default scope is COBS 4 and CASS; the whole Handbook comes from the bulk loader |
| `ie` | `scripts/ingest_ie_cli.py` | `scripts/regen_ie_outputs.py` | Oireachtas (Open Data) PSI Licence (CC BY 4.0) | `legislation-parser-loop` | S.I.s as made, no consolidation; LRC Revised Acts not authoritative; S.I. structure derived from text markers |
| `nl` | `scripts/ingest_nl_cli.py` | `scripts/regen_nl_outputs.py` | Dutch government open data (BWB) | `legislation-parser-loop` | tables flattened; graphics counted not served; no define; article-level amendment provenance only; scheduled amendments to in-force articles are not marked per article |
| `se` | `sources/se/ingest.py` | `scripts/regen_se_outputs.py` | Swedish state legal text carries no copyright; lagen.nu code BSD-2 | none | no define; parallel-language treaty text refused; third-party, not official |
| `uk` | `scripts/ingest_uk_cli.py` | `scripts/regen_uk_outputs.py` | Open Government Licence v3 | `uk-legislation-parser-loop` | tables flattened to ' \| ' text; pre-1988 PDF-only and NI/Scotland classes out of scope |
| `guidance/eba` | `scripts/ingest_guidance.py` | `scripts/regen_guidance_outputs.py` | EBA legal notice (reproduction permitted with acknowledgement) | none | PDF only; pending amendments need reading |
| `guidance/esma` | `scripts/ingest_guidance.py` | `scripts/regen_guidance_outputs.py` | ESMA legal notice (disclaimer must travel with every transformed output) | none | PDF only; opt-in closing blocks per document |
| `guidance/fca` | `scripts/ingest_guidance.py` | `scripts/regen_guidance_outputs.py` | FCA copyright notice: redistribution barred, fixtures not committed | none | licence bars redistribution; needs poppler |
| `guidance/fca_web` | `sources/fca_web/ingest.py` | `sources/fca_web/ingest.py` | FCA copyright notice: redistribution barred, fixtures not committed | none | licence bars redistribution; pages change in place |
| `guidance/jmlsg` | `sources/jmlsg/ingest.py` | `scripts/regen_guidance_outputs.py` | JMLSG disclaimer: reproduction barred without consent, fixtures not committed | none | licence bars reproduction; PDFs placed by hand |
