# Architecture and implementation notes

Technical detail behind [`README.md`](../README.md): how the
EU and UK parsers work, how each is checked against real
text, and the tradeoffs behind each design choice. Two sources have a
different shape and their own references: the FCA Handbook API client
([`sources/fca/README.md`](../sources/fca/README.md)) is an API
client (any Handbook chapter, cached on demand; it reads no PDFs) rather
than a parser, and Sweden
([`sources/se/README.md`](../sources/se/README.md)) maps a mirrored
third-party corpus rather than parsing a primary source. The Swedish
design reasoning is summarised below; the caveats that matter before
citing anything from it are in that file. The Netherlands, Ireland, Canada
and Australia are parsers of an official source each, and their design notes
live in their own READMEs (see [Netherlands, Ireland, Canada and
Australia](#netherlands-ireland-canada-and-australia) below).

## Why this needed building

Neither EU nor UK source markup is uniform enough to trust as-is.
EUR-Lex's HTML carries a machine-readable structure (the
[ELI](https://eur-lex.europa.eu/eli-register/about.html) schema) for
recitals and articles, but not for lettered sub-points, deeper nesting,
annexes, or cross-references between amending and amended text — those
have to be recovered from table position and printed labels, not IDs.
legislation.gov.uk's CLML XML is more consistently typed, but has its
own traps: text amending *another* instrument sits disguised as
ordinary provisions, and a large Act reuses container shapes a small
statutory instrument never exercises. This project does that recovery
and checks it against the real published text (HTML/XML
and, on the EU side, the official PDF), rather than assuming either
schema is uniform.

Sweden is the case that shows how good the other two have it. It
publishes **no** machine-readable structure: statutes come as one
untagged text blob and Finansinspektionen's regulations as PDF only, in
both languages. There is no Swedish equivalent of ELI or CLML, so
provision-level structure does not exist to be recovered — it has to be
*derived*, by somebody, from prose conventions and PDF layout. That
also removes the strongest verification tool this project has: there is
no self-declared provision count to reconcile against. See "Swedish
legislation and regulator rules" below for what is done instead.

## The gateway

`gateway/` (see [`gateway/README.md`](../gateway/README.md) for the full verb-by-verb
reference) sits on top of `sources.eu`, `sources.uk`, `sources/fca`,
`sources/se`, `sources/nl`, `sources/ie`, `sources/ca`, `sources/au` and the guidance sources (`sources/eba`, `sources/esma`,
`sources/fca_guidance`, `sources/jmlsg`) and gives them one interface:
five verbs, one response envelope, source auto-detection from the
reference shape. None of the underlying packages know it exists — the
gateway is a thin adapter layer, not a rewrite.

The four guidance publishers share one `guidance` adapter, which reads
cached output from `output/guidance/<issuer>/`. Guidance has no `define`
verb. Results carry the document's legal weight and lifecycle status so
non-binding guidance is never mistaken for a rule.

`registry.py` is a hand-written dict, not a plugin protocol: adding a
source is one adapter file plus one dict entry. The thing that needs care
is detection: `detect()` takes the first adapter that claims a
reference, so an over-claiming resolver silently hijacks another source.
Swedish instruments are numbered `year:number` ("2017:630", "FFFS
2017:2"), which no EU, UK or FCA reference shape contains, and
`tests/test_lex_registry.py` asserts the non-overlap in both directions
rather than assuming it.

**Two tiers, on purpose.** Every source can emit tier 1: a flat list of
citable provisions (`{source, document_id, id, label, text, url}`),
because that's the shape every consumer actually needs for "find me the
text of X" or "search everything." Tier 2 — the full nested document
tree (recitals/articles/paragraphs/points/annexes) — is optional and
`None` where a source doesn't have one. FCA never has a tier 2: the
Handbook API returns a flat provision list with HTML content blobs, not
a hierarchy, so there is nothing to reconstruct a tree from. Sweden
does have one, because the corpus it mirrors is already a tree.

**Why FCA isn't normalised into `common/schema.py`.** The EU and UK
parsers share `common/schema.py`'s dataclasses because they're
genuinely the same shape: both walk a nested legislative document into
recitals/articles/paragraphs/points/annexes (see "How it's built"
below). Forcing FCA's flat provision-and-HTML-content API into that same
tree would mean writing a parser that invents structure the source
doesn't have, plus a verification loop to prove that invented structure
is right: ongoing cost with no benefit to the consumer.

**Sweden is the counterexample that proves the rule, not a violation of
it.** `sources/se` *is* normalised into `common/schema.py`, despite
Sweden's own publishers providing no structure at all — because the
structure is not being invented here. A third party derived it, and
what this repo adds is a mapping plus an independent check against the
regulator's PDFs. The distinction that matters is not "does the source
publish a tree" but "is someone inventing one without verifying it":
FCA would have been invention with no oracle to check against, whereas
Sweden has the published PDF as an oracle and a cross-check that uses
it. Where that oracle runs out — parallel-language treaty text, with no
single authoritative language — the mapper refuses rather than
flattening. The gateway's flat provision shape already gives
FCA everything the tree buys the other two sources for the actual
consumer-facing use case (cite this, search this) without paying that
cost. `sources/fca/` stays fetch+cache+query — see the FCA Handbook API
section below — and the gateway's tier system is what lets it sit
alongside EU/UK sources honestly, with a `None` tier 2 rather than a
fabricated one.

**`common/query.py` stays as it is.** It remains a small CLI over the
top-level `output/*.json` files only; it does not index
`output/secondary/`, `output/uk/`, FCA or any other source.
`gateway.verbs.search` covers the whole corpus (every cached
document from every source, over an in-memory SQLite FTS5 index that is
rebuilt whenever an output file has changed — see `gateway/gateway.py`), and is the tool to reach for
when "search everything" is the actual need. `common/query.py`'s
`define`/`usages` commands are useful for EU-specific glossary and usage
questions scoped to the documents it covers; it is not the
answer to "search across the whole corpus".

## Output shape (EU side)

For a given regulation, `sources.eu.export.to_json()` produces:

```json
{
  "recitals": [
    {"type": "recital", "number": 1, "id": "rct_1", "text": "...", "terms_used": [...]}
  ],
  "articles": [
    {
      "type": "article", "number": 3, "id": "art_3", "title": "Definitions",
      "paragraphs": [
        {
          "id": "003.001", "number": 1, "text": "For the purposes of this Regulation...",
          "trailing_text": "",
          "points": [
            {"id": "003.001.point_5", "key": "5", "text": "'crypto-asset' means...", "sub_points": [], "trailing_text": "", "terms_used": [...]}
          ]
        }
      ]
    }
  ],
  "annexes": [ /* three distinct shapes handled — see below */ ],
  "definitions": [
    {"term": "crypto-asset", "aliases": [], "text": "'crypto-asset' means...", "citation_id": "003.001.point_5"}
  ]
}
```

Every ID is a stable citation string (`003.001.point_5` = Article 3,
paragraph 1, point 5) — synthesized from the *printed* letter/number,
never table position, so it matches how a lawyer would actually cite
the provision.

## Validation targets

| Regulation | Recitals | Articles | Annexes | Notes |
|---|---|---|---|---|
| MiCA (EU) 2023/1114 | 119 | 149 | 6 | 3 distinct annex shapes (see below) |
| DORA (EU) 2022/2554 | 106 | 64 | 0 | Heavy "amendments to other Regulations" articles |
| GDPR (EU) 2016/679 | 173 | 99 | 0 | Oldest source (2016), same modern ELI markup |
| 37 MiCA Level 2 (Delegated/Implementing) Regulations | — | — | — | Much shorter/simpler documents; exercised several structural variants (formula tables, multi-key-format point lists) the three above didn't |

Three structurally distinct regulations plus 37 shorter
delegated/implementing acts is good evidence the parser generalises,
not proof it handles every EU regulation. If you find a gap, a PR (or
an issue with the specific HTML that broke it) is useful.

On the Swedish side, coverage is measured over the entire mirrored
corpus rather than a sample: nearly all statutes and every FFFS map, and
the exceptions (95 statutes) are refused explicitly rather than silently
mangled (see "Swedish legislation and regulator rules"). Six
financial-services FFFS are additionally cross-checked against
Finansinspektionen's own PDFs.

The pipeline is designed to be deterministic: wiping every
derived/cached file and regenerating from the raw source documents
produces byte-identical output. `scripts/regen_{eu,uk,se}_outputs.py`
each rewrite their source's outputs unconditionally for that reason.

## UK legislation

`sources/uk/` converts UK statutory instruments (CLML XML) into the same
shared JSON shape — `sources.eu` and `sources.uk` both emit the
dataclasses in `common/schema.py`, so a caller reading both
jurisdictions needs no branch on which parser produced a given file.

**Fetching needs no browser.** Unlike EUR-Lex (which needs a real
browser, driven by Playwright; see the README's Quick start),
legislation.gov.uk serves its `data.xml` endpoint with a
plain 200 response to an ordinary HTTP request. `sources/uk/fetch.py` is
a stdlib `urllib` download, no Playwright involved.

| Instrument | Articles | Annexes | Definitions | Notes |
|---|---|---|---|---|
| The Payment Services Regulations 2017 (`uksi/2017/752`) | 166 | 10 | 123 | |
| The Electronic Money Regulations 2011 (`uksi/2011/99`) | 88 | 7 | 82 | |
| The Money Laundering, Terrorist Financing and Transfer of Funds (Information on the Payer) Regulations 2017 (`uksi/2017/692`) | 146 | 12 | 241 | Terms are frequently redefined per-Part with genuinely different meanings; every definition *site* is preserved (disambiguated ids), not deduplicated by term text |

`output/uk/*.json` is regenerable working data, not hand-maintained —
like `output/*.json` and `output/secondary/*.json` on the EU side, it
must be refreshed after any parser change: `.venv/bin/python
scripts/regen_uk_outputs.py`.

> **Citing provisions.** Read the `label` field. The dataclass names
> (`Article`, `Paragraph`, `Point`, `Annex`) are EUR-Lex-flavoured and
> are *not* the legally correct words for
> UK material — what this codebase calls an `Article` is a *regulation* in a
> UK statutory instrument and a *section* in a UK Act. `label` carries the
> correct citation for every jurisdiction (`"regulation 5(1)(a)"`,
> `"section 21(2)"`, `"Article 5(1)(a)"`). Never build a citation from the
> class name.

**Known limitations.** Table row/column structure inside a schedule is
flattened into separated, readable text (`" | "` between cells) rather
than preserved as structured rows/columns — reversible later if a
document shows tables need first-class structure. Primary legislation
(Acts: sections rather than regulations, far larger than the statutory
instruments) and point-in-time versions (`--date YYYY-MM-DD`) are
supported. A deliberate fail-loud tripwire (`NotImplementedError`,
naming the offending tag and nearest id-bearing ancestor) fires if the
walker meets an unhandled element shape at Body level, rather than
silently dropping content. Out of scope: pre-1988 PDF-only legislation
and Northern Ireland/Scotland-specific document classes.

**What the mechanical invariants prove, and what they don't.** Every UK
document is checked against `common/invariants.py` before being
considered done — provision counts reconcile against the source's own
declared totals, every id is present and unique, glossary entries
aren't bare terms, amendment notes resolve, and parsed text for every
provision is checked both for invented content and for silently
dropped spans, one node at a time. A clean run means "no invention, no
dropped run, no wholly silent unit — within what these checks know how
to look for." It is **not** proof of an exact match to source: known
blind spots include source documents that (rarely) reuse the same id on
two elements, and a narrow class of word-for-word substitution where
every substituted word already occurs elsewhere in the same subtree.
This is a stronger bar than count-only checks, which pass content loss
and text gluing, but it is a bar, not a guarantee.

## Swedish legislation and regulator rules

`sources/se/` covers Swedish statutes (SFS) and Finansinspektionen's
FFFS regulatory code. It is the one source in this repo that does not
parse a primary publisher, and the reasoning is worth setting out
because it inverts the approach taken everywhere else.

### Why nothing is parsed directly

Three Swedish sources were assessed against each other:

| Source | Text | Authentic? | Machine-readable? |
|---|---|---|---|
| `svenskforfattningssamling.se` | As-enacted, 2018 onward only | **Yes** — e-stamped official PDF | PDF only |
| `rkrattsbaser.gov.se` | Consolidated | No | No — one untagged blob |
| `data.riksdagen.se` (HTML) | Consolidated | No | Partially — anchors, no typed tree |

**Nothing gives authentic *and* consolidated *and* structured — at most
two.** That is not a limitation of this project; it is how Sweden
publishes. The same trade already exists on the EU and UK sides
(legislation.gov.uk's consolidated text is not the authentic printed
instrument either), so this source takes consolidated + structured and
records the fact in every document rather than only in a README.

`data.riksdagen.se`'s HTML rendering is the best primary option — it
carries real anchors (`a.paragraf name="K1P1"`, `h3 name="K1"`), a
`div.sfstoc` chapter inventory, and resolved cross-references, over
plain HTTP with no WAF. It is used by the cross-check. But FFFS
regulations have no HTML at all, so a complete source would need PDF
structural extraction.

### What is mirrored, and why that is not a dependency

[lagen.nu](https://lagen.nu/) — a non-profit service running since 2004
on the open-source [`ferenda`](https://github.com/staffanm/ferenda)
engine (BSD-2) — had already solved both halves, including parsing FI's
PDFs into `kapitel`/`paragraf`/`stycke`/`punkt` with source page
numbers retained. It publishes the whole corpus as gzipped NDJSON, one
artifact per line, no key or registration.

So `sources/se/` maps that corpus instead of writing a parser.
Two deliberate constraints keep this from becoming a dependency on a
volunteer project:

- **Mirrored, never called.** `source_documents/se/{sfs,foreskrift}.ndjson.gz`
  (44 MB / 83 MB) is fetched once and treated exactly as a cached
  EUR-Lex HTML capture is. `ingest()` makes no network call. `ferenda`
  is BSD-2, so in the worst case the corpus is rebuildable.
- **Verified, never trusted.** lagen.nu states its reformatter *"kan
  också införa fel"* — can introduce errors. That is the same class of
  risk as this repo's own parsers, not a lesser one.

Licence is clean for this scope: Swedish state legal text and agency
decisions carry no copyright and reuse is explicitly encouraged. The
volunteer-written `kommentar`/`begrepp` editorial layer is deliberately
not taken — primary text only.

### Verification without a provision count

The UK side reconciles against CLML's self-declared `NumberOfProvisions`.
Sweden has no equivalent, so `sources/se/verify_pdf.py` uses the one
oracle that does exist: the PDF the regulator actually published.
lagen.nu tags every node with the `page` it came from, and
`common/pdf_text.py` already emits page-delimited text, so the check is
**page-scoped** — text that is real but attributed to the wrong page
still fails, which a whole-document word check would miss.

It is deliberately one direction. It catches text that was invented,
moved or mangled; it cannot see a provision dropped entirely, because a
dropped provision leaves no node to check. Read a clean run the way
`common/invariants.py` asks its UK result to be read.

Spot-check result: 1,272 provisions across six financial-services FFFS,
one flagged: a four-column form table whose stacked headers were
interleaved, the same table-flattening limitation `sources/uk`
documents for schedules. `sources/se/tests/` corrupts a real provision
three ways and asserts each is caught; a checker that reports nothing is
otherwise indistinguishable from one that does nothing.

### Mapping, and the two fields Sweden needed

| Swedish unit | Class | `label` |
|---|---|---|
| `kapitel` | grouping only | — |
| `paragraf` (§) | `Article` | `"3 kap. 8 a §"` |
| `stycke` | `Paragraph` | `"3 kap. 5 § andra stycket"` |
| `punkt` | `Point` | `"1 kap. 2 § första stycket 1"` |
| `bilaga` | `Annex` | `"Bilaga 1"` |

Section numbering **restarts per chapter**, so `5 §` is unique only
within its kapitel — but only 602 of 11,236 statutes have chapters at
all, so both forms are normal and `label` carries whichever applies.
Binding rules and non-binding `allmänna råd` share one numbering series
in FFFS; that distinction survives in `Article.type` rather than being
flattened, because treating general guidance as a binding rule is a
legal error, not a cosmetic one.

`common/schema.py` carries two optional fields for this,
`in_force_from` and `ceases`, alongside the other optional fields
(`label`, `amendments`, `ordinal`).
`sources/eu/tests/test_eu_regen.py`'s `NEW_KEYS` set is where such an
addition is recorded. Everything else Swedish is carried by
`label`, which exists precisely so a jurisdiction's own citation form
survives without renaming EUR-Lex-flavoured classes.

**Those two fields exist because consolidated Swedish text prints a
provision twice when an amendment is pending** — the version in force
(`ceases`) and the one replacing it (`in_force_from`), under the same
number, with the future twin carrying no id of its own. Both are kept,
each dated, the future twin keyed by its effective date. This is the
same id-collision case `common/invariants.py` documents for UK
(`uksi/2011/99`); Sweden meets it on its first document.

`define` is unsupported: Swedish statutes do define terms, but the
corpus does not mark them up, so a glossary would have to be invented.

### Coverage and scope

**About 99% of statutes (11,141 of 11,236) and every FFFS (171)** map,
measured by running the mapper over the whole corpus rather than a
sample. The 95 failures are
parallel-language convention text (a treaty enacted with authentic
English/French/Swedish side by side): `UnmappedNode` is raised and
ingest returns `unsupported`, because a provision with no single
authoritative language cannot be flattened to one without silently
picking a version of the law. Graphics with no text alternative are
dropped but **counted** in `graphics_omitted` (72 corpus-wide), the
same gap `sources/eu` records for 32024R1503's formula image.

`output/se/` holds 262 documents, not the mirror's 26,214, and the
bound is **search latency, not disk**. Converting everything is cheap
(seconds, a few hundred MB), but `gateway.verbs.search` builds its FTS index in
memory and never writes it to disk — deliberately, so a search cannot serve a stale answer.
The index is reused inside one process only while every output file is unchanged (each
adapter's `cache_files()`, compared by size and modification time before every search), so
corpus size is paid by the first search of a process and by the first after any change: 262 documents
/ 40,832 provisions take about 0.3s, the whole mirror / 1,043,456 provisions
13-15s. The scope lives in `sources/se/scope.py`: every FFFS, plus
every statute they are made under (derived from each regulation's
`bemyndigande` field, so it self-maintains), plus 26 verified framework
acts — needed because `bemyndigande` names the *förordning* that
delegates power to FI, never the *lag* above it.

Widening the scope is a one-line change. Full-corpus conversion only becomes sensible if
the gateway persists its search index on disk, which is its own decision:
the in-memory index is still built once per process.

### Everything here is Swedish

FI's English FFFS PDFs state on page 1 that the translation *"is
furnished for information purposes only and is not itself a legal
document"*, cover 97 of 126 in-force base regulations, and lag roughly
a year. SFS 2017:630 has no official English at all, Sweden runs no
systematic translation programme, and EUR-Lex's national-implementing-
measures records render "Translation failed" for Swedish entries. There
is no upstream English to lean on, so the Swedish text is stored as
canonical, `document.language` is always `"sv"`, and nothing is machine
-translated.

## Netherlands, Ireland, Canada and Australia

Each is a self-contained parser of an official publication, mapped into the
same schema, with its own gate and its own README holding the detail. Two
rules carried over from Sweden and the UK apply to all four:

- **Extra fields live in the source's own schema subclasses**
  (`sources/<name>/schema.py`), not in `common/schema.py`, so EU and UK output
  does not change shape. Canada's structured tables, `quoted` flag and
  footnote markers, the Dutch `subtitle`, and the Irish version fields are
  examples.
- **A citation never invents a number.** Where the source prints none, the
  label names what is counted (`tweede alinea`, `ongemarkeerd onderdeel
  (positie n)`, `table row n`), and a definition is cited by its term
  (`artikel 1:1, onder "aanbieden"`, the way Dutch drafting cites it). Each
  gate fails two units sharing a label or an id.

| source | official text read | language | gate | README |
|---|---|---|---|---|
| `nl` | BWB toestand XML (consolidated) | Dutch | `common/invariants.py::check_nl_document` | [`sources/nl/README.md`](../sources/nl/README.md) |
| `ie` | Irish Statute Book XML and HTML; Law Reform Commission revised Acts | English | `sources/ie/invariants.py::check_ie_document` | [`sources/ie/README.md`](../sources/ie/README.md) |
| `ca` | Justice Canada LIMS XML (consolidated) | English (French not served) | `common/invariants.py::check_ca_document` | [`sources/ca/README.md`](../sources/ca/README.md) |
| `au` | Federal Register of Legislation Word compilations | English | `sources/au/invariants.py::check_au_document` | [`sources/au/README.md`](../sources/au/README.md) |

Each gate reads the same source file the parser reads, so an error in the
source itself is invisible to it. That is why Canada also has an HTML
cross-check against Justice Laws (`sources/ca/verify_html.py`), partly run so
far because the site's bot check needs a person for every page.

## How it's built

- **Schema-first, ID-keyed walking** (`sources/eu/core.py`) — recitals and articles are walked directly by their `rct_N`/`art_N` ids, since EUR-Lex's ELI markup already tags them explicitly. No generic whole-document recursion.
- **Table-walking only where the schema genuinely has no id** (`sources/eu/points.py`) — lettered/numbered sub-points are plain `<table>`s with no id at all; the printed key (`(a)`, `15.`, a quoted amendment key) is read from the cell and used to synthesize the citation id, recursively, to at least 3 levels of nesting.
- **Annexes, handled as three genuinely different structures** (`sources/eu/annexes.py`): Parts + numbered items, a literal data table, and infringement lists with bare-`<span>` content instead of `<p>`.
- **A verify loop, not just "no exceptions raised"** — every parser change is checked against the actual Official Journal PDF text (`common/pdf_text.py`, via `pypdf`; `pdfminer.six` silently drops body text from these PDFs) as independent ground truth, plus a whole-document review of every article and recital before a regulation is called done. A parser can run cleanly to completion and still be silently wrong, so "no exceptions" is never the bar.

## Defined-terms glossary + usage tagging

Defined terms are used throughout legislation and present an
interesting challenge. `sources/eu/definitions.py` extracts a
regulation's own glossary; `common/tagging.py` tags every place a
defined term is actually used (jurisdiction-neutral — the UK parser
shares it), so a caller doesn't have to re-derive "does this article use
a term that's specially defined elsewhere?" itself.

**Extraction** finds every `Definitions` article (by title, not a
hardcoded article number — it's Article 3 in MiCA/DORA, Article 4 in
GDPR) and matches entries like `'crypto-asset' means...`. Two real
variants show up in practice and are handled: multi-term alias
definitions (`'distributed ledger technology' or 'DLT' means...` — both
terms resolve to the same entry) and qualifier-phrase definitions
(`'consent' of the data subject means...` — the quoted term isn't
immediately followed by "means").

**Usage tagging** is the harder problem: "consent" also needs to match
"consented," "consenting," "consents" elsewhere in the text. The
obvious approach — generate inflected forms from each term — turns out
to be wrong, because some terms are *themselves stored in plural form*
in the source ("funds", "clients", "crypto-assets" are the printed
definitions, not their singulars). So matching runs a small stemmer over
*both* the glossary term and every body-text word before comparing,
symmetrically — a plural-form definition still matches a singular
occurrence and vice versa, without needing to know in advance which
direction any given term happens to be defined in. Multi-word terms are
matched by stemming each word in the phrase and sliding a same-length
window across stemmed body text, with the longest match at any position
winning (so a compound term like "critical ICT third-party service
provider" isn't also separately tagged via its own shorter sub-phrase).

Tagged usages are stored as a deduplicated `{term, citation_id}` list
per paragraph/point/recital — deliberately *not* character offsets,
since those go stale the moment text is re-rendered; a display layer
can cheaply recompute exact positions from the already-known,
already-verified term list at render time.

Known limitation: a generic use of a defined word can be tagged (for
example "process" in a GDPR article that does not mean the defined
data-processing concept). This is accepted rather than special-cased.

## Querying

`common/query.py` is a small CLI over every JSON file in `output/`,
with three distinct commands rather than one generic search — because
"how is X defined" and "tell me about safeguarding" need different
tools and different confidence levels:

```bash
# Exact glossary lookup — matches the canonical term or any alias (e.g. "DLT").
.venv/bin/python -m common.query define crypto-asset

# Every citation where a defined term is actually used — backed by the
# already-verified terms_used tagging above, not a fresh text search.
.venv/bin/python -m common.query usages consent --regulation gdpr

# Full-text search (SQLite FTS5, stdlib — no new dependency) for anything
# that isn't a known defined term. Takes multiple queries on purpose: query
# expansion ("safeguarding" -> "safeguarding", "custody", "segregation of
# client funds") is the caller's job, not the tool's.
.venv/bin/python -m common.query search "safeguarding" "custody" --regulation mica --limit 10
```

Loads and re-indexes everything fresh on every invocation rather than
maintaining a persistent index — the corpus is small enough (a few MB)
that this is cheap, and it means a query can never return
a stale answer against a regenerated output file. No embeddings/vector
search; if `search` with reasonable query expansion doesn't surface
something, that's a real signal the regulation doesn't cover it, not a
reason to reach for a bigger hammer pre-emptively.

## Calling `ingest()` from another process

For a caller in a different repo/process,
`sources.eu.ingest.ingest(reference_or_url: str) -> dict` is the public
contract — no CLI subprocess needed:

```python
from sources.eu.ingest import ingest

result = ingest("Regulation (EU) 2023/1114")
```

It always returns a result envelope, never raises:

```json
{
  "status": "ok",       // "ok" | "blocked" | "not_found" | "error"
  "celex": "32023R1114",
  "qa_status": "unreviewed",  // "full" (human-QA'd per conversion-index.json) | "unreviewed" (parsed cleanly, never QA'd) | null
  "path": "output/ondemand/32023R1114.json",  // set only when status is "ok"
  "error": null          // message, set on any non-"ok" status
}
```

`sources.uk.ingest.ingest` and `sources.se.ingest.ingest` follow the
same convention (status dict, never raises), with two differences worth
knowing. UK adds `force=True` to re-fetch; EU's always short-circuits on
a cache hit. **Sweden makes no network call at all** — it reads the
local mirror under `source_documents/se/`, so its failure modes are
"mirror absent" and "document not in mirror" rather than fetch errors.
It also has a status the others do not: `unsupported`, a deliberate
refusal when a document contains parallel-language treaty text the
mapper will not flatten. Treat that as a correct answer, not a bug.
Converting more than a handful of Swedish documents should go through
`sources.se.scripts.convert` instead, which makes one pass over the
dump rather than re-scanning it per document.

Output lands at `output/ondemand/<celex>.json`, separate from the
curated `output/*.json` / `output/secondary/*.json`. The CLI wrapper
(`scripts/ingest_cli.py`) exits 0 only when `status` is `"ok"` and
non-zero otherwise, so a caller driving this via a shell command can
branch on exit code alone.

## Directory/env var configuration

By default, source documents live in `source_documents/` and converted
JSON lands in `output/`, both inside this repo. To put either somewhere
else (e.g. output living outside the repo entirely), copy
`.env.example` to `.env` and set `LEXPARSER_SOURCE_DIR` /
`LEXPARSER_OUTPUT_DIR` (or `LEXPARSER_CONVERSION_INDEX` for the
project-level conversion index) — see `common/paths.py`. The directory
settings are used by the fetch/ingest scripts, `common.query`, and
`scripts/batch_parse_secondary.py`; `sources.eu.export` already takes an
explicit output path as its second argument.

## Test suite notes

The test suite checks the parser against real, specific regulation
text, not synthetic fixtures — so it needs MiCA/DORA/GDPR fetched first
(see the README's Quick start section) and saved to
`source_documents/mica.html`, `dora.html`, `gdpr.html` (exact names
matter, PDFs not required for the tests themselves). Any test needing a
document you haven't fetched skips cleanly rather than failing.
`tests/test_secondary.py` and part of `tests/test_definitions.py`
additionally check specific MiCA Level 2 (delegated/implementing)
instruments — skip if you haven't fetched those too, no separate setup
needed beyond fetching the same way.

The Swedish tests follow the same skip-cleanly rule but need different
fixtures: `sources/se/tests/` wants the mirror (`source_documents/se/*.ndjson.gz`,
two `curl` commands in `sources/se/README.md`) plus one FFFS PDF and
artifact for the cross-check tests, and `tests/test_lex_adapter_se.py`
wants `output/se/` built by `sources.se.scripts.convert`. Unit-level
tests there — label construction, the pending-amendment twins, refusal
of unmapped node types — run on small inline fixtures and need nothing
fetched, because they encode rules rather than sample a corpus.

Fetched HTML/PDF are cached into `source_documents/<celex>.{html,pdf}`
— the same directory `tests/test_generic_invariants.py` scans. Fetching
a document the parser can't fully handle yet will make that document's
structural-invariant tests fail until you remove the cached files;
that's the invariants suite deliberately picking up whatever's on disk,
not a bug.
