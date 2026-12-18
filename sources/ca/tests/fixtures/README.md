# Canadian fixtures

`rpaa-pcmltfa-slice.xml` is a composite slice of real Justice Canada consolidation XML
(`justicecanada/laws-lois-xml`, commit `37bd482b1bbcff2da542853f6b14c7cf5b6f836f`), reproduced under the
[Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada). Every element is
copied from the source, only selected and re-serialised; nothing is paraphrased. Contents:

| Taken from | What |
| --- | --- |
| `eng/acts/R-7.36.xml` (Retail Payment Activities Act) | root, Identification, Introduction, headings, sections 1, 2 (definitions), 3 (subparagraphs, definitions), 99 (`in-force="no"`), the first two entries of the "Amendments not in force" schedule with their quoted text, two recent amendments |
| `eng/acts/P-24.501.xml` (Proceeds of Crime (Money Laundering) and Terrorist Financing Act) | section 13, a repealed stub |
| `eng/acts/B-1.01.xml` (Bank Act) | Schedule IV, a CALS table; section 396 reduced to its subsection (3) (a cross-reference to "the definition foreign bank", not a definition); section 156.01 reduced to a repealed definition and one live one |
| `eng/acts/P-24.501.xml` | section 83, whose `<Label>` carries a footnote marker |
| `eng/regulations/SOR-2007-292.xml` (PCMLTF Administrative Monetary Penalties Regulations) | the schedule with its first two captioned table groups, three body rows each |

It is a test slice, not a faithful copy of any one Act: do not cite it as law. Attribution: Department of Justice
Canada. The official versions are published at https://laws-lois.justice.gc.ca.
