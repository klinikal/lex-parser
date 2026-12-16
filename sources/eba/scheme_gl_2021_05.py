"""How EBA/GL/2021/05 (internal governance under CRD) prints its structure.

Body region: pages 14-64 of the Final Report (chapters 1-4, paragraphs, and
Annex I). Pages 1-13 are the cover, contents, summary and background; from
page 64 on is the EBA's cost-benefit analysis and consultation feedback.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Quirks the parse keeps rather than fixes. The Addressees paragraph is printed without a number (paragraph
# 5 is followed by it, then 6), and the notification deadline is the placeholder "([dd.mm.yyyy])" (registry
# compliance_deadline is null). Annex I's items restart at "1.", so they are "Annex I, paragraph 1" with ids
# annex-I.p1 (HeadingRule(restart=True); a heading nested under a restart heading is refused). Section
# headings can end in a footnote marker ("Composition of committees20"): the marker is removed.
LAYOUT = PdfLayout(
    first_page=14,
    last_page=64,
    header_patterns=(r"FINAL REPORT ON GUIDELINES ON INTERNAL GOVERNANCE",),
    footnote_first=7,
    footnote_count=42,  # 7-48
    # heading 5.6 is set with wide gaps and poppler reads its words out of order, so it is taken out as a bag of words
    poppler_bagged_headings=("5.6 Combined committees",),
    # Kerning splits, proposed from poppler's reading (scripts/propose_guidance_repairs.py)
    # and reviewed in context.
    word_repairs=frozenset({
        "Cou ncil", "‘EBA/GL/ 2021/05’.", "an d", "gend er", "financia l", "ML /TF", "E conomic", "Regu lation", "a nalysis", "activi ties", "addit ion", "agenda s",
        "app lied),", "appropriat eness", "authori ty", "av ailable", "b e", "bo dy", "breach es",
        "bus iness", "busine ss", "c onsequences", "ca se,", "characterist ics", "close st",
        "co nclusions", "committ ed", "committ ee,", "confli ct", "di saster", "document ed",
        "e nable", "e xternal", "encourage s", "escal ated,", "f ollow", "f unction", "fo r",
        "frame work", "framewo rk", "full y", "function s", "gover nance", "havi ng", "i nto",
        "i t", "importa nce", "inc luded", "ind ependent", "infor mation", "intend ed",
        "interact ing", "lin e.", "manage ment", "mechanism s", "membe rs", "o bjections", "o f",
        "objectiv es", "ot her", "oversee ing", "p artially", "pr ovided", "pro cedures",
        "pro vision", "proce dures", "proces ses", "r equirements", "regula tions,", "repor ting",
        "respon sibilities", "result s", "robu st", "s hould", "s ubsidiaries", "sh ould",
        "shoul d", "sig nificant", "steer ing", "suf ficient", "supe rvisory", "susta inable",
        "t he", "t his", "ta ken", "te rms", "th at", "th e", "th eir", "tha t", "the ir",
        "themselve s", "there to,", "thr ough", "to p:", "understandin g", "undertaking s",
    }),
    # Heuristic proposals that are NOT splits: the left word is whole and the fragment
    # begins the next word ("form av ailable", "under EU and", "appropriate de minimis").
    not_splits=frozenset({"form av", "function sh", "committee s", "perform th", "with EU", "under EU", "appropriate de", "reports t", "potential c"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        HeadingRule(2, r"Title (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Title"),
        HeadingRule(2, r"Annex (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Annex", restart=True, lines=3),
        HeadingRule(4, r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
        HeadingRule(3, r"(?P<number>(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
    ),
    literal_headings={
        "Status of these guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter": 2,
        "Addressees": 2,
        "Scope of application": 2,
        "Definitions": 2,
        "Date of application": 2,
        "Repeal": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
)
