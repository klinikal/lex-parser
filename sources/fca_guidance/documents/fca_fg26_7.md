### FG26/7 (Approach to International Cryptoasset Firms (AICF), 30 June 2026)

The FG24/6 / FG26/5 / FG26/6 Word-export dress (tagged, 11 pages): no running head, no footnotes, a footer on every page, the cover on page 1 declared as decoration (five lines, counted). Chapters 1-9 (pp 1-11): 52 numbered paragraphs (2 / 0 / 2 / 2 / 5 / 18 / 6 / 15 / 2), 17 articles.

- **Lifecycle:** `legal_weight` `non_binding_guidance`; `status` `published`, `published` 2026-06-30 (the PDF's cover), `applies_from` 2027-10-25. Not yet applicable. Hosted on the cryptoasset-regime page (no page of its own).
- **Headings equal the PDF's tag tree:** 9 H1 chapter titles, 6 H2, 2 H3. No contents page, so the sections check reports NOT PROVED.
- **Chapter headings need an exact line count.** Chapter 2 "Glossary" is followed by a table, not a numbered paragraph, so a heading that keeps absorbing lines until a paragraph would swallow the table into its title. Two `HeadingRule`s with `lines=` (chapters 4, 6, 7 print two lines; 1, 2, 3, 5, 8, 9 one), each with a declared `expected` count.
- **Glossary table (p2):** only two entries, too few for the row read; declared in `block_order_pages` so poppler's cell-by-cell order is served ("UK legal entity", then its definition), one unnumbered unit. The reading-order check then reports p2 as the one declared difference. Tables on pp 3-5 are read by row.
- One word cut by kerning is repaired (`L egislation`, the table header "Legislation ref."); "Part 4A" and "with UK" are reviewed as real word pairs.
- Three spaced dashes the author printed ("FSMA - supplemented", "buffers - to", "authorisation - why") are kept as printed (`keep_spaced_dashes`). Token check against poppler -layout: the only differences are table cell joiners (and "application - and" in 8.4, which the common tidy rule for a suspended hyphen serves as "application- and": every word present, the space before the hyphen lost; non-blocking).
