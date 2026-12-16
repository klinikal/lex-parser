"""How ESMA35-1872330276-2031 (suitability and periodic statement under MiCA) prints its structure.

Body region: pages 5-35 (the cover is page 1, the contents pages 3-4). Printed page numbers
are the PDF's. Paragraphs run straight through; chapters 1-6 are printed without a dot,
sections "5.1" ... "5.11" and "6.1" ... "6.3" end "(Guideline N)" and are followed by an
italic line "Relevant legislation: ..." (running prose, declared below). Bullets are "●".
Two unnumbered sub-headings sit inside guideline 6 of chapter 5 (5.6).

The tables are set line after line (a list of abbreviations, a two-term glossary): their
rows cannot be counted by the space between them (`table_rows_gapless`).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. table_rows_gapless=(0, 1, 2): rows set line after line cannot be counted by
# position. The structure tree's rows are kept and checked for what position can show (each row starts with
# its cells level; rows and cells run in page order), and table_row_counts (read off the PDF) is what
# notices a row merged or split in the tree. A test merges and splits a row in the tree itself and the
# declared count fails. poppler_bagged_headings lists the three headings the poppler comparison may take as
# an unordered bag of words.
LAYOUT = PdfLayout(
    # poppler reads these three printed headings out of order; the comparison may take exactly them out as a bag of words
    poppler_bagged_headings=(
        "5 Guidelines on certain aspects of the suitability requirements under MiCA",
        "5.3 Extent of information to be collected from clients (proportionality) (Guideline 3)",
        "5.7 Arrangements necessary to understand crypto-assets (Guideline 7)",
    ),
    # poppler prints three paragraph numbers 135-291 words from where they sit (beside long lists)
    moved_number_window=300,
    first_page=5,
    last_page=35,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=12,
    tables="tagged",
    table_rows_gapless=(0, 1, 2),  # all three tables: reference, abbreviations, definitions
    table_row_counts=(2, 3, 2),  # 2.1, 2.2, 2.3: read off the PDF, since position cannot count these
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        'requiremen ts',
        'Arti cle',
        'thei r',
        'fin ancial',
        'th ey',
        'whe n',
        'investm ent',
        'acc ount',
        'mai n',
        't he',
        're quirements',
        'provi ded',
        'informati on',
        'manageme nt',
        'fi nancial',
        'clie nt',
        'financi al',
        'knowl edge',
        'requ ested',
        'ab out',
        'c lient',
        'throug h',
        'shoul d',
        'cl ient',
        'tak ing',
        'suitabili ty',
        'c ould',
        'mea sures',
        'parti cularly',
        'th e',
        'lega l',
        'natu ral',
        '6 4',
        'serv ice',
        'di fferent',
        'indivi dual',
        'no t',
        'rob ust',
        's hould',
        'busi ness',
        'Mi CA',
        'poss ible',
        'inv estment',
        'monet ary',
        'ex pected',
        'rea son',
        'swit ch',
        'portfo lio',
        'cli ents',
        'pr oviders',
        'algorithm s',
        'u nderstand',
        'a n',
        'fe es',
        'pro viders',
        'mor e',
        'illiqui d',
        'pro vided',
        'c rypto-asset',
        # not proposed by the heuristic; found by the poppler comparison
        'permane nt', 'assessmen t.', 'assessm ent.', 'l iabilities', 'crypt o-', 'coul d,', 'pro cedures,',
        'ex plains', 'dis advantages', 'c rypto-assets',
    }),
    not_splits=frozenset({'as set', 'the re', 'complex c'}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-6])\.?\s+(?P<title>[A-Z].*)"),
        # "5.10Costs and benefits ...": the PDF prints no space after two-digit section numbers
        HeadingRule(2, r"(?P<number>\d\.\d+)\s*(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "Inviting the group of two or more natural persons to designate a representative": 3,
        "Collecting information about each individual client and assessing the suitability for each\nindividual client": 3,
    },
    # the italic line under every guideline heading: running prose, served as text
    emphasised_prose=(  # one entry per occurrence: the gate counts them
        'Relevant legislation: Articles 66(1) and (2) and 81(1), (8), (10) and (11) of MiCA.',
        'Relevant legislation: Article 81(1), (8) and (10) of MiCA.',
        'Relevant legislation: Article 81(1), (8) and (10) of MiCA.',
        'Relevant legislation: Article 81(1), (8) and (10) of MiCA',
        'Relevant legislation: Article 81(1) and (10) of MiCA.',
        'Relevant legislation: Article 81(1), (8), (10) and (12) of MiCA.',
        'Relevant legislation: Article 81(10) of MiCA.',
        'Relevant legislation: Article 81(1), (10), (11) and (12) of MiCA.',
        'Relevant legislation: Article 81(1), (10) and (12) of MiCA.',
        'Relevant legislation: Article 81(1), (10) and (12) of MiCA.',
        'Relevant legislation: Articles 68(5) and 81(7) of MiCA.',
        'Relevant legislation: Article 81(14) of MiCA.',
        'Relevant legislation: Article 81(14) of MiCA.',
        'Relevant legislation: Article 81(14) of MiCA.',
    ),
    keep_spaced_dashes=("assess - in", "clients - part", "group - should", "guidelines - the"),  # the author's own dashes ("The clients - part of the group - should")
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3),
    title_unit_h_levels=(1, 2, 3),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("roman_paren", r"\((?P<key>[ivx]+)\)", "roman", line_start_only=True),
        PointRule("bullet", r"(?P<key>[●•])", "bullet"),
    ),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition"},
)
