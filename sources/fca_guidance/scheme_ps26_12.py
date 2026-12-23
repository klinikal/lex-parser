"""How PS26/12 (Crypto Regime: A Prudential Regime for Cryptoasset Firms, June 2026) prints its structure.

A tagged InDesign policy statement in the PS26/11 template: no running head, a page number at the foot,
chapter-scoped paragraphs "1.1". Body region: Chapters 1-8, PDF pages 4-74 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of
non-confidential respondents (p75); Annex 2, the abbreviations (pp 76-78); and Appendix 1, the made rules
(pp 79-244, the legal instruments with their own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figure 1 (p12), a flow chart: its text is left out and described
    figures=(
        Figure(
            page=12,
            caption="Figure 1 – Deduction of cryptoassets from regulatory capital",
            area=(0.0, 120.0, 595.0, 520.0), lines=31,
            description=(
                "A flow chart that starts at \"Qualifying cryptoasset holding\" and asks four yes/no questions in turn: whether "
                "the cryptoasset is classified as an intangible asset under applicable accounting standards; whether it is a "
                "UK-issued qualifying stablecoin; whether it is not traded on a UK qualifying cryptoasset trading platform, or is "
                "held in the trading book but cannot be valued in line with the prudent valuation requirements in CRYPTOPRU; and "
                "whether it is issued by the firm or a connected party, or they are in control of the supply. "
                "A Yes to the first, third or fourth question leads to \"Deducted from CET1 capital\" and a Yes to the second leads "
                "to \"Not deducted from CET1\"; a No leads to the next question, and a No to the fourth leads to \"Not deducted "
                "from CET1\"."),
        ),
    ),
    first_page=4,
    read_tagged_tables=True,  # every tagged data table is read by cell (common.table_cells)
    last_page=74,
    header_patterns=(),
    has_running_head=False,
    # the p12 decision-tree figure: its boxes are several lines tall and sit beside Yes/No labels, which a row
    # read splices into each other's sentences
    
    # the closing paragraph that follows a bullet list ("However, ...") starts back at the paragraph's indent: recorded
    # by the extractor, counted, and read by the scheme's closing_blocks
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5, (18, True): 6},
    # the sixth-level headings are black bold italic, which is also the face of bold lead-ins ("a) Capital requirement
    # simplified ...", "When the test is applied") that the PDF's tag tree does NOT tag as headings: only the six lines
    # it does tag are declared, by text
    heading_colour_text={
        "#ffffff": r"Our [Rr]esponse",
        ("#000000", True): r"PMR – CP25/(15|42)|FOR|K‑SII|K‑RCS|K‑CCO, K‑CTF and K‑CCS",
    },
    heading_exclude=(r"(CP\d\d/\d+ )?Question \d+:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (5 candidates): each is a word and "UK"/"EU", or a word and a letter ("Asset B",
    # "Category B"), not one word cut by kerning.
    not_splits=frozenset({"with UK", "uniform EU", "Category B", "Asset B", "just UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    title_unit_levels=(1, 3, 4, 5, 6),
    closing_blocks=True,
    # 3.54 points forward in running text: "Paragraphs 3.55 to 3.85 cover ..., K-CCD is covered in paragraphs 3.86 to
    # 3.98": cross-references to other paragraphs, not boundaries
    scan_ignore=(
        (r"Paragraphs 3\.55 to 3\.85 cover trading book positions and K-NCP, K-CCD is covered in paragraphs 3\.86 to 3\.98",
         "cross-references from 3.54 to paragraphs 3.55-3.85 and 3.86-3.98, in running text"),
    ),
)
