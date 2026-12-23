### FG26/4 (Material Third Party Reporting, March 2026)

The FG26/3 template (a Word export, tagged, chapter-scoped paragraphs, no running head, a footer "Financial Conduct Authority" / "Page N of 39"), 39 pages. Chapters 1-7 (pp 3-39): 63 numbered paragraphs (4 / 7 / 20 / 8 / 6 / 13 / 5). Not served, by declaration: the cover and contents (pp 1-2). Pages 16-35 are landscape A4 tables (the notification and register templates), re-read by row; page 36 holds 6.8-6.9 and a worked-example table, also re-read by row.

- **Lifecycle:** as FG26/3: `finalised_guidance`, `published`, 2026-03-01 at month precision, `applies_from` 2027-03-18 (PS26/2 1.15), not yet applicable; the PS26/2 page hosts and links the PDF and is the `landing_url`.
- **Extractor generalisations it needed** (landscape footer band, `row_ids_inert`, split heading words) are in the section above; this document turns on `row_ids_inert=True` and declares three field ids that read exactly as the next paragraph number (1.05, 2.08, 4.09) in `inert_marker_ok`.
- **Template tables:** all the words are present, in poppler's page order; cell order inside a multi-line row is approximate (a wrapped cell interleaves with its neighbours), as for every row-read table here. The fields' ids sit inside one unit (`s-23.u1`) with their rows, not one unit each; the landing check lists these as advisory warnings.
- **Headings equal the PDF's tag tree:** 7 chapters (H1), 21 sub-headings (20 H3 and the one H4, "Required details if the response chosen is “Other”").
- **Token check against poppler -layout, as a multiset:** the only differences are 15 words joined across a hyphen or space, and the " | " joiners (478).
- **Diagrams not reproduced** (`figures`): Figures 1 and 2 (pp 11, 14, flow charts) are images with no text layer, so nothing is left out of the text; each is described in a `figures` entry on the unit that holds its caption (4.4 and 5.6). Before this the two charts were absent from the served text without a word.
