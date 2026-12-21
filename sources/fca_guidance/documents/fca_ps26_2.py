"""fca-ps26-2: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_2
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-2",
    reference="PS26/2",
    title="PS26/2: Operational incident and third party reporting",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-2.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps26-2-operational-incident-third-party-reporting",
    # the PDF prints "March 2026"; the page says "published: 18/03/2026" (read 2026-11-22)
    published="2026-03-18",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps26-2-operational-incident-third-party-reporting",
    applies_from="2027-03-18",
    applies_note="The new rules come into force on 18 March 2027 (PS26/2 1.15; the instrument, para C). Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="March 2026",
    numbered_paragraphs=65,
    layout=scheme_ps26_2.LAYOUT,
    scheme=scheme_ps26_2.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of respondents (pp 36-38)",
        "Annex 2 Incident reporting templates (p39)",
        "Annex 3 Material third party templates for the register and notifications (p40)",
        "Annex 4 Abbreviations used in this paper (p41)",
        "Appendix 1 Made rules (legal instrument) (pp 42-71)",
    ),
    tags=GuidanceTags(
        about='FCA final rules on reporting operational incidents and material third-party arrangements, with a single incident definition and portal.',
        instruments=("uk-fsma-2000", "uk-psrs-2017"),
        firm_types=("all-regulated-firms", "payment-institution"),
        topics=("incident-reporting", "outsourcing", "operational-resilience"),
        source_note="Ch 1 summary and 'Who this applies to' (1.16).",
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(declared_lists=("p2.9:1.", "s-13.u2:1."))
