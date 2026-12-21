"""fca-fg22-5: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg22_5
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg22-5",
    reference="FG22/5",
    title="FG22/5: Final non-Handbook Guidance for firms on the Consumer Duty",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg22-5.pdf",
    # no publication page of its own: the PS22/9 page hosts the PDF ("Read FG22/5 [PDF]")
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps22-9-new-consumer-duty",
    # the PDF prints "July 2022"; the hosting page says "First published: 27/07/2022" (read 2026-11-22)
    published="2022-07-27",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps22-9-new-consumer-duty",
    status="in_force",
    status_as_of="2026-11-22",
    version="July 2022",
    numbered_paragraphs=518,
    layout=scheme_fg22_5.LAYOUT,
    scheme=scheme_fg22_5.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "back cover (p121)",
    ),
    tags=GuidanceTags(
        about="FCA's guidance on how firms should apply the Consumer Duty (Principle 12, PRIN 2A) to retail customers.",
        instruments=("uk-fsma-2000",),
        firm_types=("all-regulated-firms",),
        topics=("consumer-duty", "conduct-of-business", "product-governance", "governance"),
        source_note='Title and summary of the Consumer Duty guidance; scope chapter.',
    ),
)

# not closing paragraphs: wrapped lines of a bullet's last lines, not set at the paragraph's indent (pp 14, 60, 64, 75, 118);
# compared on the first entry's length (20 characters)
UNSPLIT_CLOSING = [(14, "agents and distribut"), (60, "package, firms need "), (64, "value. In addition, "),
                   (75, "appropriate touch po"), (118, "Lives survey, for ex")]
