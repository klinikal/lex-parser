"""How ESMA75453128700-1323 (qualification of crypto-assets as financial instruments) prints its structure.

Body region: pages 3-21 (page 1 is the cover, page 2 the contents). Paragraphs 1-76 run
straight through. Chapters are numbered without a dot ("1 Scope"); sections "2.1", "4.2",
"5.1"-"5.3"; under chapter 5 each "Guideline N" is an unnumbered bold heading, and
guideline 2 has three roman-numbered sub-headings ("i. Exclusion of instruments of
payment"), which a literal heading declares so they are never read as a point list.

The PDF's tree tags its three tables by COLUMN (one cell holds every term, another every
definition), so rows come from text positions: `tables="geometry"`.
"""

from common.narrative import HeadingRule, NumberingScheme
from common.narrative_pdf import PdfLayout

# Notes on this document. tables="geometry": this PDF's tree tags a table by column (one cell holds every
# term, another every definition), so text positions say where the rows are. A row is a run of baselines no
# further apart than 1.5 lines of the table's own type size; a page-top run with no first column continues
# the row before; a row's columns must start on one baseline. Columns are read from where text starts (not
# the tree's cell index, which this PDF gets wrong at page breaks), and a word wrapped at its hyphen is
# closed up ("crypto -" / "asset." is "crypto-asset."). Table text is left out of the footnote-size
# derivation (tables 9pt, footnotes 8pt, body 11pt). A column-heading row is declared (table_headers) and
# counted, never served.
LAYOUT = PdfLayout(
    first_page=3,
    last_page=21,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=39,
    tables="geometry",
    table_row_counts=(7, 13, 3),  # 2.1, 2.2, 2.3 (3448: 2.3 is two tree tables)
    furniture_lines=3,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "pa rt", "r ights", "fr eely", "certi ficate", "c onclusion", "parti cipants", "w hen", "n ational",
        "whi ch", "s uch", "w hile", "MiC A", "disti nct",
        # not proposed by the heuristic; found by the poppler comparison
        "Auth ority),", "c omply,", "c rypto-assets", "alignm ent", "holder' s", "exempti ons",
    }),
    not_splits=frozenset(),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d)\s+(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "General – Guideline 1": 3,
        "Classification as transferable securities – Guideline 2": 3,
        "i. Exclusion of instruments of payment": 4,
        "ii. Classes of securities": 4,
        "iii. Negotiability on the capital market": 4,
        "Classification as money-market instruments – Guideline 3": 3,
        "Classification as units in collective investment undertakings – Guideline 4": 3,
        "Classification as derivative contracts – Guideline 5": 3,
        "Classification as emission allowances – Guideline 6": 3,
        "Classification as crypto-assets – Guideline 7": 3,
        "Crypto-assets which are unique and not fungible with other crypto-assets (NFTs) –\nGuideline 8": 3,
        "Hybrid crypto-assets – Guideline 9": 3,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition"},
)
