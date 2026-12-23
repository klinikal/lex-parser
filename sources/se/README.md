---
source: "se"
title: "Sweden (lagen.nu mirror, checked against regulator PDFs)"
jurisdiction_key: "se"
language: "sv"
authority: "third-party"
fetch: "urllib"
licence: "Swedish state legal text carries no copyright; lagen.nu code BSD-2"
redistributable_fixtures: true
entry_point: "sources/se/ingest.py"
regen: "scripts/regen_se_outputs.py"
gate: "sources/se/invariants.py::check_se_document"
proves: "Every text-bearing node of the lagen.nu tree appears in what the gateway adapter serves (containment, not counts); a separate PDF page cross-check finds invented, moved or mangled words."
does_not_prove: "Reordering or duplication; a provision dropped entirely (the PDF check is one direction only); anything about lagen.nu's own errors beyond the PDF spot-checks."
verbs: ["get", "ingest", "search", "validate"]
status: "validated"
limits: ["no define", "parallel-language treaty text refused", "third-party, not official"]
caller_traps: ["twin provisions", "no define", "third-party", "Swedish only"]
skill: "none"
---

# Sweden (lagen.nu mirror, verified against regulator PDFs)

## Read this first

- **Provisions awaiting amendment appear twice.** Consolidated text prints the version in force now (`ceases`) and the version replacing it (`in_force_from`) under one number; both are returned, each dated, the future twin keyed by its effective date. Check the dates before quoting.
- **Third-party, not official.** lagen.nu's own disclaimer says its reformatter "kan också införa fel" (can also introduce errors) and its text derives from a consolidated database that itself warns of errors. It is cross-checked, not trusted.
- **Swedish only.** `document.language` is always `"sv"`; nothing is machine-translated. FI's English FFFS PDFs say on page 1 that the translation is "not itself a legal document", cover part of the base only and lag by about a year; SFS 2017:630 has no official English version.
- **No `define`.** lagen.nu does not mark up defined terms, so a glossary would be invented; the verb is omitted, not answered empty.
- **Binding versus guidance.** FFFS mix *föreskrifter* with non-binding *allmänna råd*; guidance is its own provision typed `allmanna_rad`, cited through its parent. `_paragraphs()` raises on any unrecognised child type rather than filtering.
- **FFFS annexes** become a synthetic `Annex` (each `rubrik` an `AnnexPart`); text between provisions is `trailing_text`. Provision-less FFFS (65 of 171) are served as the document's own body (`Annex.type == "text"`).
- **Citation is two-level:** "1 kap. 2 §" and "1 kap. 2 § andra stycket"; numbering restarts per chapter, and most statutes have no chapters.
- **Coverage.** About 99% of statutes and all FFFS map. Parallel-language treaty text raises `UnmappedNode` and ingest returns `unsupported`; graphics are counted in `graphics_omitted`.
- **The PDF cross-check is one direction only:** it sees invented words, not a provision dropped entirely. The mapping invariant also requires unique ids, but cannot see reordering or duplicated text; `redaktionell` (lagen.nu's own notes) is its one named exclusion.
- **The mirror holds fewer FFFS than FI's own list** (and nothing recent): check FI's list before concluding a regulation does not exist. It is mirrored, not called; the scope is a choice of what to serve (see "What gets converted"), no longer bounded by search cost.

## What the source is

Self-contained source module (code, docs and tests under `sources/se/`).

**Gateway verbs:** `gateway.cli get "1 kap. 1 § lag (2017:630)"`
works. `get`, `search`, `validate` and `ingest` are supported; `define` is not
(see below).

Sweden does not work like the other sources, and the difference is
worth understanding before touching anything here.

### Why this source is shaped differently
The other primary-text sources publish machine-readable structure: EUR-Lex
has ELI HTML, legislation.gov.uk has CLML XML with a self-declared
provision count, the FCA Handbook API returns JSON. **Sweden publishes
none of these.** Statutes come as an untagged text blob; Finansinspektionen's
FFFS regulations are PDF only, in both languages. There is no Swedish
equivalent of CLML, so any provision-level structure is *derived* by
somebody's parser rather than read off the source.

Rather than write a bespoke parser and a PDF extractor, this module
consumes an existing derivation and checks it against the regulator's own PDFs.

### Third-party source — read this before relying on anything here
The structured corpus comes from **[lagen.nu](https://lagen.nu/)**, a
Swedish legal-information service running since 2004 on the open-source
[`ferenda`](https://github.com/staffanm/ferenda) engine (BSD-2). It is
**not an official source** and carries no authority.

Three caveats, none of which cancel out:

1. **The structure is machine-derived.** lagen.nu's own disclaimer
   (`/om/ansvarsfriskrivning`) states that its texts are reformatted by a
   program which adds headings, paragraph divisions and cross-references,
   and that *"det här programmet kan också införa fel"* — the program can
   introduce errors. This is the same class of risk as our own parsers,
   not a lesser one.
2. **The text is not authentic.** It derives from Regeringskansliet's
   consolidated database, which itself warns of errors (notably missing
   annexes). The authentic text of a statute is the printed SFS, or — for
   instruments from April 2018 onward — the e-stamped PDF at
   [svenskforfattningssamling.se](https://svenskforfattningssamling.se/).
   Nothing in this module is authentic text.
3. **It is a volunteer project.** Single-maintainer, non-profit, no SLA.

**So we mirror rather than call.** The dumps are fetched once into
`source_documents/se/` and treated exactly as a cached EUR-Lex capture is:
a source document under our control. There is no runtime dependency on
lagen.nu being up, unchanged, or still funded. `ferenda` is BSD-2, so the
corpus is rebuildable from the same primary sources.

**And we verify rather than trust** — see the cross-check below.

#### Licence

From lagen.nu's API page: *"Statlig lagtext och myndighetsbeslut omfattas
inte av upphovsrätt; rättsfallsreferat får återges fritt med angivande av
källan (Domstolsverket). Återanvändning uppmuntras."* — state legal text
and agency decisions are not subject to copyright, and reuse is encouraged.
Statutes (`sfs`) and agency regulations (`foreskrift`), which is all this
module takes, carry no copyright claim.

**Not taken:** the `kommentar` and `begrepp` sources — volunteer-written
editorial commentary, explicitly non-binding, and not primary text.

Where SFS text is fetched directly from `data.riksdagen.se` (used by the
cross-check), the Riksdag's open-data terms require attribution: *"Ange
dock alltid Sveriges riksdag som källa."*

### Everything here is in Swedish
Finansinspektionen publishes English FFFS PDFs, but page 1 of each reads:
*"This translation is furnished for information purposes only and is not
itself a legal document."* Coverage is partial (97 of 126 in-force base
regulations), runs roughly a year behind, and consolidated English versions
are rare. The AML Act (SFS 2017:630) has no official English translation at
all, and Sweden runs no systematic translation programme.

**The Swedish text is the law.** Any English is a convenience layer and
must be flagged as such. Nothing in this module machine-translates.

## Fetch and versions

### Write order
`ingest` and `scripts/convert.py` run the gate (`check_se_document` over the provisions the adapter builds from the JSON about to be written) before writing. A parse that fails goes to `output/se/_failed/` (never served) and `ingest` returns `gate_failed` with `kept_existing`: a first ingest that fails serves nothing (so it is not answered `ok` on the next call); a re-ingest that fails keeps the previously served file. `gateway.adapters.se.documents()` ignores a file whose name is not `<series>-<year>-<number>.json`.

### Mirroring the corpus
```bash
mkdir -p source_documents/se && cd source_documents/se
curl -L -C - -O https://lagen.nu/dumps/sfs.ndjson.gz          #  44 MB, 11,236 statutes
curl -L -C - -O https://lagen.nu/dumps/foreskrift.ndjson.gz   #  83 MB, 15,073 agency regs
```

Gzipped NDJSON, one artifact per line, self-contained (each carries its own
cross-references). `GET https://lagen.nu/api/v1/dumps` is the manifest;
downloads support range requests, so an interrupted fetch resumes with `-C -`.

**Known coverage gap:** the mirror holds 171 FFFS, against 398 entries
(126 base regulations) on FI's own Swedish list, and nothing from 2026.
Treat the mirror as substantial but *not* complete for FFFS. Check
[FI's list](https://www.fi.se/sv/vara-register/fffs/forteckning-fffs/)
before concluding a regulation does not exist.

### What gets converted, and why not everything
The mirror holds 26,000+ documents. Converting the lot is cheap (seconds,
a few hundred MB), and search cost no longer rules it out: the gateway keeps its
index on disk (`output/.index/lex.sqlite`, see `gateway/index.py`), a query reads
the index and not the documents, and only a changed document is re-indexed. What is
still paid is the one-off indexing of what is converted (about 12s and 360MB for the
279,000 units now cached; the whole mirror's 1,043,456 provisions would be about
four times that `[UNVERIFIED: extrapolated, not built]`). The scope is therefore a
product choice: ~11,000 unrelated statutes would be searchable, and would
crowd the results of anyone asking about financial regulation. The scope is
declared in one place, `sources/se/scope.py`, and built three ways:

1. **Every FFFS** — Finansinspektionen's whole regulatory code, 171 documents,
   unfiltered.
2. **Every statute those FFFS are made under**, derived from each regulation's
   `bemyndigande` field rather than curated — 72 statutes, and self-maintaining:
   a new FFFS citing a new ordinance pulls it in on the next run.
3. **A seed of 26 framework acts**, each verified present in the mirror.
   Derivation misses these because `bemyndigande` names the *förordning*
   (ordinance) that delegates power to FI, never the *lag* (act) above it —
   and the act is what a person actually cites.

```bash
.venv/bin/python -m sources.se.scripts.convert           # the declared scope, ~4s
.venv/bin/python -m sources.se.scripts.convert --list    # what would be converted
.venv/bin/python -m sources.se.scripts.convert 2015:1016 # plus named extras
```

To widen the scope, add a number to `SEED_STATUTES` or pass ids. A document
outside the scope still ingests on demand (`gateway.cli ingest "..."`).

Three statutes that FFFS cite as their empowerment are **not in the lagen.nu
mirror** (`2007:529`, `2014:669`, `2024:329`); the converter names them on
every run.

## Mapping to the shared schema

### Using it
```bash
.venv/bin/python -m gateway.cli get "1 kap. 1 § lag (2017:630)"      # a statute provision
.venv/bin/python -m gateway.cli get "FFFS 2017:11" --limit 20        # an agency regulation
.venv/bin/python -m gateway.cli search "penningtvätt" --source se
.venv/bin/python -m gateway.cli validate "1 kap. 1 § lag (2017:630)" --quote "Denna lag syftar till"
```

Ingest reads the local mirror and performs **no network call**, unlike the
other sources, where ingest fetches.

#### Citing Swedish provisions

Read the `label` field, as everywhere else in this repo. The dataclass names
are EUR-Lex-flavoured; what the code calls an `Article` is a *paragraf* (§) in
Swedish law.

Swedish citation is two-level and **both levels are addressable**:

| Citation | What it returns |
|---|---|
| `1 kap. 2 §` | the whole provision (all its sub-paragraphs) |
| `1 kap. 2 § andra stycket` | just the second sub-paragraph |
| `1 kap. 2 § första stycket 1` | point 1 of the first sub-paragraph |
| `Allmänna råd till 1 kap. 2 §` | the non-binding guidance attached to that provision |

A provision with a single `stycke` collapses the first two forms into one unit
rather than emitting a duplicate. Section numbering **restarts in each
chapter**, so `5 §` is unique only within its kapitel — but only 602 of 11,236
statutes have chapters at all, so both `5 §` and `3 kap. 5 §` are normal.
Never build a Swedish citation from `number`; `label` carries whichever form
applies.

#### Provisions awaiting amendment appear twice

This is the one behaviour most likely to catch a caller out, and it is
deliberate. Consolidated Swedish text prints a provision **twice** when an
amendment is pending — the version in force now and the version replacing it,
under the same number:

```
$ gateway.cli get "1 kap. 2 § lag (2017:630)"
  1 kap. 2 §   ceases=2026-11-20
  1 kap. 2 §   in_force_from=2026-11-20
```

Both are returned, each carrying `in_force_from`/`ceases`. **Check those dates
before quoting a provision as current.** Silently returning one of the two
would answer "what does 2 § say" with a date-dependent guess, which is exactly
the failure this repo exists to refuse. In the source the future twin has no
id of its own, so it is keyed by the date it takes effect.

Repealed stubs carry no designation field, so their real number is read from
their text ("13 f § Har upphävts ..." is `13 f §`, `number` "13 f"; a repealed
chapter is `13 kap.`). A bare "Allmänna råd" block with no § is cited through
the preceding provision (`Allmänna råd till 3 §`); several such blocks in one
document share a label and are told apart by the `#n` id suffix. The gate fails
any "None" in an id, label or number.

The twin is not the only id-less node: repealed (`upphavd`) provisions and
`allmanna_rad` blocks can lack an id too. Every child id is built from the id
its parent was actually given (`1 kap. 2 §@2026-11-20S1.1`, never `NoneS1`); an
article id that still repeats gets a `#2`, `#3` suffix, and an id-less `bilaga`
is numbered `bilaga_<n>`. `check_se_document` fails any duplicate id and any id
built from a missing one (issue #19: before this, colliding ids passed the
containment check and the gateway served one provision's text for another's).

#### FFFS have no `bilaga` nodes — the form annex is a trailing run

None of the mirrored FFFS emits a `bilaga`. Their form annexes are a
long run of top-level `stycke`/`tabell`/`rubrik` **after the last paragraf**,
and it is a large share of the text: about 35% of all FFFS text, and 93% of
some regulations (FFFS 2019:22).

Everything after the last provision therefore becomes a synthetic `Annex`,
with each `rubrik` opening a new `AnnexPart` so the form's own section
headings survive as structure. Text sitting *between* two provisions is a
different case — a stray table — and still attaches to the provision it
follows as `Article.trailing_text`.

Gluing that run onto the last provision's `trailing_text` would attribute a
whole application form to an unrelated §, and would hide it from the gateway,
whose flat provision list (`gateway/adapters/se.py`) is what `get`/`search`/
`validate` read. So the adapter serves both `trailing_text` and annexes.

**Labels in form annexes repeat, because the source repeats them.** FFFS
2023:12 carries four separate applications, each with its own "1 Allmänt" and
"1.1 Grundläggande uppgifter". Provision **ids** are positional and unique;
labels reflect what is printed.

#### FFFS with no provision at all

Some FFFS (65 of 171) have no paragraf: whole regulations of *allmänna råd*
(FFFS 2014:11, 2023:20), plus amending regulations that are one long run of
`stycke`. Classing their text as preamble would serve zero provisions with
`status: "ok"`. Such a document's text is structured the same way as a form annex
(headings open parts, each text node is an item) but as the document's own
body: `Annex.type` is `"text"`, its id `"text"`, and labels never say
"Bilaga" for a document that has none. Preamble before a first provision
(an FFFS `ingress`, a statute's enacting formula) is served as one unit,
`preliminary`/"Ingress"; transitional provisions (*övergångsbestämmelser*,
which are binding) as `overgangsbestammelser.N`. A `rubrik` over a provision
travels on the unit as `title`: reachable, but not full-text searched, the
same treatment EU and UK headings get.

#### Binding rules and general guidance

FFFS mix binding rules (*föreskrifter*) with non-binding general guidance
(*allmänna råd*) under one numbering series, and 366 of the 383 guidance
blocks sit **inside** a provision rather than beside one. The mapper filters
nothing silently: it raises on any child type it does not recognise, because a
quiet filter once dropped every inside-provision guidance block. Guidance is emitted as
provisions of its own, typed `allmanna_rad` in `Article.type` and cited
through their parent (`Allmänna råd till 1 kap. 2 §`), so a consumer can tell
a binding rule from guidance without reparsing. Treating guidance as a binding
rule is a legal error, not a cosmetic one.

#### A list misread as a new provision is folded back (#23)

lagen.nu sometimes reads the items of a list ("Följande bestämmelser ... ska
tillämpas: första stycket och 2 § om ...") as a second, id-less `paragraf`
repeating a number already used, so `get "4 kap. 1 §"` returned the real
provision plus a fragment per item. `sources/se/artifact.py` folds such a node
into the preceding provision as points (`4 kap. 1 § 1`, `4 kap. 1 § 2`, ...).
The test is narrow on purpose: no id, no repeal marker, the same effective date
as the provision it follows, and a first line that starts with a lowercase
letter (a provision never does). Seven nodes in three documents (1995:1559
ch. 2, 3, 4, 6; 1982:713 ch. 6 a, 15 a; 2004:46 ch. 8) qualify. Other id-less
repeats are real provisions under a repeated or wrong number; they are not
folded, and `check_se_document` fails any document that serves more undated
duplicate labels than `SE_KNOWN_DUPLICATE_LABELS` records for it.

#### A stray Tamil sign is read as an en dash (#58)

lagen.nu's PDF extraction puts U+0BC5 where FFFS 2015:10 and 2015:21 have an en dash ("3-8 §§", "andra-fjärde"). `sources/se/nodes.py` reads it as U+2013 so the output keeps the printed dash.

#### Known source defects in formula text (#66)

Some FFFS formulas come out of the PDF's own text layer as symbol-font codes or U+FFFD, so the characters carry no recoverable meaning and are served as read (nothing is guessed):

- FFFS 2015:8: 4 kap. 23 § fjärde stycket (the `T = { ... }` formula) carries Syriac, Malayalam and Ethiopic letters and C1 control codes; 7 kap. 3 § andra stycket and 7 kap. 7 § andra stycket carry `¦` and U+0098 in their summation formulas. `pdftotext` on FI's PDF gives the same characters (pp. 15 and 19-20).
- FFFS 2019:21: U+FFFD (26 times) in formulas in 4 kap. 12-15, 18 and 19 §§ and 7 kap. 3, 4, 6, 19, 26, 27 and 39-41 §§, where the PDF has an extensible bracket or operator. The PDF's own text layer also holds U+FFFD.
- FFFS 2019:22: one U+FFFD in a row of the annex form (`tail_468_3`). Its PDF could not be found on fi.se, so it is unchecked.

Everything else non-Latin in these documents is legitimate text and is left alone: math italics; ⎧⎨⎩ braces and μ in FFFS 2007:24; λ and the ☐ and □ check boxes in FFFS 2019:21; the U+0706 check-box glyph in FFFS 2015:8's annex forms.

#### Nested points keep their parent's number (#22)

lagen.nu flattens a point nested under another (`P7S1N2Na`, "a" under punkt 2)
into a sibling of its parent, but the id still names the parent. The mapper
nests it back under the parent as a sub-point, so the label is
`7 § första stycket 2 a` and a letter list that restarts under each punkt can no
longer repeat a key (the cause of the duplicate ids in `2004:329` 5 kap. 2 §).

### Why `define` is unsupported
Swedish statutes do define terms ("I denna lag avses med ..."), but lagen.nu
does not mark them up. Claiming a glossary would mean inventing one, and
returning an empty list would read as "this act defines nothing", so the `se`
adapter omits the verb entirely — the same choice `sources/fca` makes while it
has no Glossary endpoint.

## Verification gate

### The cross-check (`verify_pdf.py`)
Swedish material has no structural ground truth to reconcile against. What
it does have is the PDF the regulator actually published, and lagen.nu tags
every node with the `page` it came from. That pairing makes a mechanical
check possible: take each provision's words and ask whether they appear on
the page it claims.

```bash
.venv/bin/python -m sources.se.scripts.spotcheck --key        # the in-scope set
.venv/bin/python -m sources.se.scripts.spotcheck "FFFS 2018:4"
```

A regulation that is missing from the mirror, whose PDF cannot be fetched, or
whose base PDF cannot be found counts as a **verification failure**, not a
pass: the run reports `attempted/checked/skipped/flagged` and exits non-zero
if anything could not be checked. Exiting 0 after checking nothing would be
the same silent-success failure this tool exists to catch upstream.

`spotcheck.py` pulls the named regulations from the local dump, scrapes
fi.se for each base PDF (scraped, never constructed — fi.se serves them
from `/contentassets/<32-hex-guid>/` and the English variants alternate
between `_eng` and `-eng` suffixes), caches them under
`source_documents/se/fffs/`, and reports per regulation.

#### What a clean run does and does not prove

It is **one direction only**: it catches text that lagen.nu's reformatter
invented, moved, or mangled. It does **not** prove the PDF's content all
survived into the artifact — a provision dropped entirely leaves no node to
check. Read a clean run the way `sources/uk/invariants.py` asks its own UK
result to be read: "no invented words, within what this check knows how to
look for", not "verified correct".

It also checks **lagen.nu's artifact, not our mapping of it**. Text can be
present in the artifact and absent from what `get`/`search` serve (a filtered
node type, a field the adapter never reads, a document classed as preamble)
while this check still counts it as checked. A second, mapping-level check
closes that gap, below.

#### The mapping invariant (`sources/se/invariants.py::check_se_document`)

Every text-bearing node in the lagen.nu tree must appear, verbatim after
whitespace normalisation, somewhere in what `gateway/adapters/se.py` serves
for the document (unit `text`, `label` or `title`). Containment, not counts:
text that sits in the export under a key the adapter never reads passes any
count of the export. It runs
on **every** document `scripts/convert.py` and `ingest.py` write, reading
the file back through the adapter, and fails the run if anything is missing.
Exclusions are named, not filtered: `redaktionell` (lagen.nu's own "Har
upphävts genom ..." notes) is the only one. It cannot see reordering or
duplication, and `grafik` nodes carry no text to check — those are counted
by the mapper instead. Every document in scope passes.

#### Spot-check results

| Regulation | | Provisions | Result |
|---|---|---|---|
| FFFS 2017:11 | money laundering | 135 | OK |
| FFFS 2017:2 | investment services | 263 | OK |
| FFFS 2018:4 | payment service providers | 98 | OK |
| FFFS 2011:49 | electronic money institutions | 218 | OK |
| FFFS 2014:1 | governance and risk management | 172 | OK |
| FFFS 2023:12 | ownership and management assessment | 386 | 1 flagged |

**1,272 provisions checked, 1 flagged**, traced to a table-flattening
artifact: a four-column form table on page 8 of FFFS 2023:12 whose stacked
column headers were interleaved into
`(inklusive eller befattning i organisations- företaget nummer)` instead of
`Företag (inklusive organisationsnummer)`. It sits in a *form annex*, not
the body of a rule, and mirrors the table limitation `sources/uk` documents
for schedules. It is a known limitation, not fixed.

Do not read "1,272 checked" as "the Swedish corpus is verified": it covers six
regulations out of 171 mirrored.

## Documents tested against

Gateway `layer`: a statute (SFS, `YYYY:N`) is `legislation`; an FFFS regulation (`fffs/...`) is `rules`.

The set is computed, not listed: all FFFS in the mirror, every statute they are made under (derived from `bemyndigande`), and a seed of verified framework acts, in `sources/se/scope.py`. n/a as a table because the list changes with the mirror; out-of-scope documents still ingest on demand.

## Known limits and not modelled

**Optional: query Swedish law directly from an agent.** lagen.nu runs a public MCP server, independent of this repo (`claude mcp add --transport http lagen-nu https://lagen.nu/mcp`; read-only, no key). The same third-party caveats apply: it is a research aid, not an authority.

### Known limitations
- **Annex internal structure is flattened** to one level of parts and items.
  Headings survive as part titles; deeper nesting does not. Same
  scope-limiting choice `sources/uk` makes for schedule tables.
- **Tables** flatten to `" | "`-separated text, as on the UK side.
- **Parallel-language convention text is refused, not flattened.** Some statutes (95 of
  11,236) enact a treaty with authentic English/French/Swedish
  versions side by side (`konventionsbilaga` and friends). A provision there
  has no single authoritative language, so ingest returns `unsupported` rather
  than silently picking one. About 99% of statutes and all FFFS map.
- **Graphics with no text alternative are dropped but counted** in
  `graphics_omitted` (72 across the whole statute corpus), the same content
  gap `sources/eu` records for 32024R1503's formula image.

## Licence

n/a as a separate section: see the Licence subsection above.

## Tests

To un-skip tests, mirror the lagen.nu corpus (the two `curl` commands under Mirroring the corpus), then run `python -m sources.se.scripts.convert`.

### Dev
```bash
.venv/bin/python -m pytest sources/se/tests/ tests/test_lex_adapter_se.py -v
.venv/bin/python scripts/regen_se_outputs.py    # after any change to the mapper or common/schema.py
```

The tests deliberately corrupt a real provision three ways (invented text,
wrong page attribution, half-substituted words) and assert each is caught.
A checker that reports nothing is indistinguishable from a checker that does
nothing, so these negative controls must keep failing the corrupted input.

## Adding a document

n/a as a separate section: documents outside the scope ingest on demand through `gateway.cli ingest`; widening the scope is a one-line change in `scope.py`.

## Files

- `artifact.py` — maps lagen.nu's model (`kapitel`/`paragraf`/`stycke`/`punkt`) onto `common/schema.py`; raises `UnmappedNode` rather than dropping anything it has not been shown
- `nodes.py` — tree walking and text extraction, shared by the mapper and the cross-check so the two cannot disagree about what a node says
- `resolve.py` — reference → document id, plus the pinpoint parser
- `export.py` — assembles the shared JSON shape, including the `language`, `authority` and `attribution` blocks
- `ingest.py` — mirror → mapped JSON under `output/se/`, gated by `check_se_document`
- `scope.py` — which documents are converted, and why not all of them
- `scripts/convert.py` — one-pass bulk conversion of the declared scope; exits non-zero if any document fails the mapping invariant
- `tests/test_invariants.py` — proves the mapping invariant catches each of the losses it exists for
- `verify_pdf.py` — the provision-level word-coverage check against a source PDF
- `scripts/spotcheck.py` — batch driver: dump → fi.se PDF → check, one line per regulation
- `tests/test_verify_pdf.py` — negative controls proving the check can still fail

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
