"""fca-ps25-12: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps25_12
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps25-12",
    reference="PS25/12",
    title="PS25/12: Changes to the safeguarding regime for payments and e-money firms",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps25-12.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps25-12-changes-safeguarding-regime-payments-and-e-money-firms",
    # the PDF prints "August 2025"; the landing page says "First published: 07/08/2025" (read 2026-11-21)
    published="2025-08-07",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps25-12-changes-safeguarding-regime-payments-and-e-money-firms",
    # the Supplementary Regime (PS para 2.33, 10.2; the landing page "will come into force on 7 May 2026")
    applies_from="2026-05-07",
    applies_note="Supplementary Regime only. The Post-Repeal Regime has no date: the FCA will consider "
                 "the feedback and 'whether we should progress with the Post-Repeal Regime' (PS 7.1).",
    # "published", not "in_force": the policy statement's operative text is the made rules in Appendix 1,
    # which are not served; what is served is the FCA's explanation of them, which is published, not in force
    status="published",
    status_as_of="2026-11-21",
    version="August 2025",
    numbered_paragraphs=138,
    layout=scheme_ps25_12.LAYOUT,
    scheme=scheme_ps25_12.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of respondents (p49)",
        "Annex 2 Cost benefit analysis detailed methodology (pp 50-56)",
        "Annex 3 Abbreviations used in this paper (pp 57-58)",
        "Appendix 1 Made rules (legal instrument) (pp 59-176)",
    ),
    tags=GuidanceTags(
        about="The FCA's policy statement on its changes to the safeguarding rules for payment and e-money firms "
              "(books and records, monitoring and reporting, resolution packs); the made rules themselves are not served.",
        instruments=("uk-psrs-2017", "uk-emrs-2011"),
        firm_types=("payment-institution", "e-money-institution", "credit-union"),
        topics=("safeguarding", "governance", "reporting"),
        source_note="Title and chapter 1 (summary, 'Who this affects': payments and e-money firms safeguarding "
                    "relevant funds under the PSRs 2017 and EMRs 2011); 'What we are changing' (books and records, "
                    "monitoring and reporting, safeguarding).",
    ),
)
