"""jmlsg-part-1: one document of the registry (see documents/__init__.py)."""

from common.guidance_tags import GuidanceTags
from sources.jmlsg import scheme_part_1
from sources.jmlsg.documents._model import GuidanceDocument, LANDING

DOCUMENT = GuidanceDocument(
    slug="jmlsg-part-1",
    reference="JMLSG Part I",
    part="I",
    title="Prevention of money laundering/combating terrorist financing: Guidance for the UK financial sector, Part I",
    pdf_url="https://www.jmlsg.org.uk/wp-content/uploads/2026/10/JMLSG-Guidance-Part-I_Oct-2026.pdf",
    landing_url=LANDING,
    version="Oct-2026",
    layout=scheme_part_1.LAYOUT,
    scheme=scheme_part_1.SCHEME,
    numbered_paragraphs=873,  # 21 unnumbered units are not counted; chapter 5 alone has 6 three-level scopes
    published="2026-10-01",
    not_modelled=(
        "cover and contents (pp 1-6)",
        "Glossary of terms (pp 202-207)",
        "Appendix I and Appendix II (pp 208-216)",
    ),
    tags=GuidanceTags(
        about="The main JMLSG guide to UK anti-money laundering and counter-terrorist financing rules for all financial sector firms: senior management (SMF) duties, controls, MLRO, risk assessment, customer due diligence, suspicious activity reporting and data protection.",
        instruments=("uk-mlrs-2017", "uk-poca-2002", "uk-saml-2018", "uk-ctact-2008", "fca-sysc"),
        firm_types=("all-regulated-firms",),
        topics=("aml", "governance", "smcr", "sanctions", "reporting", "outsourcing", "customer-due-diligence", "data-protection"),
        source_note="Title page and full contents list (chapters 1-8, glossary, Appendices I-II): Senior Manager Regime (1.33), outsourcing (2.16), CDD, financial sanctions (5.3.54), SARs and data protection (ch.6).",
    ),
)
