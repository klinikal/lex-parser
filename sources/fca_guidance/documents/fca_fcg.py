"""fca-fcg: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fcg
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fcg",
    reference="FCG",
    title="FCG Financial Crime Guide: A firm’s guide to countering financial crime risks",
    doc_type="guide",
    pdf_url="https://api-handbook.fca.org.uk/files/sourcebook/FCG.pdf",
    landing_url="https://www.handbook.fca.org.uk/handbook/FCG",
    published="2026-05-01",  # the PDF is stamped "May 2026"; no day is printed
    status="in_force",
    status_as_of="2026-11-21",
    version="Handbook print, May 2026",
    numbered_paragraphs=141,
    layout=scheme_fcg.LAYOUT,
    scheme=scheme_fcg.SCHEME,
    not_modelled=(
        "cover (p1) and contents (pp 2-3)",
        "Annex 1 Common terms (pp 138-159): a two-column Term | Meaning table",
    ),
    tags=GuidanceTags(
        about="The FCA's Financial Crime Guide: good and poor practice on money laundering, sanctions, fraud, insider dealing and market manipulation, data security and other financial crime, for all regulated firms.",
        instruments=("uk-mlrs-2017", "uk-poca-2002", "uk-saml-2018"),
        firm_types=("all-regulated-firms",),
        topics=("aml", "sanctions", "fraud", "governance", "market-abuse", "data-protection"),
        source_note='Status and scope text at the start of the Guide (applies to firms with financial crime systems and controls duties) and its chapter headings.',
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(line_prefix=("FCG",), numeral_then_bullet=True,
               declared_lists=("p4.1.1:1.", "p5.2.2:2.", "p3.2.7:(a)"))
