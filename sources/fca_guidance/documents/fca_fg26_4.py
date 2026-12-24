"""fca-fg26-4: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_4
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-4",
    reference="FG26/4",
    title="FG26/4: Material Third Party Reporting",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-4.pdf",
    # FG26/4 has no publication page of its own; the PS26/2 page hosts and links the PDF (read 2026-11-22),
    # so it is the landing page, as for the Approach Document
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps26-2-operational-incident-third-party-reporting",
    # the version control table (p2): "18 March 2026 First published", "11 December 2026 Updated to reflect changes to
    # select taxonomies"
    published="2026-03-18",
    published_precision="day",
    updated="2026-12-11",
    applies_from="2027-03-18",
    applies_note="The material third party reporting rules that this guidance supports come into force on 18 March 2027 "
                 "(PS26/2 1.15). Not yet applicable.",
    status="published",
    status_as_of="2026-12-23",
    version="March 2026, updated 11 December 2026",
    numbered_paragraphs=63,
    layout=scheme_fg26_4.LAYOUT,
    scheme=scheme_fg26_4.SCHEME,
    not_modelled=(
        "cover (p1), contents and version control table (p2)",
    ),
    tags=GuidanceTags(
        about='FCA guidance on reporting material third-party arrangements, with the notification and register templates.',
        instruments=("uk-fsma-2000", "uk-psrs-2017", "uk-emrs-2011"),
        firm_types=("all-regulated-firms", "payment-institution", "e-money-institution"),
        topics=("incident-reporting", "outsourcing", "operational-resilience", "reporting"),
        source_note='Title, contents and the md notes (chapters 1-7, notification and register templates); read with PS26/2 1.15-1.16 for scope.',
    ),
)

# Options for the advisory landing check (tests/test_landing.py): what the printing needs declared.
# the field ids of the notification template tables (s-23: "1.01" ...) and the (a)-(h) limbs of 3.4, 3.5,
# 3.13, 3.16 are text inside their unit
LANDING = dict(declared_lists=("s-23.u1:1.01", "s-23.u1:2.01", "s-23.u1:3.01", "s-23.u1:4.01", "s-23.u1:5.01",
                             "p3.4:(a)", "p3.5:(a)", "p3.13:(a)", "p3.16:(a)"),
               # three field ids of the template tables that read as the next paragraph number ("1.05" after 1.4): row ids
               declared_interior=("1.05", "2.08", "4.09"),
               # the template tables (pp 16-37), read cell by cell, hold the unit that starts in them (s-23.u1)
               tables=(("ID", "reintegration."),))
