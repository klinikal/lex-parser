"""fca-payments-approach: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme as scheme_payments_approach
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-payments-approach",
    reference="Payment Services and Electronic Money – Our Approach",
    # registered as `fca-fg17-6` until 2026-12-24; the PDF prints no FCA paper number (FG17/6 is a different paper, not held)
    former_slugs=("fca-fg17-6",),
    title="Payment Services and Electronic Money – Our Approach: The FCA’s role under the Payment "
          "Services Regulations 2017 and the Electronic Money Regulations 2011",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/payment-services-electronic-money-approach.pdf",
    # the Approach Document has no publication page of its own; this is the FCA page that hosts it
    # (it links the PDF; read 2026-11-21)
    landing_url="https://www.fca.org.uk/firms/payment-services-regulations-e-money-regulations",
    published="2026-05-01",  # the PDF says "May 2026 (version 8)"; no day is printed
    status="in_force",
    status_as_of="2026-11-21",
    version="May 2026 (version 8)",
    numbered_paragraphs=1452,  # read off the PDF: poppler -layout lists the same 1,452 numbers
    layout=scheme_payments_approach.LAYOUT,
    scheme=scheme_payments_approach.SCHEME,
    supersedes=("Approach Document version 7 (March 2026)",),
    not_modelled=(
        "cover, version control and contents (pp 1-2)",
        "Annexes 1-5 (pp 278-285): links, contacts, sample statements, merchant acquiring, payment process",
        "Glossary of Terms and Abbreviations and Acronyms (pp 286-291)",
        "the diagram on p31 (close links; its labels are left out of the text) and Figures 1-4 (pp 164-167): the drawings of "
        "the diagrams are not reproduced and each is described in a `figures` entry; Figure 1 is a vector flow chart whose "
        "labels are outlined paths, so only its title is text",
    ),
    tags=GuidanceTags(
        about="The FCA's guide to how it applies the PSRs 2017 and EMRs 2011 to payment and e-money firms: "
              "authorisation, safeguarding, conduct, complaints and reporting.",
        instruments=("uk-psrs-2017", "uk-emrs-2011"),
        firm_types=("payment-institution", "e-money-institution"),
        topics=("authorisation", "safeguarding", "conduct-of-business", "complaints", "prudential", "ict-risk", "aml", "reporting"),
        source_note="Title and Introduction (the PSRs 2017 and EMRs 2011 regime); scope chapter (Parts I and II name the "
                    "PIs and EMIs covered); topics from the chapter headings (authorisation, conduct of business, capital, "
                    "safeguarding, complaints, operational and security risks, financial crime, authentication).",
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
APPROACH_LISTS = ("p6.18:1.", "p6.18:7.", "s-271.u18:(a)", "s-271.u18:(e)", "s-272.u19:(a)", "s-273.u20:(a)", "p8.144:(1)", "p17.111:Q1:")
LANDING = dict(declared_lists=APPROACH_LISTS)
