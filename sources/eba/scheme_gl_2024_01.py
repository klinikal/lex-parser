"""How EBA/GL/2024/01 (guidelines amending the ML/TF risk factors guidelines) prints its structure.

Body region: pages 11-32 of the Final Report (chapters 1-4: the compliance
chapters and the amendments themselves, paragraphs 1-N). Pages 1-10 are the
cover, contents, summary and background; from page 33 on is the EBA's
cost-benefit analysis and consultation feedback.

The amendments are instructions ("In Guideline 1.7, the following point is
added: '...'") quoting the replacement text. The quoted text stays inside the
paragraph that quotes it; nothing here applies the amendments.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Quoted replacement text (NumberingScheme.quotes): text between a line-opening
# opening quote and a closing quote is carried as text of the node that quotes it, with its own lists and
# numbering left unread; the gate's in-text scan skips such nodes. The source's last quotation has no
# closing mark (quote_may_run_to_end). That is allowed only in the final paragraph and only with a pinned
# paragraph count, because an unclosed quote swallows everything after it. The gate scans a quoting node's
# lead-in for paragraph markers (point keys there are references, "point a) is replaced") and takes the
# quoted words out by their exact tokens, so a marker planted in the lead-in is found.
#
# The PDF breaks words at line ends with hyphens throughout (PdfLayout.wrapped_hyphens). A pair is joined by
# the document's own spelling elsewhere in a line ("customer" dropped the hyphen, "crypto-assets" kept it).
# A pair the document never shows is reported for a reviewed entry ("cus-~tomer" drops the hyphen, "sub-
# contractors" keeps it). Every pair the document's spelling decided is written to
# extraction.wrapped_hyphens as [pair, result, "dropped"|"kept"], and the gate checks it against the
# extractor, so no join is silent. Residual risk: where the document spells both forms elsewhere ("re-sign"
# and "resign") or neither, the rule cannot decide and the pair is reported for review; where it spells only
# one, a wrapped word of the other kind would be joined the wrong way and nothing independent would see it.
# Read extraction.wrapped_hyphens when adding a hyphen-wrapped document.
LAYOUT = PdfLayout(
    first_page=11,
    last_page=32,
    header_patterns=(r"GUIDELINES AMENDING THE ML/TF RISK FACTORS GUIDELINES",),
    footnote_first=1,
    footnote_count=9,
    wrapped_hyphens=True,
    # Kerning splits from poppler (scripts/propose_guidance_repairs.py) and the words broken at a
    # line end whose spelling the document never shows elsewhere ("x-~y" drops the hyphen).
    word_repairs=frozenset({
        "un-~dertaking(s)", "appropriate-~ness/knowledge",
        "add resses,", "4(1) (1)", "4(1) (2)",
        "account s", "address es", "ade-~quate", "circum vent", "commen-~surate", "commis-~sioning",
        "cust omer’s", "d oes", "e xposed", "ex-~ceeds", "ex-~posed", "exemp-~tion", "gen-~erated",
        "in-~dividuals", "in-~volve", "indica-~tors", "info rmation", "instru-~ments",
        "micro-pay-~ments", "mis-~conduct", "o f", "observ-~ing", "origi-~nator.", "pr oducts",
        "provi-~sion", "pur-~chased;", "purpose s", "re-~ceived,", "re-~curring", "re-~demption",
        "re-~liably", "reg-~ulator’s", "substan-~tive,", "techn ology", "tran saction",
        "transact ions", "typi-~cal",
    }),
    not_splits=frozenset({"Record keeping"}),  # two words (a heading quoted in an amendment)
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        # "(xii) ‘Guideline 21: Sectoral Guideline for crypto-asset services providers": the new guideline is inserted whole, so its
        # part opens with the quoted title, not "Amendments"; "(iii) Amendments to Guideline 1: Risk assessments: key principles for all firms" (wraps)
        HeadingRule(2, r"\((?P<number>[ivx]+)\)\s+(?P<title>Amendments?\s+.+)", noun="Part"),
        HeadingRule(2, r"\((?P<number>[ivx]+)\)\s+(?P<title>‘Guideline \d+:\s.+)", noun="Part", lines=2),
    ),
    literal_headings={
        "Status of these Guidelines": 2,
        "Reporting requirements": 2,
        "Addressees": 2,
        "Date of application": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    quote_may_run_to_end=True,  # paragraph 35's quotation has no closing mark in the PDF itself
    quotes=True,  # the replacement text is quoted ‘...’, with its own lists and numbering
    points=(
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("roman_paren", r"\((?P<key>[ivx]+)\)", "roman"),
    ),
)
