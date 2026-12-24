### FG22/5 (Final non-Handbook Guidance for firms on the Consumer Duty, July 2022)

The Approach Document template (tagged InDesign, a two-line running head, a page number, chapter-scoped paragraphs "1.1", no footnotes). Chapters 1-11 (pp 3-120): 518 numbered paragraphs (31 / 44 / 32 / 22 / 48 / 88 / 56 / 73 / 57 / 24 / 43), 130 articles, 528 units (ten closing paragraphs after bullet lists). Bullets stay in the paragraph text. Not served, by declaration: the cover and contents (pp 1-2) and the back cover (p121).

- **Lifecycle:** `legal_weight` `non_binding_guidance`; `status` `in_force`, `published` 2022-07-27 (the PS22/9 page that hosts the PDF: "First published: 27/07/2022"; the PDF prints "July 2022"). Read 2026-11-22. The page, last updated 03/12/2025, says references to Board champions in FG22/5 will be amended "in due course": this is the July 2022 text.
- **Top-level sections are the contents page and the PDF's outline** (11 of 11, titles equal). `title_unit_levels=(1,)` serves every chapter title, since chapters 2-11 open with a sub-heading.
- **Headings equal the PDF's tag tree** at three levels (11 / 61 / 22); the tree tags 40 level-3 headings and 39 heading-styled lines exist (no heading-coloured run is left unclassified), pinned as a known difference.
- **Running head sits lower** than the Approach Document's (`header_band=62`): its title line ends at y 54.7.
- **Side boxes (8 pages)** are read in position order (`y_order_pages`: 3, 26, 34, 36, 37, 48, 49, 50), each found by the reading-order check.
- **p100's page number is printed as "10" and "0"** (kerning): the page-number rule in `extract.py` now accepts one optional trailing single digit. Other FCA outputs are unchanged.
- **p120** ends with the publisher's five-line box ("All our publications are available ..."): declared decoration (`decoration_count=5`), not text of 11.43.
- Token check per page against poppler -layout: the only words poppler has that the body has not are the running head, the page number and that box; the body has no word poppler lacks (table joiners aside).
- Six split-word candidates reviewed as real word pairs (`not_splits`). Nine pages are read by row as tables (54, 55, 69, 70, 85, 86, 91, 108, 109).
