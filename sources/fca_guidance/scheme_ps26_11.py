"""How PS26/11 (Crypto Regime: Regulated Cryptoasset Activities, June 2026) prints its structure.

A tagged InDesign policy statement in the PS25/12 template: no running head, a page number at the foot,
chapter-scoped paragraphs "1.1". Body region: Chapters 1-10, PDF pages 4-97 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of
non-confidential respondents (pp 98-99); Annex 2, the abbreviations table (pp 100-102); and Appendix 1, the
made rules (pp 103-265, the legal instruments with their own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # the matrix on p65 holds whole sentences in its rows, which are served; the icons that fill its party columns have no
    # text. Nothing is left out; the diagram is described.
    figures=(
        Figure(
            page=65,
            anchor="Note: This diagram assumes Firm A is carrying on Article 9N in the UK",
            description=(
                "A matrix of nine numbered scenarios against columns headed Client, Firm A, Firm B and Firm C, with an "
                "\"Application of CASS 17\" column at the right. "
                "In the four party columns, icons mark who has control by any means defined in Article 9N (a steering-wheel icon), "
                "who has a contractual arrangement to provide a custody service to the client (a document icon), who holds the "
                "full key or enough shards to execute a transaction (a key icon), and who holds a key shard that cannot on its "
                "own execute a transaction (a small round or bar-shaped icon); a legend under the matrix names the four icons. "
                "The scenario text and the CASS 17 column are served; the icons are not."),
        ),
    ),
    first_page=4,
    read_tagged_tables=True,  # every tagged data table is read by cell (common.table_cells)
    last_page=97,
    header_patterns=(),
    has_running_head=False,
    block_order_pages=(65,),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our response( to feedback on the CBA)?"},
    heading_exclude=(r"Question \d+:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (21 candidates the vocabulary heuristic proposed). "defi ned" is a real kerning
    # split of one word, in the 12px table of the p65 diagram; every other candidate is two real words, a word
    # and an acronym or letter ("effective UK", "Firms B"), "ie", or a reference printed "CP 25/40".
    word_repairs=frozenset({"defi ned"}),
    not_splits=frozenset({
        "effective UK", "with UK", "separate UK", "large UK", "require UK", "protect UK", "delay UK", "Direct UK",
        "address UK", "Allow UK", "allow UK", "where UK", "avoid UK", "current UK", "under UK", "monitor UK",
        "Firms B", "cryptoasset ie", "CP 25/40", "CP 25/42",
    }),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    # every heading level is served: an ancestor heading is otherwise not served, and these name the topic ("Question 7 -
    # guidance to check 3 price sources ...") that every Feedback and Our response under them is about; "Feedback"
    # (level 4) is followed straight by an italic sub-heading on p53 and would be served nowhere
    title_unit_levels=(1, 3, 4, 5),
)
