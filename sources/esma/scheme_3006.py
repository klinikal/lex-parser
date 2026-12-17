"""How ESMA35-43-3006 (MiFID II appropriateness and execution-only guidelines, 12 April 2022) prints its structure.

Body region: pages 3-24 (page 1 is the cover, page 2 the contents); the printed page number is the PDF's.
Chapters "I." ... "V." (roman, dotted), unnumbered topic headings in capitals, "Guideline N" (13) as the
lowest heading, each followed by a line naming the legislation it rests on in brackets. Paragraphs 1-96
run straight through; lists are "a." points and bullets.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Same house style as ESMA35-43-3172: chapters "I." to "V.", thirteen "Guideline N"
# headings under unnumbered topic headings (capitals or title case, declared). The first paragraph under
# each guideline is set in bold, so its lines are declared prose (emphasised_prose, one entry per printed
# line), and so is the legislation line in brackets under each topic heading. Two small geometry tables, 22
# furniture lines ("ESMA PUBLIC USE"). Lists are "a." points (paragraph 1) and bullets; "(i) ... (ii)" in
# paragraph 8 is run-in text and stays text.
#
# Paragraph 60 returns to its original indent after two bullets, still in bold. Declared
# settings: one spaced dash that ends a line ("those that do not -" / "also take": keep_spaced_dashes,
# counted across the line break by the gate), one bagged heading ("V. Guidelines on ..." is read out of
# order by poppler) and moved_number_window=170 (paragraph numbers 14, 23, 26 and 81 sit 107-167 words from
# where poppler prints them). Applies from "six months" after publication in all languages; the dates are
# inferred (see dates_basis in the registry).
LAYOUT = PdfLayout(
    # poppler prints paragraph numbers 14, 23, 26 and 81 up to 167 words from where they sit (beside bullet lists)
    moved_number_window=170,
    poppler_bagged_headings=("V. Guidelines on certain aspects of the MiFID II appropriateness and execution-only requirements",),
    block_starts=True,
    bold_list_closings=True,
    first_page=3,
    last_page=24,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=19,
    tables="geometry",
    table_row_counts=(3, 3),
    furniture_lines=22,
    word_repairs=frozenset({'s ervice', 'bas is', 'ris k', 'c lient', 'o f', 'the y', 'c lients', 'seekin g', 'conver sations', 'his /her', 'as sessment.', 'help ing', 'reliabl e', 'emphasi sing', 'like ly', 's upervise', 'suf ficiently', 'simpl e', 'in teraction', 'the se', 'wh en', '“te st”', 'prod uct', 'informat ion', 'wi th', '(als o', 'i nvestment', 'ove rall', 'w ith', 't o', 'compet ent', 'i s', 'wh ich', 'c ertain', 'guideline s', 'e nvisaged', 'bei ng', 'a ppropriate,', 'th e', 'im plementing', 'c hange', 'reg ime', 'ensur ing', 'woul d', 'c ollected', 'informa tion', 'co uld', 'a nd', 'no n-advised', 'h as', 'satisfa ctory', 'propo rtionate', 'prov ided'}),
    not_splits=frozenset({'products w', 'investment s'}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    closing_blocks=True,
    headings=(
        HeadingRule(1, r"(?P<number>[IV]+)\.\s+(?P<title>[A-Z].*)"),
        HeadingRule(4, r"(?P<title>Guideline (?P<number>\d+))"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "Legislative references": 2,
        "Definitions": 2,
        "Status of the guidelines": 2,
        "Reporting requirements": 2,
        'INFORMATION TO CLIENTS ABOUT THE PURPOSE OF THE APPROPRIATENESS\nASSESSMENT AND ABOUT EXECUTION-ONLY': 2,
        'KNOW YOUR CLIENT AND KNOW YOUR PRODUCT': 2,
        'MATCHING CLIENTS WITH APPROPRIATE PRODUCTS': 2,
        'OTHER RELATED REQUIREMENTS': 2,
        'Arrangements necessary to understand clients': 3,
        'Extent of information to be collected from clients (proportionality)': 3,
        'Reliability of client information': 3,
        'Relying on up-to-date client information': 3,
        'Client information for legal entities or groups': 3,
        'Arrangements necessary to understand investment products': 3,
        'Arrangements necessary to ensure a consistent appropriateness assessment': 3,
        'Effectiveness of warnings': 3,
        'Qualifications of firm staff': 3,
        'Record-keeping': 3,
        'Determining situations where the appropriateness assessment is required': 3,
        'Controls': 3,
    },
    emphasised_prose=(  # one entry per printed line
        '(Article 24(1), 24(4), 24(5), 25(3) and 25(4) of MiFID II)',
        'their clients , by using clear and simple language, about the appropriateness',
        'assessment and its purpose which is to enable the firm to act in the client’s best',
        'interest.',
        '(Articles 16(2) and 25(3) of MiFID II and Article 55 of the Delegated Regulation)',
        'information necessary to conduct the appropriateness assessment in relation to',
        'the specific product types offered or demanded .',
        'potential client’s knowledge and experience, firms should take into account the',
        'type and characteristics of the investment products or services to be considered',
        '(i.e., the level of complexity and risk of the investment products or services) and',
        'the nature of the client.',
        'information provided by their clients is reliable and consistent, without unduly',
        'relying on clients’ self-assessment.',
        'experience, firms should establish procedures defining the frequency of updating',
        'such information in order to ensure that the information remains up to date and is',
        'accurate and complete for the purpose of the appropriateness assessment.',
        'appropriateness assessment in situations where a client is a legal person or a',
        'group of two or more natural persons or where one or more natural persons are',
        'represented by another natural person. Such a policy should be drafted in',
        'accordance with the general guideline 6 and supporting guidelines enshrined in',
        'ESMA Guidelines on certain aspects of the MiFID II suitability requirements .',
        '(Articles 16(2) and 25(3) of MiFID II)',
        'the characteristics, nature, and features of investment products in order to allow',
        'them to assess if such products are appropriate to their clients.',
        'appropriate for the client, firms should establish policies and procedures to',
        'ensure that they consistently take into account:',
        'necessary to assess whether an investment product is appropriate;',
        'the appropriateness assessment.',
        'Firms should establish policies and procedures enabling them to issue a clear and',
        'not misleading warning in case they consider that the investment service or',
        'product is not appropriate for the client or potential client.',
        'information is provided by the client on his/her knowledge or experience, or in',
        'case the assessment of such information shows that the investment service or',
        'product offered or demanded is not appropriate for the client, must be prominent,',
        'clear, and not misleading.',
        'play in this assessment and have an adequate level of skills, knowledge, and',
        'expertise, including sufficient knowledge of the relevant regulatory requirements',
        'and procedures in order to discharge their responsibilities . To that end, firms',
        'should regularly train their staff.',
        '(Articles 16(6), 16(7), 25(5) and 25(6) of MiFID II and Articles 56(2) and 72 and 76 of the',
        'referred to in Article 56(2) of the MiFID II Delegated Regulation, firms should at',
        'least:',
        'and transparent record -keeping regarding the appropriateness assessment,',
        'including the collection of information from the client and the non -advised',
        'service provided;',
        'detection of failures regarding the appropriateness assessment;',
        'and for competent authorities;',
        'record-keeping arrangements.',
        '(Articles 16(2), 25(3) and 25(4) of MiFID II and Article 57 of the Delegated Regulation)',
        'determine situations where an appropriateness assessment needs to be',
        'performed and avoid performing one in situations where a suitability assessment',
        '(Articles 16(2), the second subparagraph of 16(5) and 25(3) of MiFID II and 76 of the',
        'ensure compliance with the appropriateness requirements.',
    ),
    keep_spaced_dashes=('not - also',),  # the author's own dash, set at a line end ("those that do not -" / "also take")
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha", line_start_only=True),
        PointRule("bullet", r"(?P<key>•)", "bullet"),
    ),
    tables={"Legislative references": "reference", "Definitions": "definition"},
)
