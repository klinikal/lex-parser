"""esma35-24871704-2922: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_2922
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-24871704-2922",
    reference="ESMA35-24871704-2922",
    title="Guidelines for the criteria on the assessment of knowledge and competence under MiCA",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2026-01/"
        "ESMA35-24871704-2922_Guidelines_for_the_criteria_on_the_assessment_of_knowledge_and_competence_under_MiCA.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-criteria-assessment-knowledge-and-competence-under-markets-crypto-assets",
    published="2026-01-28",  # cover date
    # ASSUMPTION: para 3, "from 6 months from the date of their publication ... in all EU official languages";
    # the date of the translations is unknown. Verify before ship.
    applies_from="2026-07-28",
    # ASSUMPTION: reporting paragraphs, two months from publication in all languages.
    compliance_deadline="2026-03-28",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 28 January 2026",
    supersedes=(),
    dates_basis=(
        "inferred: para 3 (6 months) and the reporting paragraphs (two months) run from publication in all EU "
        "official languages; the PDF is dated 28 January 2026 and the date of the translations has not been "
        "confirmed, so both dates assume the same day. Corroboration, not proof: ESMA's compliance table "
        "ESMA35-24871704-3058 (https://www.esma.europa.eu/document/compliance-table-guidelines-criteria-"
        "assessment-knowledge-and-competence-under-mica, dated 7 July 2026) records the competent authorities' "
        "compliance with these guidelines, so they are in force by then"
    ),
    numbered_paragraphs=41,
    layout=scheme_2922.LAYOUT,
    scheme=scheme_2922.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on assessing the knowledge and competence of staff giving crypto-asset advice or information under MiCA; for CASPs and regulators.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('governance', 'crypto-asset-services'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
