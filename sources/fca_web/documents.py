"""The FCA web pages this repo knows how to ingest. One entry per page: nothing about its layout, only what it is."""

import re
from dataclasses import dataclass

from common.guidance_tags import GuidanceTags
from common.narrative import NumberingScheme
from sources.fca_guidance.documents._model import LICENCE  # noqa: F401  (the gateway reads it from here)

SITE = "https://www.fca.org.uk/"
_EMI_PI = ("payment-institution", "e-money-institution")


@dataclass(frozen=True)
class WebDocument:
    slug: str
    reference: str
    doc_type: str  # "good_and_poor_practice" | "multi_firm_review" | "web_guidance" | "statement"
    path: str
    tags: GuidanceTags
    scheme: NumberingScheme = NumberingScheme(noun="paragraph", headings=())

    @property
    def url(self) -> str:
        return SITE + self.path


class UnresolvableReference(ValueError):
    pass


def _doc(slug, reference, doc_type, path, about, firms, topics, instruments=()):
    return WebDocument(f"fca-web-{slug}", reference, doc_type, path, GuidanceTags(
        about=about, instruments=instruments, firm_types=firms, topics=topics,
        source_note="The page's opening and 'who this applies to' text."))


_GPP, _MFR = "publications/good-and-poor-practice/", "publications/multi-firm-reviews/"
_ALL = ("all-regulated-firms",)
_PAGES = (
    _doc("wind-down-emi-pi", "FCA review: risk management and wind-down planning at e-money and payments firms", "multi_firm_review",
         _MFR + "risk-management-wind-down-planning-emoney-payments-firms",
         "FCA findings on risk management, liquidity risk and wind-down plans at 14 e-money and payments firms.",
         _EMI_PI, ("prudential", "governance"), ("uk-psrs-2017", "uk-emrs-2011")),
    _doc("sanctions-2026", "FCA good and poor practice: sanctions systems and controls (2026)", "good_and_poor_practice",
         _GPP + "sanctions-systems-and-controls-our-firms-our-findings",
         "FCA findings on firms' sanctions controls: governance, risk assessment, screening, alerts, asset freezes, reporting.",
         _ALL, ("sanctions", "governance"), ("uk-saml-2018",)),
    _doc("sanctions-2023", "FCA good and poor practice: sanctions systems and controls after Russia's invasion of Ukraine (2023)",
         "good_and_poor_practice", _GPP + "sanctions-systems-and-controls-firms-response-increased-sanctions-due-russias-invasion-ukraine",
         "Earlier FCA findings on firms' sanctions controls after the 2022 Russia sanctions.", _ALL, ("sanctions",), ("uk-saml-2018",)),
    _doc("aml-risk-assessment", "FCA good and poor practice: risk assessment processes and controls", "good_and_poor_practice",
         _GPP + "risk-assessment-processes-and-controls-firms-our-findings",
         "FCA findings on business-wide and customer money laundering risk assessments.", _ALL, ("aml", "governance"), ("uk-mlrs-2017",)),
    _doc("cdd", "FCA good and poor practice: customer due diligence processes and controls", "good_and_poor_practice",
         _GPP + "firms-customer-due-diligence-processes-and-controls-our-findings",
         "FCA findings on standard and enhanced customer due diligence; applies to all firms doing it.",
         _ALL, ("aml", "customer-due-diligence"), ("uk-mlrs-2017",)),
    _doc("money-mules-2026", "FCA review: money mule activity and cashing out", "multi_firm_review",
         _MFR + "money-mules-activity-cashing-out-findings",
         "FCA findings and survey data on money mule accounts and how the money is taken out.", _EMI_PI + ("bank",), ("fraud", "aml")),
    _doc("money-mules-2023", "FCA review: detecting and preventing money mules", "multi_firm_review",
         _MFR + "proceeds-fraud-detecting-preventing-money-mules",
         "Earlier FCA findings on how payment providers detect and prevent money mule accounts.", _EMI_PI + ("bank",), ("fraud", "aml")),
    _doc("app-fraud-controls", "FCA review: anti-fraud controls and complaint handling (APP fraud)", "multi_firm_review",
         _MFR + "anti-fraud-controls-complaint-handling-firms-focus-app-fraud",
         "FCA findings on firms' authorised push payment fraud controls and how victims' complaints are handled.",
         _EMI_PI + ("bank",), ("fraud", "complaints", "consumer-duty")),
    _doc("payments-vulnerability", "FCA good and poor practice: payments firms and consumers in vulnerable circumstances",
         "good_and_poor_practice", _GPP + "payments-firms-delivering-good-outcomes-vulnerable-consumers",
         "FCA findings on how payments firms serve customers in vulnerable circumstances.", _EMI_PI, ("consumer-duty",)),
    _doc("payments-consumer-duty", "FCA review: payments Consumer Duty", "multi_firm_review", _MFR + "payments-consumer-duty",
         "FCA findings on how payments firms put the Consumer Duty into practice.", _EMI_PI, ("consumer-duty",)),
    _doc("payment-pricing", "FCA good and poor practice: international payment pricing transparency", "good_and_poor_practice",
         _GPP + "consumer-duty-international-payment-pricing-transparency-good-poor-practice",
         "How to show fees and exchange rates for international payments, with worked examples.",
         _EMI_PI + ("bank",), ("consumer-duty", "conduct-of-business")),
    _doc("op-resilience-2026-11", "FCA good and poor practice: demonstrating operational resilience in practice", "good_and_poor_practice",
         _GPP + "operational-resilience-demonstrating-resilience-practice",
         "FCA findings from the second year of firms' operational resilience self-assessments.",
         _EMI_PI + ("bank",), ("operational-resilience",), ("fca-sysc",)),
    _doc("op-resilience-2026-03", "FCA good and poor practice: operational resilience one year on", "good_and_poor_practice",
         _GPP + "operational-resilience-insights-observations-one-year",
         "FCA findings one year after the operational resilience rules applied in full.",
         _EMI_PI + ("bank",), ("operational-resilience",), ("fca-sysc",)),
    _doc("crypto-promotions-back-end", "FCA good and poor practice: 'back end' cryptoasset financial promotion rules", "good_and_poor_practice",
         _GPP + "assessing-compliance-back-end-cryptoasset-financial-promotions-rules",
         "FCA findings on cooling-off, client categorisation, appropriateness and records under the crypto promotion rules.",
         ("cryptoasset-firm",), ("conduct-of-business", "crypto-asset-services"), ("uk-fsma-2000",)),
    _doc("crypto-ramps", "FCA web guidance: cryptoasset financial promotions and on/off ramp services", "web_guidance",
         "firms/cryptoasset-financial-promotions-and-fiat-crypto-ramp-services",
         "Risks for payment, e-money and registered crypto firms that serve unregistered crypto firms.",
         _EMI_PI + ("cryptoasset-firm",), ("conduct-of-business", "aml", "crypto-asset-services"), ("uk-fsma-2000",)),
    _doc("travel-rule", "FCA statement: expectations for cryptoasset businesses on the Travel Rule", "statement",
         "news/statements/fca-sets-out-expectations-uk-cryptoasset-businesses-complying-travel-rule",
         "What the FCA expects of crypto firms sending or receiving transfers under the UK Travel Rule.",
         ("cryptoasset-firm",), ("travel-rule", "aml"), ("uk-mlrs-2017",)),
)
DOCUMENTS = {d.slug: d for d in sorted(_PAGES, key=lambda d: d.slug)}


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text).strip().casefold()


def resolve(reference: str) -> WebDocument:
    """A page by its slug, its whole reference (any case or punctuation) or its address."""
    want = _plain(reference or "")
    for doc in DOCUMENTS.values():
        if want in (_plain(doc.slug), _plain(doc.reference), _plain(doc.url)):
            return doc
    raise UnresolvableReference(f"{reference!r} is not an FCA web page this source can ingest")
