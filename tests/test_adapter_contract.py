"""The adapter protocol, checked once over every registered adapter.

Per-adapter files keep only what is specific to that source. Cases that
need cached output parametrize over `documents()`, so they cover every
cached document and skip when an adapter has nothing cached.
"""

import pytest

from gateway.registry import ADAPTERS

# Reference -> the one source that owns it. Detection depends on every other
# adapter declining it (Swedish `year:number` must never be claimed by eu/uk/fca).
OWNED_REFS = {
    "Regulation (EU) 2023/1114": "eu",
    "uksi/2017/752": "uk",
    "COBS 4.12A.1": "fca",
    "FFFS 2017:2": "se",
    "C2006A00169": "au",
    "S.I. No. 6 of 2018": "ie",
    "Lag (2017:630) om åtgärder mot penningtvätt": "se",
    "Wft 3:17a": "nl",
    "BWBR0020368": "nl",
    "SOR/2002-184": "ca",
}
FOREIGN_CASES = [
    (name, ref) for name in ADAPTERS for ref, owner in OWNED_REFS.items() if owner != name
]
DOCUMENT_CASES = [
    (name, doc_id) for name, adapter in ADAPTERS.items() for doc_id in adapter.documents()
]


@pytest.mark.parametrize("name", ADAPTERS)
def test_name_and_capabilities(name):
    adapter = ADAPTERS[name]
    assert adapter.NAME == name
    assert isinstance(adapter.CAPABILITIES, frozenset)
    assert {"get", "search", "validate", "ingest"} <= adapter.CAPABILITIES or name == "guidance"
    # A source answers `define` only if it can actually produce definitions.
    assert ("define" in adapter.CAPABILITIES) == hasattr(adapter, "definitions")


# Which sources answer `define`, declared here: the check above is symmetric, so a source that lost both `define` and
# `definitions()` would pass it. FCA has no Glossary endpoint built, Sweden's statutes mark up no terms, guidance has none.
DEFINES = {"eu", "uk", "ca", "au", "ie", "fca"}


@pytest.mark.parametrize("name", ADAPTERS)
def test_only_the_sources_with_a_glossary_answer_define(name):
    assert ("define" in ADAPTERS[name].CAPABILITIES) == (name in DEFINES)


@pytest.mark.parametrize("name", ADAPTERS)
def test_unknown_document_returns_none(name):
    assert ADAPTERS[name].provisions("zz9999") is None


@pytest.mark.parametrize("name,ref", FOREIGN_CASES)
def test_foreign_reference_resolves_to_none(name, ref):
    assert ADAPTERS[name].resolve(ref) is None


@pytest.mark.parametrize("name,doc_id", DOCUMENT_CASES)
def test_every_provision_has_a_label_and_ids_are_unique(name, doc_id):
    units = ADAPTERS[name].provisions(doc_id)
    assert units, f"{name}:{doc_id} listed but served nothing"
    blank = [u["id"] for u in units if not u["label"]]
    assert not blank, f"blank label on {blank[:5]}"
    ids = [u["id"] for u in units]
    assert len(ids) == len(set(ids)), f"duplicate ids in {name}:{doc_id}"



def test_every_source_declares_its_jurisdiction():
    from gateway.schema import GUIDANCE_JURISDICTIONS, JURISDICTIONS, response
    from gateway.adapters.guidance import PUBLISHERS

    assert set(ADAPTERS) - {"guidance"} <= set(JURISDICTIONS)
    assert set(PUBLISHERS) <= set(GUIDANCE_JURISDICTIONS)
    units = response("ok", provisions=[{"source": "ie"}, {"source": "guidance", "issuer": "EBA"}])["provisions"]
    assert [u["jurisdiction"] for u in units] == ["Ireland", "European Union"]


EXPECTED_GUIDANCE_JURISDICTION = {
    "EBA": "European Union",
    "ESMA": "European Union",
    "FCA": "United Kingdom",
    "JMLSG": "United Kingdom",
    "FCA_WEB": "United Kingdom",
}


def test_guidance_jurisdiction_follows_the_issuer_as_served():
    """The adapter serves `issuer` upper case (EBA); the lookup keys are lower case."""
    from gateway.adapters.guidance import PUBLISHERS
    from gateway.schema import response

    assert {p.upper() for p in PUBLISHERS} == set(EXPECTED_GUIDANCE_JURISDICTION)
    units = [{"source": "guidance", "issuer": i} for i in EXPECTED_GUIDANCE_JURISDICTION]
    got = {u["issuer"]: u["jurisdiction"] for u in response("ok", provisions=units)["provisions"]}
    assert got == EXPECTED_GUIDANCE_JURISDICTION


def test_every_publisher_issuer_as_served_has_a_jurisdiction():
    from gateway.adapters.guidance import PUBLISHERS
    from gateway.schema import jurisdiction_for

    missing = [p for p in PUBLISHERS if jurisdiction_for({"source": "guidance", "issuer": p.upper()}) is None]
    assert not missing, f"no jurisdiction for served issuer of {missing}"
