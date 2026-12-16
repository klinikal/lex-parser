"""How EBA/GL/2021/02 (ML/TF risk factors, the EBA's own 2023 consolidation) prints its structure.

Body region: pages 2-128 (chapters 1-3, Title I Guidelines 1-7, Title II sectoral Guidelines 8-20, the Annex).
Nothing here applies EBA/GL/2024/01; the registry records it as applicable but not incorporated."""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document.
#
# Numbering: paragraph numbers are scoped by guideline ("1.1", "9.12": NumberingScheme.paragraph with a
# scope group). Chapter 3 prints "1." again, so it is a restart heading ("chapter-3.p1"). The Annex has no
# number ("annex.p1"). About 60 repeated unnumbered sub-headings ("Measures", "Risk factors") are identified
# through their guideline (qualify_unnumbered). A marker may have no space after it ("10.Competent":
# paragraph_gap_optional). Three headings printed inside one numbered list in the Annex (a) to l)) start no
# article (inline_headings; their words are not served). Guideline headings are exactly their first line
# (lines=1); wrapped titles are declared in heading_continuations and the gate fails a heading over
# max_heading_lines.
#
# Amendment marks: the EBA's "A1 ... O" marks around text amended by EBA/GL/2023/03 are removed from the
# text, counted (amendment_marker_count) and kept as Amendment records on the units between them. An "A1"
# with no closing "O" fails unless amendment_open_at_end says the last span runs to the end (the Annex).
# Each unit's Amendment records must be exactly those of the span it sits in. Only the first two pages carry
# a running header (header_every_page=False; header_lines=2 is asserted exactly, so a header leaking onto
# page 4 fails).
#
# Drawn markers: the PDF draws many list markers as shapes with no text, so the item's line opens with a
# space. 778 such lines are pinned by drawn_marker_lines. Four lettered lists whose drawn marker ends a
# roman sub-list (8.17, 12.8, 17.4, 17.6) are declared in drawn_lists: they get their letters and are served
# as "a)" points, and an undeclared drawn line after a roman list fails the extraction, because it would
# land in the wrong unit. Every other glyph-less line is only counted, so the rest of the document's
# lettered and bulleted lists stay running text of their paragraph (item boundaries are not in the text
# layer).
#
# Guideline 2 is the known gap: its paragraph numbers ("2.1." to "2.21.") and its a)/b)/c) and i./ii.
# markers are all drawn shapes, so it is served as unnumbered units whose text runs several numbered
# paragraphs together (2.21 sits inside point b) of the 2.20 unit; the closing sentence about guidelines
# 1.30 and 1.31 is inside customer-risk-factors.u3). Its bullets leave only a leading space, so the units
# are long (about 9.7k characters): pypdf cannot say where a list ends, and splitting at bullets would glue
# the sentence after a list onto its last bullet. The split is deferred: using poppler's layout for list ends
# is the intended fix.
#
# Footnotes: a number glued to a digit on a page with a date is resolved by a reviewed hint
# (footnote_hints). Footnote 4 runs onto page 17 and its tail is declared (footnote_continuations); a
# footnote left with an unclosed bracket and no declaration fails.
#
# pending_amendments is unit-level and derived. The amending document (EBA/GL/2024/01) writes
# lifecycle.amends_targets (the paragraphs its instructions name, read from their lead-ins), and the gateway
# puts pending_amendments only on those units. A Guideline with no printed numbers (Guideline 2) flags all
# its unnumbered units when an instruction names one of its paragraphs. With the amending document not
# cached, every unit says scope: unknown rather than looking clean. Amending documents are derived from the
# registry (a document that amends this reference appears on it); the hand list in the registry holds only
# what the consolidation carries, and a test checks both directions agree.
#
# The ordered poppler comparison tolerates spaced or joined hyphens only in compounds declared per fixture.
LAYOUT = PdfLayout(
    first_page=2,
    last_page=128,
    header_patterns=(r"FINAL",),
    footnote_first=1,
    footnote_count=16,
    footnote_continuations=((17, 3),),  # footnote 4 runs over onto page 17 (3 lines)
    # the EBA's consolidation marks text changed by EBA/GL/2023/03: "A1" before it, "O" (original) after
    amendment_regions=((r"\uf0daA1", r"\uf0daO", "EBA/GL/2023/03"),),
    amendment_marker_count=5,  # A1 x3, O x2
    amendment_open_at_end=True,  # the Annex is wholly new: its A1 has no closing O
    # Kerning splits proposed from poppler's reading and reviewed in context; the ordered independent
    # comparison checks them.
    word_repairs=frozenset({
        "1. 30", "1.3 1,", "20 15/849.", "1 8a(1)", "E - money",
        "C ompliance", "F or", "ML/ TF", "AML /CFT",
        "C EU", "Do es", "G uidelines", "a part", "a re", "accoun t", "alongsid e", "an d",
        "anot her", "anywhe re", "appro priate", "ascert ain", "assessm ent", "authori sed",
        "be neficiaries", "ben eficial", "c omparison", "channel s", "co mpliance", "co urse",
        "con tributing", "contro l", "cus tomer’s", "de scribed", "e stablish", "entit ies",
        "exten t", "f actors", "f ictitious", "f irms", "follo wing", "government al", "h eld",
        "i ncreased", "identificat ion", "identit y;", "impor tant", "in dividual", "inclu ding",
        "inco rporating", "increas ed", "ins titution", "l ow,", "lev el", "limitation s",
        "m easures", "mean s", "measu res", "migh t", "mone y", "n ot", "no t", "o f", "o r",
        "o wnership", "ob ligations", "p olicies", "p rohibit", "pa yer", "par ts", "prejudic e",
        "pu blic", "r isk", "r isk-sensitive", "redem ption/repayment", "rel ationship.",
        "relatio nship", "res pective", "reviewi ng", "robu st", "secto ral", "servic es",
        "situat ions", "str ucture", "stru ctures", "suc h", "super visory", "t ake", "t he",
        "ta ke", "th e", "the se", "tr ansactions,", "tra nsaction", "transa ctions", "und er",
        "understandin g", "up on", "w ith", "whe re", "whic h", "wi ll", "wor ks",
    }),
    header_every_page=False,
    header_lines=2,  # "FINAL" on pages 2 and 3 only: asserted exactly
    # Lettered list markers the PDF draws as shapes (no text): reviewed against the rendered pages 53, 79-80,
    # 106-107 and 108-109. Each list below has a drawn a), b), c)... and, in three of them, roman items that
    # ARE text under one of the letters; without the letters the last items landed in the wrong unit
    # (8.17 f) after e) iv.; 17.4 b); 17.6 b)-d)). Every other glyph-less line of the region (the whole of
    # Guideline 2, and the lists elsewhere that stay in their paragraph's text) is only COUNTED.
    drawn_marker_lines=778,
    drawn_lists=(("8.17.", 6), ("12.8.", 3), ("17.4.", 11), ("17.6.", 4)),
    footnote_hints=((1, "1093/20101."),),
    not_splits=frozenset({"other TF", "Annex II", "perform ex", "through ex", "ex post", "individual e", "which e", "redeem e", "with TF", "particular t", "under G", "accounts h"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        # Chapter 3 restarts the paragraph numbering at 1 (the source's own), so it is a restart heading
        HeadingRule(1, r"(?P<number>3)\.\s+(?P<title>Implementation)", noun="Chapter", restart=True, lines=1),
        HeadingRule(1, r"(?P<number>(?P<n>[1-2]))\.\s+(?P<title>[A-Z].*)", sequential=True, lines=1),
        HeadingRule(1, r"Title (?P<number>[IV]+):\s+(?P<title>.+)", noun="Title", qualify=True, lines=1),
        HeadingRule(2, r"Guideline (?P<number>\d+)\s*:?\s+(?P<title>.+)", noun="Guideline", qualify=True, lines=1),
        # the Annex's items are numbered 1., 2. again, and it has no number of its own
        HeadingRule(1, r"Annex:\s+(?P<title>.+)", noun="Annex", restart=True, lines=1),
    ),
    literal_headings={
        "Status of these guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter": 2,
        "Scope of application": 2,
        "Definitions": 2,
        "Date of application": 2,
        "Respondents established in high-risk third countries, and correspondent relationships": (3, 2),
        "Keeping risk assessments up to date": 3,
        "Business-wide risk assessments": 3,
        "Proportionality": 3,
        "Implementation": 3,
        "Linking the business-wide and individual risk assessments": 3,
        "Individual risk assessments": 3,
        "Initial Customer Due Diligence": 3,
        "Obtaining a holistic view": 3,
        "Ongoing customer due diligence": 3,
        "Sources of information": 3,
        "General considerations": 3,
        "Customer risk factors": 3,
        "Countries and geographical areas": 3,
        "Products, services and transactions risk factors": 3,
        "Delivery channel risk factors": 3,
        "Taking a holistic view": 3,
        "Weighting risk factors": 3,
        "Categorising risk": 3,
        "Customer due diligence": 3,
        "Financial inclusion and de-risking": 3,
        "Beneficial owners": 3,
        "Beneficial ownership registers": 3,
        "Control through other means": 3,
        "Identifying the beneficial owner of a public administration or a state-owned enterprises": 3,
        "Identifying the customer’s senior managing officials": 3,
        "Evidence of identity": 3,
        "Non-face to face situations": 3,
        "Using innovative technological means to verify identity": 3,
        "Establishing the nature and purpose of the business relationship": 3,
        "Simplified customer due diligence": 3,
        "Enhanced customer due diligence": 3,
        "Politically Exposed Persons": 3,
        "High-risk third countries": 3,
        "Correspondent relationships": 3,
        "Unusual transactions": 3,
        "Other high-risk situations": 3,
        "Other considerations": 3,
        "Monitoring": 3,
        "Transaction monitoring": 3,
        "Keeping CDD information up to date": 3,
        "Risk factors": 3,
        "Product, service and transaction risk factors": 3,
        "Country or geographical risk factors": 3,
        "Measures": 3,
        "Respondents based in non-EEA countries": 3,
        "Respondents based in EEA countries": 3,
        "Distribution channel risk factors": 3,
        "Pooled accounts": 3,
        "Customers that offer services related to virtual currencies": 3,
        "Product risk factors": 3,
        "Customer Due Diligence measures": 3,
        "Use of agents": 3,
        "Transaction risk factors": 3,
        "Customer and beneficiary risk factors": 3,
        "Product, service or transaction risk factors": 3,
        "Enhanced Customer Due Diligence": 3,
        "Simplified Customer Due Diligence": 3,
        "Country or geographical risk factor": 3,
        "Customers due diligence": 3,
        "Simplified due diligence (SDD)": 3,
    },
    # every heading level but 0 (the inline headings, printed between the items of a list and served in place) is served as a
    # unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3),
    title_unit_h_levels=(1, 2, 3),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?:(?P<scope>\d+)\.)?(?P<n>\d+))\.",
    paragraph_gap_optional=True,
    max_heading_lines=2,  # no heading here wraps over more than two lines: more means text glued onto it
    # the titles of Guidelines 17-19 wrap onto a second line
    heading_continuations=("platforms", "providers (PISPs) and account information service providers (AISPs)",
                           "currency exchange offices"),
    # headings printed between two items of the Annex's lettered list (the gate fails on any other line that
    # reads like one: see NumberingScheme.inline_headings)
    inline_headings=("Governance and exertion of control", "Reputation/adverse media findings", "Funding methods",
                     "Operations in jurisdictions associated with higher ML/TF risks and high-risk third countries"),
    qualify_unnumbered=True,
    points=(
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
    ),
)
