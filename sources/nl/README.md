# sources/nl: Dutch national legislation (BWB), in Dutch

Consolidated Dutch laws and regulations from the Basis Wettenbestand (BWB, the
database behind wetten.overheid.nl), parsed into the shared JSON schema. Dutch
is canonical: `document.language` is `"nl"`, nothing is machine-translated, and
there is no English to lean on (the English Wft translations in circulation are
unofficial and years out of date).

Entry points: `scripts/ingest_nl_cli.py <BWBR id | URL | Wft | title> [--date YYYY-MM-DD] [--force]`,
`scripts/regen_nl_outputs.py` (re-parses every cached toestand, no network),
gateway `--source nl`.

## Ingested (validated) instruments

| Abbreviation | BWBR | Title |
|---|---|---|
| Wft | BWBR0020368 | Wet op het financieel toezicht |
| Wwft | BWBR0024282 | Wet ter voorkoming van witwassen en financieren van terrorisme |
| BGfo | BWBR0020421 | Besluit Gedragstoezicht financiële ondernemingen Wft |
| Bpr | BWBR0020420 | Besluit prudentiële regels Wft |
| – | BWBR0020537 | Uitvoeringsregeling Wft |

"Bpr" is also BWB's abbreviation of the Binnenvaartpolitiereglement; here it is
claimed for the Wft Besluit (`sources/nl/scope.py`), anything else needs a BWBR id.

## What the source is (verified against live files, 2026-12-17)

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

## Elements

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

## Mapping

| BWB | Schema | `label` |
|---|---|---|
| artikel `3:17a` (number is a string) | `Article` | `artikel 3:17a` |
| lid | `Paragraph(number=lidnr)` | `artikel 3:17a, tweede lid` (ordinal words to twentieth, then `lid 21`; `lid 1a`) |
| li, nested | `Point(key="b")`, `sub_points` | `…, onderdeel b` then `…, onder 1°`; dashes `gedachtestreepje n` |
| article with no lid | one unnumbered `Paragraph` per `al`, a `lijst` attaches to the preceding one | `artikel 1:1` |
| hoofdstuk, afdeling, § | `structure` outline (ids of articles) and served heading units | `Hoofdstuk 3.2` (selects everything beneath it) |
| bijlage / divisie | `Annex` / `AnnexPart`; every block an ordered `Point` | `bijlage A, divisie 2.1` |
| vervallen / nogniet | `Article.type` `vervallen` / `nog_niet_in_werking` (+ `in_force_from`); units carry `status` | |
| noot | `[noot N]` marker in the text, text in `footnotes` and served as a unit | |
| plaatje | counted in `graphics_omitted`, not served | |

Ids use `/` (`artikel-3:17a/lid-2/b`). Text before/between/after lists of one lid keeps source order
(`text`, points, `trailing_text`). Whitespace including non-breaking spaces is collapsed. Tables are
flattened to `" | "` cells and one row per line, as UK.

**Always check `status` on a unit before quoting it as current law**: a `nog_niet_in_werking` article is
in the toestand but not yet in force, a `vervallen` one is a stub ("Vervallen") kept so the number
stays addressable.

## Definitions: omitted

Art. 1:1 Wft, art. 1 Wwft and the Besluiten define terms as `al`/`li` text led by `<nadruk type="cur">term:</nadruk>`.
`nadruk cur` is plain italics used for emphasis too; nothing marks a definition. So, as for Sweden,
`definitions` is empty and the adapter has no `define` verb. The definitions are served as ordinary
units (each defined term is its own `al`, so its own unit).

## Verification

`common/invariants.py::check_nl_document` runs on every ingest and regen, reading the output back through the
gateway adapter. Per region (intitulé, aanhef, body, bijlagen, footnotes, closing) it compares the *ordered word
sequence* of the source (written independently of the walker) with the served units, so dropped, invented,
duplicated and reordered words all fail; plus the ordered sequence of printed numbers, counts (artikel, lid,
headings, bijlage, vervallen, nog niet in werking, graphics) and unique non-empty ids. Does not prove: that a list
belongs to the lid the source puts it in rather than to a plausible neighbour with the same words in the same order,
divisie numbers (only in labels), or BWB's own consolidation. Unknown elements raise `NotImplementedError` naming the tag and nearest `bwb-ng-variabel-deel`.

## Limits

Current and point-in-time toestanden of one regulation at a time; no search across BWB; amendments
are only the article-level `bron`/`effect` (new, changed, repealed) as `Amendment`; `vernummering` is not
recorded. Treaties, Staatscourant publications, DNB/AFM guidance and Q&As are not BWB and not covered.
The licence note in `document.licence` rests on Auteurswet art. 11 (legislation is not copyright); the BWB
site terms for the consolidation as a compilation were not reachable and have not been confirmed.

## Tests

Default run: `tests/test_nl.py`, one verbatim slice of the Wft (`tests/fixtures/`), in memory, 0.1s; plus the
parametrised gateway contract/registry tests. `-m documents`: `tests/test_nl_documents.py`, per instrument
(skips cleanly without the cached toestand).
