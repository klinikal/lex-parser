"""FCA Handbook sourcebook codes: which letters-then-digits references are FCA citations.

The fca adapter claims a reference only when its code is in SOURCEBOOKS, so
`PSD2` or `FSMA 2000` fall through to the EU and UK adapters. With an
explicit source="fca" any code still resolves (a new sourcebook is never
unreachable).

Cross-checked against Lex-Ray's 234 entries (only GLOSSARY and Technical
Standards excluded; CASSSCH/CASSTP added for the cached CASS directories).

Generated 2026-12-20 from the list of Handbook sourcebooks Lex-Ray holds
(62 sourcebooks, the Glossary excluded), NOT from the FCA API tree: the
API key available at generation returned 401. CASSSCH and CASSTP are
the cached CASS schedule / transitional-provision directories under
output/fca/.

To refresh: with FCA_HANDBOOK_API_TOKEN set, run
    python -c "from sources.fca.tree import fetch_tree, _walk; print(sorted({n['contains'].replace('-','') for n in _walk(fetch_tree()['tree'], 'sourcebook', lambda n: True) if n.get('contains','').replace('-','').isalpha()}))"
and replace the set below (this command is untested here: no API key) (keep CASSSCH and CASSTP). Hyphenated codes such as
IPRU-INV are cited without the hyphen here (IPRUINV).
"""

SOURCEBOOKS = frozenset(
    """
    APER ATCS BCOBS BENCH BFSAG CASS CASSSCH CASSTP CMCOB COBS COCON COLL COLLG COMP COND CONC CONRED
    CREDS CTPS DEPP DISC DISP DTR EMIRR EMPS ENFG ESG FCG FCTR FEES FIT FPCOB FUND GEN GENPRU ICOBS INSPRU
    IPRUFSOC IPRUINS IPRUINV M2G MAR MCOB MIFIDPRU MIPRU OMPS PDCOB PERG PRIN PRM PROD PROF RCB REC RFCCBS
    SECN SERV SSR SUP SYSC TC UKLR UNFCOG WDPG
    """.split()
)


def is_sourcebook(code: str) -> bool:
    return code.upper() in SOURCEBOOKS
