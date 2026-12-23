"""fca-ps19-3: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps19_3
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps19-3",
    reference="PS19/3",
    title="PS19/3: General standards and communication rules for the payment services and e-money sectors",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps19-03.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps19-3-general-standards-communication-rules-payment-services-e-money-sectors",
    # the PDF prints "February 2019" only (the landing page's "First published: 01/08/2018" is the consultation's date)
    published="2019-02-01",
    applies_from="2019-08-01",
    applies_note="Firms must comply with the rules and guidance from 1 August 2019 (PS19/3 1.4; Chapter 4). In force.",
    # "published", not "in_force": the operative text is the made rules in Appendix 1, which are not served;
    # what is served is the FCA's explanation of them
    status="published",
    status_as_of="2026-12-23",
    version="February 2019",
    numbered_paragraphs=112,
    layout=scheme_ps19_3.LAYOUT,
    scheme=scheme_ps19_3.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 List of non-confidential respondents to CP18/21 (p27)",
        "Annex 2 Abbreviations used in this paper (pp 28-29)",
        "Appendix 1 Made rules (legal instrument) (pp 30-45)",
        "the imprint (p46)",
    ),
    tags=GuidanceTags(
        about='FCA final rules extending the Principles for Businesses and communication rules to payment institutions, e-money institutions and account information providers, plus new rules on marketing currency transfer services.',
        instruments=("uk-psrs-2017", "uk-emrs-2011", "uk-fsma-2000"),
        firm_types=("payment-institution", "e-money-institution"),
        topics=("conduct-of-business", "financial-promotions"),
        source_note='Contents list and ch 1 Summary (what is changing, para 1.1-1.4).',
    ),
)

# the "Search" button above the running head is a form field: poppler reads it (and it is removed with the head), pypdf does not
FURNITURE_NOT_IN_PYPDF = ("Search",)

# chapter 5 "Other feedback" has a sub-heading of the same title, so the sections check takes a dropped chapter 5 for
# one that "recurs in the parse" and does not count it missing
KNOWN_BLIND = {"drop last": "the last chapter's title recurs as its own sub-heading (5 Other feedback / Other feedback)"}
