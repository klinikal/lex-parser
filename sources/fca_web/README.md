---
source: "guidance"
issuer: "fca_web"
title: "FCA web pages (good and poor practice, multi-firm reviews, statements)"
jurisdiction_key: "fca_web"
language: "en"
authority: "publisher-guidance"
fetch: "urllib"
licence: "FCA copyright notice: redistribution barred, fixtures not committed"
redistributable_fixtures: false
entry_point: "sources/fca_web/ingest.py"
regen: "sources/fca_web/ingest.py"
gate: "sources/fca_web/check.py::problems"
proves: "Every word of the page's article is served once and in order (a second reading by the standard library's tokenizer), and the chapters equal the list in the page's own metadata."
does_not_prove: "What an image shows, or that a chart's data was drawn as printed."
verbs: ["get", "search", "validate", "ingest"]
status: "experimental"
limits: ["licence bars redistribution", "pages change in place"]
caller_traps: ["guidance", "licence"]
skill: "none"
---

# FCA web pages (`sources/fca_web/`)

## Read this first

- **Experimental.** Not in lex-hub.
- **Licence bars redistribution**, as for `sources/fca_guidance/`: no page, and no text from one, is committed.
- **Pages change in place.** Compare `document.text_sha256`, not the raw file, which differs on every fetch.

## What the source is

FCA papers that exist only as a web page: good and poor practice, multi-firm reviews, web guidance, statements. They say what the FCA found or expects (`legal_weight` `non_binding`); none makes a rule.

```
.venv/bin/python -m sources.fca_web.ingest all [--force]     # or one slug, reference or address
```

## Fetch and versions

Plain urllib. A page that is not an FCA article (an error or bot-check page) is refused before it is cached.

- **Dates:** `lifecycle.published` is the page's creation stamp, which can be some days before it went live; `last_updated` and `page_updates` are the page's own.

## Mapping to the shared schema

- **One reader for every page.** The site builds its pages from a few components, so a new page is one entry in `documents.py` and no layout. An element or component the reader has not met raises `UnknownMarkup`; read it, then add it. Never skip it.
- **Why not a readability tool.** `defuddle` 0.18.1 silently dropped text from four of the first five pages tried, including a whole numbered section of one. Such tools guess at what matters; here nothing may be lost.
- **Unit:** a paragraph with the list that follows it, or a table, list or chart alone. The label carries the headings above it ("6. ... > 6.10. ... > Examples of poor practice (unnumbered paragraph 1)"), because the same heading repeats on one page; an exact repeat is numbered "[2]". Text after a tab group or box is "(continued)": it is not part of the last panel.
- **Tabs and expandable boxes** are headings one level below where they sit.
- **Charts** are drawn by script; their data is in the page and is served as rows. A single-series chart's row header is the source's own series name, which can read oddly.

## Verification gate

`check.py::problems` reads the page again with the standard library's tokenizer and requires every word to be served once and in order, the chapters to equal the list in the page's own metadata, and every entry of its "On this page" menu to be a heading. Removing a paragraph, removing a word and swapping two paragraphs were each tried at every unit of the longest page (359 changes): all were caught.

## Documents tested against

The 16 pages in `documents.py`, fetched 23 December 2026. All pass.

## Known limits and not modelled

- **Images are not read.** Their descriptions are listed in `extraction.images_not_read`.
- A unit is not addressable by its printed section number yet; use its id or label.

## Licence

See `sources/fca_guidance/README.md`, "Licence: read this". The user fetches the pages and is responsible for the FCA's terms.

## Tests

`pytest sources/fca_web`: invented pages in the site's markup, no network.

## Adding a document

One entry in `documents.py` (what it is, its address, its tags), then ingest it.

## Files

- `parse.py`: page to JSON. `check.py`: the independent check. `documents.py`: the registry. `ingest.py`: fetch, parse, check, write.

## Testing coverage

> [!warning] Tested on a sample
> 16 pages, chosen for payment, e-money and crypto firms. Another page may use a component this reader has not met; it then stops and says so.
