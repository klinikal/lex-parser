"""fca-ps23-6: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps23_6
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps23-6",
    reference="PS23/6",
    title="PS23/6: Financial promotion rules for cryptoassets",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps23-6.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps23-6-financial-promotion-rules-cryptoassets",
    # the PDF prints "June 2023"; the page says "First published: 07/06/2023" (read 2026-12-23)
    published="2023-06-07",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps23-6-financial-promotion-rules-cryptoassets",
    applies_from="2023-10-08",
    applies_note="The rules have effect from 8 October 2023 (PS23/6 1.6). In force.",
    # "published", not "in_force": the operative text is the near final rules in Appendix 1, which are not served;
    # what is served is the FCA's explanation of them
    status="published",
    status_as_of="2026-12-23",
    version="June 2023",
    numbered_paragraphs=222,
    layout=scheme_ps23_6.LAYOUT,
    scheme=scheme_ps23_6.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 List of non-confidential respondents to CP22/2 (pp 66-67)",
        "Annex 2 Abbreviations used in this paper (pp 68-69)",
        "Appendix 1 Near final rules (legal instrument) (pp 70-93)",
    ),
    tags=GuidanceTags(
        about='FCA final policy on how cryptoassets may be marketed to UK consumers (financial promotion rules), for firms promoting cryptoassets, firms approving such promotions and registered cryptoasset businesses.',
        instruments=("uk-fsma-2000", "uk-mlrs-2017"),
        firm_types=("cryptoasset-firm",),
        topics=("financial-promotions", "conduct-of-business", "crypto-asset-services"),
        source_note='Contents list, ch 1 Summary ("Who this affects") and chapters 4-5 headings.',
    ),
)

# two lettered or roman lists printed inside one paragraph (the scheme has no point rule for them)
LANDING = dict(declared_lists=("p1.15:i.", "s-49.u18:a."))

# not closing paragraphs: wrapped lines of bullets that sit at the paragraph's indent (p16 "type token and as a result" in a
# "Fan tokens" bullet; p50 "to be in breach of our financial promotion rules" in a "Section 137S FSMA" bullet)
UNSPLIT_CLOSING = [(16, "type token and as a result, there"), (50, "to be in breach of our financial ")]
