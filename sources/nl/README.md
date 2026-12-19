---
source: "nl"
title: "Netherlands (BWB, wetten.overheid.nl), in Dutch"
jurisdiction_key: "nl"
language: "nl"
authority: "official-consolidation"
fetch: "urllib"
licence: "Dutch government open data (BWB)"
redistributable_fixtures: true
entry_point: "scripts/ingest_nl_cli.py"
regen: "scripts/regen_nl_outputs.py"
gate: "common/invariants.py::check_nl_document"
proves: "The ordered word sequence of each source region (intitule, aanhef, body, bijlagen, footnotes, closing) equals what the gateway adapter serves, plus ordered numbering, counts and unique ids."
does_not_prove: "That a list sits under the same lid as in the source when the word order is unchanged; BWB's own consolidation."
verbs: ["get", "ingest", "search", "validate"]
status: "validated"
limits: ["tables flattened", "graphics counted not served", "no define", "article-level amendment provenance only"]
caller_traps: ["status", "toestand", "no define", "Dutch only"]
skill: "legislation-parser-loop"
---

# sources/nl: Dutch national legislation (BWB), in Dutch

## Read this first

- **Dutch only.** `document.language` is `"nl"`; nothing is translated and there is no English to lean on.
- **A toestand is keyed by geldigheidsdatum + zichtdatum** (zichtdatum is always today; geldigheidsdatum today or `--date`, stored `<BWBR>@<date>`). `document.toestand` records which was served. A date BWB holds no toestand for is `not_found`, never today's text.
- **Read `status` on a unit before quoting.** `vervallen` articles are kept as "Vervallen" stubs; `nog_niet_in_werking` articles are in the consolidation but not yet in force (`in_force_from`).
- **No `define`.** Terms are italic `nadruk` text with no definition marker, so a glossary would be guessed; definitions are served as ordinary units.
- **Numbers are strings** (`3:17a`, `2:3.0b`); labels are unique within a document (definitions by term, unnumbered text by counted place such as `tweede alinea`, a repeated article number by date).
- **"Bpr"** is claimed for the Besluit prudentiële regels Wft although BWB also uses it for the Binnenvaartpolitiereglement.
- **Gate:** unknown elements raise `NotImplementedError` naming the tag and nearest `bwb-ng-variabel-deel`. Not proved: that a list sits under the same lid when the word order is unchanged.
- Footnotes are separate units with an inline `[noot N]` marker; tables are flattened (`" | "`); graphics are counted not served.

## What the source is

Consolidated Dutch laws and regulations from the Basis Wettenbestand (BWB, the
database behind wetten.overheid.nl), parsed into the shared JSON schema. Dutch
is canonical: `document.language` is `"nl"`, nothing is machine-translated, and
there is no English to lean on (the English Wft translations in circulation are
unofficial and years out of date).

Entry points: `scripts/ingest_nl_cli.py <BWBR id | URL | Wft | title> [--date YYYY-MM-DD] [--force]`,
`scripts/regen_nl_outputs.py` (re-parses every cached toestand, no network),
gateway `--source nl`.

### What the source is (verified against live files, 2026-12-17)
* **Search/resolve**: SRU at `zoekservice.overheid.nl/sru/Search?x-connection=BWB`
  (SRU 1.2). A record is one *toestand* of one regulation. Indexes used:
  `dcterms.identifier`, `overheidbwb.afkorting`, `overheidbwb.titel` (word search,
  so the exact title is filtered client-side), `overheidbwb.geldigheidsdatum`,
  `overheidbwb.zichtdatum`. With one date each, exactly one record per regulation.
  The handbook PDF (overheid.nl) was not reachable; the `explain` operation lists the indexes.
* **Toestand XML**: the record's `locatie_toestand`,
  `repository.officiele-overheidspublicaties.nl/bwb/<BWBR>/<geldig-vanaf>_<n>/xml/<BWBR>_<geldig-vanaf>_<n>.xml`
  (schema `BWB-toestand/2016-1/xsd/toestand_2016-1.xsd`). `manifest.xml` lists every
  expression; the WTI (`<BWBR>.WTI`, 58 MB for the Wft because of its relations) holds
  abbreviations and relations and is deliberately not fetched.
* **Versioning**: *geldigheidsdatum* is the day the law must be valid on; *zichtdatum*
  is the day of knowledge. We always send zichtdatum = today, so retroactive
  corrections are included even for a past geldigheidsdatum. Undated ingest =
  geldigheidsdatum today; `--date D` = toestand valid on D, stored as `<BWBR>@<D>`
  (also `source_documents/nl/<slug>.xml` + `.meta.json`). A future date works only if
  BWB already holds a toestand for it, else `not_found`. What was served (validity
  and zicht period, toestand id and URL, both requested dates) is in `document.toestand`.
* **Citation ids**: BWBR ids, juriconnect `jci1.3:c:BWBR…&artikel=…&lid=…&g=<date>` (a `z=`
  zichtdatum is refused, it is not selectable). No ELI for national law.

## Fetch and versions

n/a as a separate section: see What the source is and Mapping.

## Mapping to the shared schema

### Elements
`toestand > wetgeving > intitule, citeertitel, (wet-besluit | regeling)`;
`wet-besluit > aanhef, wettekst, wetsluiting, bijlage*` (a ministeriële regeling uses
`regeling > aanhef, regeling-tekst, regeling-sluiting`); `wettekst` holds
`titeldeel > hoofdstuk > afdeling > paragraaf > sub-paragraaf > artikel` (any level may
be absent); `artikel > kop(label, nr, titel?) , (lid(lidnr) | al | lijst | table)*`;
`lijst > li > li.nr?, al, lijst…`; `bijlage > kop, (al | lijst | table | tussenkop | divisie)*`.
`status="vervallen"` (repealed) and `status="nogniet"` (published, not yet in force, with
`inwerking`) sit on artikel and on the structure elements. Article provenance is on the
artikel's own attributes (`bron="Stb.2026-219"`, `effect`, `inwerking`). `meta-data` /
`jcis` blocks are publication references, not text.

### Mapping
| BWB | Schema | `label` |
|---|---|---|
| artikel `3:17a` (number is a string) | `Article` | `artikel 3:17a` |
| lid | `Paragraph(number=lidnr)` | `artikel 3:17a, tweede lid` (ordinal words to twentieth, then `lid 21`; `lid 1a`) |
| li, nested | `NlPoint(key="b")`, `sub_points` | letters `…, onderdeel b`; numbers `…, onder 1°` (also at the top level); deeper levels `onder`; dashes `gedachtestreepje n` (counted per list) |
| article with no lid | one unnumbered `Paragraph` per `al`, a `lijst` attaches to the preceding one | `artikel 1:1` (the only `al`), `artikel 1, tweede alinea` (several), `artikel 1:1, onder "aanbieden"` (a definition) |
| hoofdstuk, afdeling, § | `structure` outline (ids of articles) and served heading units | `Hoofdstuk 3.2` (selects everything beneath it) |
| bijlage / divisie | `NlAnnex` / `AnnexPart`; every block an ordered `Point` | `bijlage A, divisie 2.1`, `bijlage 2, divisie 1, tweede alinea` (an unnumbered outer divisie is not repeated); a single unnumbered bijlage is `bijlage` (number `""`) |
| vervallen / nogniet | `Article.type` `vervallen` / `nog_niet_in_werking`; `ceases` = the date the repeal took effect (BWB `inwerking`), `in_force_from` = when a not-yet-in-force one starts; units carry `status` and the date | |
| kop titel / subtitel | `title` and `subtitle` kept apart (`NlArticle`, `NlAnnex`, structure nodes); served as one unit, `title\nsubtitle` | |
| table | `NlPoint(type="table")` | `artikel 7, tabel 1` (the caption's own number when it prints `Tabel 1.`, else counted) |
| noot | `[noot N]` marker in the text, text in `footnotes` and served as a unit | `noot 1`; inside a bijlage `noot 1, bijlage A` (numbers restart per bijlage) |
| plaatje | counted in `graphics_omitted`, not served | |

Ids use `/` (`artikel-3:17a/lid-2/b`). Text before/between/after lists of one lid keeps source order
(`text`, points, `trailing_text`). Whitespace including non-breaking spaces is collapsed. Tables are
flattened to `" | "` cells and one row per line, as UK.

**Always check `status` on a unit before quoting it as current law**: a `nog_niet_in_werking` article is
in the toestand but not yet in force, a `vervallen` one is a stub ("Vervallen") kept so the number
stays addressable.

### Labels: unique, and honest about what is counted
`check_nl_document` fails any label borne by two nodes (a node served in pieces, `…/closing`, and an article's
own heading unit share their node's label by design). How that is achieved without inventing numbers:

* **Definitions** (an `al` that opens with `<nadruk>term:</nadruk>`, or a keyless list item that does) are cited by the
  term: `artikel 1:1, onder "aanbieden"`, its list `…, onderdeel a`. Dutch drafting cites a definition as
  "onder het begrip X" / `onder "X"`; the term is read from the markup for the label only, no glossary is built.
* **Unnumbered paragraphs** are cited by place, `tweede alinea` (ordinals to twentieth, then `alinea 21`) only
  where an article has more than one; the number is counted, the source prints none. A list that follows an
  `al` which follows another list is cited through that `al` (`…, onderdeel l, tweede alinea, onder 1°`).
* **Keyless non-definition list items** are `…, ongemarkeerd onderdeel (positie n)`; **tables** `tabel n`; **dashes**
  `gedachtestreepje n`: positions, counted within their list/scope, never printed numbers.
* **Source collisions** (Wft 4:8 prints a lid 7 twice, Wft 1:1 an onderdeel s twice) are kept and labelled
  `… (herhaald nummer, 2e)`.
* **Same article number twice** (Wft 3:267d/e: repealed, then re-inserted): the one in force keeps `artikel-3:267d` /
  `artikel 3:267d`; the other is `artikel-3:267d@2019-01-01` / `artikel 3:267d (vervallen per 2019-01-01)`, keyed by BWB's own date.
* **Divisie numbers** come from the kop, else from BWB's path (`/Divisie_1`); a bijlage likewise (`/Bijlage_2`), none for a lone `/Bijlage`.

### Definitions: omitted
Art. 1:1 Wft, art. 1 Wwft and the Besluiten define terms as `al`/`li` text led by `<nadruk type="cur">term:</nadruk>`.
`nadruk cur` is plain italics used for emphasis too; nothing marks a definition. So, as for Sweden,
`definitions` is empty and the adapter has no `define` verb. The definitions are served as ordinary
units (each defined term is its own `al`, so its own unit).

## Verification gate

### Verification
`common/invariants.py::check_nl_document` runs on every ingest and regen, reading the output back through the
gateway adapter. Per region (intitulé, aanhef, body, bijlagen, footnotes, closing) it compares the *ordered word
sequence* of the source (written independently of the walker) with the served units, so dropped, invented,
duplicated and reordered words all fail; plus the ordered sequence of printed numbers, counts (artikel, lid,
headings, bijlage, vervallen, nog niet in werking, graphics) and unique non-empty ids. Does not prove: that a list
belongs to the lid the source puts it in rather than to a plausible neighbour with the same words in the same order,
divisie numbers (only in labels), or BWB's own consolidation. Unknown elements raise `NotImplementedError` naming the tag and nearest `bwb-ng-variabel-deel`.

## Independent check (`sources/nl/verify_html.py`)

Compares each served article's word sequence with the same article on wetten.overheid.nl, a different pipeline from the XML. The page is `https://wetten.overheid.nl/<BWBR>/<geldigheid_start>` (the toestand's own start date from `document.toestand`; today's date alone gives the site's error page). The site did not challenge a visible Chrome on 2026-12-19; it is read the same way as the Canadian pages (`python -m sources.nl.verify_html --browser [BWBR ...]`, `common/headed_fetch.py`: one page at a time, cached under `source_documents/nl/<BWBR>.fulltext.html`, never committed). Test: `test_matches_the_official_html`, `documents` tier, skips until the page is cached. Every page said "Geldend van <our geldigheid_start> t/m heden", so the site and the XML show the same version.

**Results (2026-12-19), articles compared word for word, in order:**

| Document | Articles compared | (a) parser bug | (b) genuine difference | (c) noise left |
| --- | ---: | ---: | ---: | ---: |
| Wft `BWBR0020368` | 1599 | 0 | 23 not-yet-in-force articles the page withholds | 0 |
| Besluit prudentiële regels Wft `BWBR0020420` | 275 | 0 | 1 withheld | 0 |
| BGfo `BWBR0020421` | 490 | 0 | 0 | 0 |
| Uitvoeringsregeling Wft `BWBR0020537` | 37 | 0 | 0 | 0 |
| Wwft `BWBR0024282` | 115 | 0 | 0 | 0 |

**(b) Not-yet-in-force text.** For an article the toestand marks `status="nogniet"` the page prints "Dit onderdeel is nog niet in werking getreden" (13 Wft articles, 1 in the Besluit) or no body at all (10 Wft articles: 3:111ba, 3:111bb, 3:267ja to 3:267p, 4:71.0a, which appear only in its table of contents). The XML holds the text and we serve it with its status; read `status` and `in_force_from` before quoting. Counted in the report as `withheld`, never as a match.

**(c) Page wording removed before comparing** (counts per run; none of it is in the XML text): "[Vervallen per dd-mm-yyyy]" on a repealed article (the date comes from metadata; 253 Wft, 60 Besluit, 48 BGfo, 16 Uitvoeringsregeling, 13 Wwft), the status lines under an article heading ("[Toekomstige wijziging(en) voorzien met ingang van ...]", "[Treedt in werking per ...]", "[Tekst zonder datum inwerkingtreding ...]", "[Vervalt op ...]", "[Wijziging(en) zonder datum inwerkingtreding aanwezig ...]"; 103 Wft), "[Red: ...]" in front of editorial text (our `<redactie>`), a heading written "Art." for "Artikel" (Wft 2:124b), the page's `_1`/`_2` suffix for a repeated number (our trailing `*`), and the action buttons beside each heading.

**Not covered:** only articles are compared (not bijlagen, aanhef, closing text or footnotes); the page is read at the toestand's start date, so a later amendment the site has not yet merged would show as a difference, and none did.

### Wft sample sense check (2026-12-19)

For the toestand starting 2026-09-29, a fresh parse passed the XML gate. A manual comparison with the
official BWB XML checked the nesting of article 3:17, second lid, onderdeel b, under 1°, and the status and
dates of articles 2:62a and 3:267d. Article 3:267d occurs twice in the source: the 2019 repealed stub and
the provision introduced in 2025 are distinct, so retaining both is intentional. Article 2:62a is marked
not yet in force until 2027-01-11. Article 1:81, second lid contains a table flattened into rows; the Wft
toestand has no footnotes to sample. These examples are covered in the documents tier. The ordered-word
gate checks the whole document, but does not prove that all lists are nested under the right lid.

The separate wetten.overheid.nl page returned HTTP 502 to a scripted request during this run; a visible
browser reached the site's automatic security check, which reported failure. Therefore the requested fresh
website read-through, including a broader assessment of citation wording and odd fragments, remains
outstanding; the earlier article-word comparison above is not a substitute for it.

## Documents tested against

### Ingested (validated) instruments
| Abbreviation | BWBR | Title |
|---|---|---|
| Wft | BWBR0020368 | Wet op het financieel toezicht |
| Wwft | BWBR0024282 | Wet ter voorkoming van witwassen en financieren van terrorisme |
| BGfo | BWBR0020421 | Besluit Gedragstoezicht financiële ondernemingen Wft |
| Bpr | BWBR0020420 | Besluit prudentiële regels Wft |
| – | BWBR0020537 | Uitvoeringsregeling Wft |

"Bpr" is also BWB's abbreviation of the Binnenvaartpolitiereglement; here it is
claimed for the Wft Besluit (`sources/nl/scope.py`), anything else needs a BWBR id.

## Known limits and not modelled

### Limits
Current and point-in-time toestanden of one regulation at a time; no search across BWB; amendments
are only the article-level `bron`/`effect` (new, changed, repealed) as `Amendment`; `vernummering` is not
recorded. Treaties, Staatscourant publications, DNB/AFM guidance and Q&As are not BWB and not covered.
The licence note in `document.licence` rests on Auteurswet art. 11 (legislation is not copyright); the BWB
site terms for the consolidation as a compilation were not reachable and have not been confirmed.

## Licence

BWB is Dutch government open data.

## Tests

Default run: `tests/test_nl.py`, one verbatim slice of the Wft (`tests/fixtures/`), in memory, 0.1s; plus the
parametrised gateway contract/registry tests. `-m documents`: `tests/test_nl_documents.py`, per instrument
(skips cleanly without the cached toestand).

## Adding a document

n/a as a separate section: the procedure is in the generic `legislation-parser-loop` skill, section nl.

## Files

- `bwb.py`: Walker for BWB toestand XML (Basis Wettenbestand, wetten.overheid.nl) -> the shared schema.
- `export.py`: Assemble a parsed BWB toestand into the shared JSON shape.
- `fetch.py`: Find and download a BWB toestand (consolidated text valid on one day).
- `ingest.py`: Public entry point: resolve a Dutch reference, fetch the toestand, parse, check, write.
- `labels.py`: Dutch citation labels. Pure; shared by the walker and the reference resolver
- `resolve.py`: Resolve a reference to a Dutch regulation (BWBR id), a date and a pinpoint.
- `scope.py`: The Dutch financial-services instruments this source is validated against.

## Testing coverage

> [!warning] Tested on a sample, not on every law
> The documents above are the ones this source has been tested against; the repo ships no parsed output, so you parse your own. Every law is drafted a little differently, and older laws (from the 1950s to the 1980s, say) or ones in an unusual format may be structured in ways the parser has never met. Before relying on the output for a law not listed above, have your agent run the per-source checks and the test suite against it. If you find a bug or an oddity with a particular law, please open a GitHub issue naming the law and what looked wrong, so the code can be fixed.
