"""fca-ps19-22: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps19_22
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps19-22",
    reference="PS19/22",
    title="PS19/22: Guidance on Cryptoassets: Feedback and Final Guidance to CP19/3",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps19-22.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps19-22-guidance-cryptoassets",
    # the PDF prints "July 2019" only (the landing page's "First published: 23/01/2019" is the consultation's date)
    published="2019-07-01",
    status="published",
    status_as_of="2026-12-23",
    version="July 2019",
    numbered_paragraphs=189,
    layout=scheme_ps19_22.LAYOUT,
    scheme=scheme_ps19_22.SCHEME,
    # the guidance is Appendix 1 (the perimeter guidance) and Appendix 2 (its Q&A), after the policy statement's own four
    # chapters
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 List of non-confidential respondents (pp 24-26)",
        "Annex 2 Abbreviations used in this paper (pp 27-28)",
        "the imprint (p55)",
    ),
    # the PDF's outline holds Word's hidden bookmark names ("_Hlk8627907") besides its chapters, so the sections are
    # declared: the chapters and appendices as the contents page (p2) prints them, and their printed sub-headings, which
    # keep the check able to tell a dropped or renamed chapter from the repeated sub-headings of the appendices
    declared_sections=(
        '1 Summary',
        'Who this affects',
        'The wider context of this policy statement',
        'How it links to our objectives',
        'What we are changing',
        'Outcome we are seeking',
        'Measuring success',
        'Summary of feedback and our response',
        'Equality and diversity considerations',
        'Implications for EU Withdrawal',
        'Next steps',
        '2 Unregulated tokens',
        'Exchange tokens',
        'Exchange tokens to facilitate regulated payments',
        'Utility tokens',
        '3 Regulated tokens',
        'Security tokens',
        'E-money tokens',
        '4 Market observations',
        'Tokens and business models',
        'Activities and participants',
        'Appendix 1 Perimeter Guidance',
        'Overview of the regulatory perimeter',
        'Application of this Guidance',
        'Do I need to be authorised by the FCA?',
        'Financial promotions and cryptoassets',
        'What are unregulated tokens',
        'Can cryptoassets be used to facilitate regulated payments services',
        'What are regulated tokens?',
        'What does all of this mean for my firm?',
        'Do I need to publish a prospectus?',
        'Appendix 2 Q&A',
        'Introduction',
        'Regulated tokens',
        'Unregulated tokens',
        'General questions',
    ),
    tags=GuidanceTags(
        about='FCA final guidance on which cryptoassets fall inside or outside the regulatory perimeter (and so need authorisation), for firms and market participants issuing, trading or advising on cryptoassets.',
        instruments=("uk-fsma-2000", "uk-psrs-2017", "uk-emrs-2011", "eu-mifid2"),
        firm_types=("cryptoasset-firm",),
        topics=("perimeter", "authorisation", "crypto-asset-services"),
        source_note='Contents list, ch 1 Summary ("Who this affects") and Appendix 1 Perimeter Guidance.',
    ),
)

# not a closing paragraph: a wrapped line of a bullet (p44, "Shares in ... open-ended investment companies are treated /
# differently from shares in other companies") that happens to sit at the paragraph's indent
UNSPLIT_CLOSING = [(44, "differently from shares in other")]

# the "Search" button above the running head is a form field: poppler reads it (and it is removed with the head), pypdf does not
FURNITURE_NOT_IN_PYPDF = ("Search",)

# the PDF stores the "fi" / "ff" ligatures of four words apart (p30 "specified", "firm"; p49 "different", "fiat"), with no
# text mapped to them; the layout restores them (`unmapped_words`) and pypdf cannot read them. Exactly these letters, per page.
RESTORED_LETTERS = {30: "fifi", 49: "fffi"}
