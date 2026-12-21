"""jmlsg-part-3: one document of the registry (see documents/__init__.py)."""

from common.guidance_tags import GuidanceTags
from sources.jmlsg import scheme_part_3
from sources.jmlsg.documents._model import GuidanceDocument, LANDING

DOCUMENT = GuidanceDocument(
    slug="jmlsg-part-3",
    reference="JMLSG Part III",
    part="III",
    title="Prevention of money laundering/combating terrorist financing: Guidance for the UK financial sector, Part III: Specialist guidance",
    # The file was downloaded by hand (2026-11-22) and its URL not recorded then. This is the URL JMLSG's own site serves it
    # at (found by search 2026-11-22; the site's edge returns 403 to scripted requests, so the download was not repeated):
    # its file name is the one the repo owner's download carries.
    pdf_url="https://www.jmlsg.org.uk/wp-content/uploads/2020/06/JMLSG-Guidance_Part-III_June-2020.pdf",
    landing_url=LANDING,
    version="June 2020",
    layout=scheme_part_3.LAYOUT,
    scheme=scheme_part_3.SCHEME,
    numbered_paragraphs=212,  # sections 1, 3, 4 and 5; the contents page lists no paragraph ranges
    published="2020-06-01",
    manual_download="downloaded manually by the repo owner, 2026-11-22, as JMLSG-Guidance_Part-III_June-2020.pdf; "
                    "the site blocks automated fetch; its URL was not recorded then, and pdf_url is the one found afterwards by search",
    hmt_statements=(
        ("This material is issued by JMLSG to assist firms", "formally approved by HM Treasury."),
        ("Section 3 of the the guidance in this Part", "in this Part, and in Parts I and II."),
        ("*This section does not carry HM Treasury Ministerial approval", "*This section does not carry HM Treasury Ministerial approval"),
        ("This material is issued to assist firms by setting out how they might", "reflects their input."),
    ),
    hmt_excludes=("Section 3: Equivalent markets",),
    under_review="The current-guidance page lists Part III as 'under review' (checked 2026-11-21): in force until JMLSG "
                 "publishes the update, which will replace it",
    not_modelled=("cover (p 1)",),
    tags=GuidanceTags(
        about="Specialist JMLSG guidance on wire transfer information, financial sanctions compliance and CT Act directions, for firms making or receiving payments.",
        instruments=("uk-mlrs-2017", "eu-tfr-2015", "uk-ctact-2008", "uk-saml-2018"),
        firm_types=("all-regulated-firms", "bank", "payment-institution"),
        topics=("aml", "sanctions", "travel-rule", "reporting"),
        source_note="Cover note, contents and section 1 (wire transfers, PSPs), section 4 (UK financial sanctions incl. freezing and reporting) and section 5 (CT Act Sch 7 directions).",
    ),
)
