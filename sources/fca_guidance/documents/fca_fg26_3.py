"""fca-fg26-3: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_3
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-3",
    reference="FG26/3",
    title="FG26/3: Operational Incident Reporting",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-3.pdf",
    # FG26/3 has no publication page of its own (the guessed fg26-3-... pages return 404); the PS26/2 page hosts
    # and links the PDF (read 2026-11-22), so it is the landing page, as for the Approach Document
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps26-2-operational-incident-third-party-reporting",
    # the PDF prints "March 2026"; no day is printed anywhere
    published="2026-03-01",
    applies_from="2027-03-18",
    applies_note="The incident reporting rules that this guidance supports come into force on 18 March 2027 (FG26/3 2.7; "
                 "PS26/2 1.15). Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="March 2026",
    numbered_paragraphs=59,
    layout=scheme_fg26_3.LAYOUT,
    scheme=scheme_fg26_3.SCHEME,
    not_modelled=(
        "cover (p1) and contents (p2)",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how firms report operational incidents, with the reporting templates.',
        instruments=("uk-fsma-2000", "uk-psrs-2017"),
        firm_types=("all-regulated-firms", "payment-institution"),
        topics=("incident-reporting", "reporting", "operational-resilience"),
        source_note='Title, contents and the md notes (chapters 1-7, reporting templates); read with PS26/2 1.15-1.16 for scope.',
    ),
)
