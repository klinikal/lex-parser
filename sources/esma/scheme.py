"""How ESMA35-43-3448 prints its structure — the declarations only.

Body region: pages 3-29 (the Guidelines proper). Page 1 is the cover and page
2 the table of contents. The PDF is tagged (Word export), which is what the
layout relies on: page numbers are read from the tagged page-number artifact,
table rows from the structure tree, and headings are cross-checked against the
bold/italic lines the PDF sets them in.

Numbering: chapters "1. Scope" ... "5. Guidelines ...", sections "2.1",
"4.2", "5.4", then unnumbered topic headings under 5.2-5.4 (some wrapped onto a
second line, which a literal heading declares as two lines separated by
"\n"). Paragraphs are numbered 1-96 straight through the whole document.
Points are "a)" lists, "i." lists (paragraph 2) and bullets (paragraphs 1, 59, 75).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

LAYOUT = PdfLayout(
    first_page=3,
    last_page=29,
    header_patterns=(),  # furniture is tagged, not matched by text
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=37,
    tables="tagged",
    table_row_counts=(4, 9, 3, 1),  # 2.1, 2.2, 2.3 (3448: 2.3 is two tree tables)
    furniture_lines=0,  # the tagged furniture is the page number alone
    # Reviewed against poppler's reading of the same pages
    # (scripts/diff_guidance_vs_poppler.py): each is a kerning split of one word.
    word_repairs=frozenset({
        "Regulati on", "w ith", "fo r", "qualitat ive", "identificati on", "st ructure", "combinat ion",
        "pr oducts", "di stributor", "ar e", "cat egory", "c ertain", "proc ess", "wit h", "recom mend",
        "identi fied", "rel ation", "produc t", "r equired", "produ cts", "informat ion", "tar get",
        "subje ct", "distr ibution", "requi red", "ident ify", "expl icit", "ass essment", "serv ices",
        "manuf acturer", "o f", "a s", "t he", "th e", "t o", "market s", "f irms", "cl ients’",
        # not proposed by the heuristic; found by the poppler comparison
        "est ablishing", "prospe ctive)", "behavi our,", "i nvestors,", "manufa cturer’s", "c lient’s",
        "i nclude,", "narrow ly", "manufacturer’ s",
    }),
    # Heuristic proposals that are NOT splits: the left word is whole and the
    # fragment belongs to the next word ("comply w ith").
    not_splits=frozenset({"comply w", "market fo", "assess ex", "particular cl"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\.\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d)\s+(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "Identification of the potential target market by the manufacturer: categories to be\nconsidered": 3,
        "Identification of the potential target market: differentiation on the basis of the nature of\nthe product manufactured": 3,
        "Articulation between the distribution strategy of the manufacturer and its definition of\nthe target market": 3,
        "Timing and relationship of target market assessment of the distributor with other\nproduct governance processes": 3,
        "Relation between the product governance requirements and the assessment of\nsuitability or appropriateness": 3,
        "Identification of the target market by the distributor: categories to be considered": 3,
        "Identification of the target market: differentiation on the basis of the nature of the\nproduct distributed": 3,
        "Identification and assessment of the target market by the distributor: interaction with\ninvestment services": 3,
        "Distribution strategy of the distributor": 3,
        "Portfolio management, portfolio approach, hedging and diversification": 3,
        "Regular review by the manufacturer and distributor to respectively assess whether\nproducts and services are reaching the target market": 3,
        "Distribution of products manufactured by entities not subject to MiFID II product\ngovernance requirements": 3,
        "Application of product governance requirements to the distribution of products that\nwere manufactured before the date of application of MIFID II.": 3,
        "Identification of the ‘negative’ target market and sales outside the positive target market": 3,
        "Application of the target market requirements to firms dealing in wholesale markets (i.e.\nwith professional clients and eligible counterparties)": 3,
        "Professional clients and eligible counterparties as part of the intermediation chain": 4,
        "Professional clients as end-clients": 4,
    },
    title_lines=("Guidelines",),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
        PointRule("bullet", r"(?P<key>•)", "bullet"),
    ),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition"},
)
