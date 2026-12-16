"""Which Swedish documents get converted into output/se/.

The mirror holds 26,000+ documents. Converting all of them is cheap (~26s,
584 MB) but would be a bad trade: the gateway rebuilds its search index in
memory on every call — deliberately, so a search can never serve a stale
answer — and at 1,043,456 provisions that costs 13-15 SECONDS per query,
measured, against 0.06s today. Scoping is about search latency, not disk.

So the scope is the Swedish financial-services perimeter, built three ways:

1. EVERY FFFS. Finansinspektionen's whole regulatory code, 171 documents.
   No filtering — the point of this source is the regulator's rulebook.

2. EVERY STATUTE THOSE FFFS ARE MADE UNDER, derived from each regulation's
   `bemyndigande` (empowerment) field rather than curated. 72 distinct
   statutes, and self-maintaining: a new FFFS citing a new ordinance pulls
   that ordinance in automatically on the next run.

3. A SEED of framework acts (below). These are the acts a person actually
   cites, and derivation misses them: `bemyndigande` points at the
   *förordning* (ordinance) that delegates power to FI, not at the *lag*
   (act) above it. Every entry verified present in the mirror 2026-09-18.

Widening is deliberately easy — add a number to SEED_STATUTES, or pass ids
to the converter. Nothing here limits what CAN be converted; a document
outside the scope still ingests on demand via `gateway.cli ingest`.
"""

# Series to take in full. FFFS is the one in scope; the mirror carries 76
# other agency codes (SKOLFS, TSFS, SOSFS...) with no bearing on financial
# services, and including them would cost search latency for nothing.
AGENCY_SERIES = ("fffs",)

# Framework acts, verified present in the mirror. Grouped by what they govern.
SEED_STATUTES = {
    # Core authorisation regimes
    "2004:297": "Banking and Financing Business Act",
    "2007:528": "Securities Market Act",
    "1996:1006": "Certain Financial Activities Act",
    "2004:299": "Deposit-taking Business Act",
    # Funds
    "2004:46": "UCITS Act",
    "2013:561": "Alternative Investment Fund Managers Act",
    # Payments and e-money
    "2010:751": "Payment Services Act",
    "2011:755": "Electronic Money Act",
    # Insurance and pensions
    "2010:2043": "Insurance Business Act",
    "2018:1219": "Insurance Distribution Act",
    "2019:742": "Occupational Pension Companies Act",
    # Prudential
    "2014:966": "Capital Buffers Act",
    "2014:968": "Special Supervision of Credit Institutions and Investment Firms Act",
    "1995:1559": "Annual Accounts of Credit Institutions and Securities Companies Act",
    # Financial crime
    "2017:630": "Anti-Money Laundering and Terrorist Financing Act",
    "2014:307": "Act on penalties for money laundering offences",
    # Market conduct and infrastructure
    "2016:1306": "Complementary provisions to the EU Market Abuse Regulation",
    "1998:1479": "Central Securities Depositories and Financial Instruments Accounts Act",
    # Crisis management and protection
    "2015:1016": "Resolution Act",
    "1995:1571": "Deposit Guarantee Act",
    # Credit
    "2014:275": "Certain Consumer Credit Business Act",
    "2016:1024": "Mortgage Credit Business Act",  # heading ceases 2026-11-20
    # EU-regulation complements — the crypto/crowdfunding perimeter
    "2024:370": "MiCA — examination of matters under the EU crypto-assets regulation",
    "2024:1159": "Complementary provisions to the EU crypto-assets regulation",
    "2021:899": "Complementary provisions to the EU crowdfunding regulation",
    # Central bank
    "2022:1568": "Sveriges Riksbank Act",
}


def is_in_scope_agency(series):
    return (series or "").lower() in AGENCY_SERIES


def empowering_statutes(artifact):
    """Statute ids a regulation is made under, from its `bemyndigande`.

    The URIs carry a fragment pinpointing the exact empowering provision
    ("https://lagen.nu/2007:572#K6P1S1N56"); the fragment is stripped because
    the whole statute is what gets converted.
    """
    ids = set()
    for uri in (artifact.get("metadata") or {}).get("bemyndigande") or []:
        document_id = uri.replace("https://lagen.nu/", "").split("#")[0]
        # Skip references to other agency regulations — only statutes here.
        if "/" not in document_id and ":" in document_id:
            ids.add(document_id)
    return ids
