### FCG (Financial Crime Guide, May 2026)

A Handbook print: 159 pages, untagged, spaced correctly. Page 1 is the cover and pages 2-3 the contents (the code and tests call it "the contents"). Body region: pages 4-137, chapters 1-8. Annex 1 "Common terms" (pp 138-159, a Term | Meaning table) is declared out of scope: it needs row reading where the chapters' tables need column reading.

Citations are the Handbook's: `FCG 3.2.1`, 141 paragraphs. Quirks declared in `scheme_fcg.py`, each read against the PDF: no 7.1.3 is printed (`skipped_numbers`); 7.2 opens with `FCG 7.2.-1` (`leading_numbers`); eleven insertion paragraphs carry a letter (`3.2.5A` ... `7.2.3C`, the next letter after the one before); five cross-references open a line and are declared prose.

**Gateway: two routes, on purpose.** Bare `FCG 3.2.1` is a Handbook sourcebook citation, stays routed to the Handbook adapter (`sources/fca`, the official source, which has as-at dates), and does NOT reach this adapter (without that adapter's cache it answers `not_cached`). **`FCG, paragraph 3.2.1`** resolves to this adapter's unit and returns the provision labelled `FCG 3.2.1`; an unknown one (`7.1.3`, which the source does not print, or `99.9.9`) is `not_found` (`tests/test_lex_registry.py::test_fcg_paragraphs_are_served_as_fcg_comma_paragraph`, which also pins that the bare form goes to the Handbook adapter).

### Furniture: declared and counted, not matched loosely

- Running head: the lines above the body band, one per page (`header_lines` = 134); the title `FCG` must match.
- Footer: four lines at the foot of every page, none a page number. **Each declared pattern must match exactly one line on every page**, or the run fails (a lost line, or a pattern broad enough to match two, is refused); counted once per page under `page_number_lines`.
- Decoration: the eight chapter-title pages (4, 12, 26, 66, 77, 88, 102, 124) carry four rows of dots, "CHAPTER" and the title again sideways. They are removed **only on those declared pages** (`decoration_pages`), the total is declared (`decoration_count` = 48 = 8 x 6) and the gate asserts it exactly (`decoration_lines`). A declared page with none fails; a decoration line on an undeclared page is body, and the sideways title's small number fails the run.
- Footnotes: none, **declared** (`footnote_count=0`). A footnote-sized number anywhere in the body fails the run, and the gate fails if the extraction found footnotes.

### Tables and headings: what has no oracle

- Good/poor-practice tables are **read down each column** (`column_headers`): poppler interleaves the two columns line by line, which cuts every item in pieces; column order keeps each item whole. The two column headers repeat at the top of each page.
- **Cross-page limit (pinned by a test):** an item that runs over a page break ends after the next page's repeated headers. The poor-practice item that begins at the foot of p29 ends "...necessity rather than a matter of Examples of good practice ..." and its last words ("true concern for the business.") follow p30's "Examples of poor practice". Every word is present, and the column order is right within a page, not across the break.
- **The 61 sub-headings have no independent oracle.** The PDF is untagged, so there is no tag tree to count against; they are found by font (bold grey, 18px). The 29 sections and 8 chapters do have one: the contents page, which the tests compare with the headings in `extraction.headings`. **Seven sections hold no paragraph of their own** (1.3, 2.2, 3.2, 4.2, 5.2, 6.2, 8.2: their paragraphs sit under sub-headings), and neither do the chapters that open with a section: all are served as units with no paragraphs (`title_unit_levels=(1, 2, 3)`), so "FCG 2.2 Themes" and "Fraud" are found by their titles; a test pins the list. Section 7.2 holds `FCG 7.2.-1` and has a paragraph.

### Other checks

Every page has exactly pypdf's letters and digits; every `FCG n.n.n` poppler -layout prints is served. Found by the contents check and not by the gate: a heading that swallowed the paragraph after it ("7.2 Themes FCG 7.2.-1 ...").
