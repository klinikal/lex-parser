"""fca-fg26-7: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_7
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-7",
    reference="FG26/7",
    title="FG26/7: Approach to International Cryptoasset Firms (AICF)",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-7.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF's cover prints "Published: 30 June 2026"
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The guidance is for international firms seeking authorisation for the regulated cryptoasset "
                 "activities, which start on 25 October 2027. Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="30 June 2026",
    numbered_paragraphs=52,
    layout=scheme_fg26_7.LAYOUT,
    scheme=scheme_fg26_7.SCHEME,
    not_modelled=(
        "the cover block at the top of page 1 (document type, title, reference and date): five lines",
    ),
    tags=GuidanceTags(
        about='FCA guidance on its approach to international cryptoasset firms and when they need a UK legal entity.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=("cryptoasset-firm",),
        topics=("perimeter", "authorisation"),
        source_note='Title, chapters 1-9 and the md notes (glossary of UK legal entity; legislation table).',
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(declared_lists=("s2.u1:i.",))
