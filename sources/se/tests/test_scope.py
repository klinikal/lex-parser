"""What gets converted, and why the whole mirror does not.

The scope exists to keep gateway search fast: the index is rebuilt in memory
on every call, so the corpus size is paid per query, not once. Measured on
this machine — 262 documents / ~41k provisions: 0.31s. The full mirror /
~1.04M provisions: 13-15s. These tests guard the decision, not the numbers.
"""

import json

import pytest

from common.paths import OUTPUT_DIR
from sources.se.scope import SEED_STATUTES, empowering_statutes, is_in_scope_agency


def test_only_fffs_is_taken_in_full():
    """The mirror carries 76 other agency codes (SKOLFS, TSFS, SOSFS...).
    Including them would cost search latency for material with no bearing on
    financial services."""
    assert is_in_scope_agency("fffs")
    assert is_in_scope_agency("FFFS"), "series comparison must be case-insensitive"
    assert not is_in_scope_agency("skolfs")
    assert not is_in_scope_agency("")
    assert not is_in_scope_agency(None)


def test_empowering_statutes_strips_the_provision_fragment():
    """`bemyndigande` pinpoints the exact empowering provision; the whole
    statute is what gets converted, so the fragment must go — otherwise every
    reference looks like a different document."""
    artifact = {"metadata": {"bemyndigande": [
        "https://lagen.nu/2007:572#K6P1S1N56",
        "https://lagen.nu/2007:572#K6P1S1N60",
        "https://lagen.nu/2004:329",
    ]}}
    assert empowering_statutes(artifact) == {"2007:572", "2004:329"}


def test_empowering_statutes_ignores_references_to_other_regulations():
    """A few FFFS cite another FFFS as their empowerment. Those belong to the
    agency pass, not the statute pass."""
    artifact = {"metadata": {"bemyndigande": ["https://lagen.nu/fffs/1992:18"]}}
    assert empowering_statutes(artifact) == set()


def test_empowering_statutes_handles_a_missing_field():
    assert empowering_statutes({}) == set()
    assert empowering_statutes({"metadata": {}}) == set()


def test_seed_covers_the_core_authorisation_regimes():
    """Derivation alone misses these: `bemyndigande` names the *förordning*
    that delegates power to FI, never the *lag* above it — and the act is what
    a person cites."""
    for document_id in ("2017:630", "2007:528", "2004:297", "2013:561", "2010:751"):
        assert document_id in SEED_STATUTES


def test_seed_entries_are_described():
    """Each entry carries an English gloss; a bare list of numbers would be
    unreviewable by anyone who does not already read Swedish statute numbers."""
    for document_id, description in SEED_STATUTES.items():
        assert ":" in document_id
        assert description and len(description) > 8


@pytest.mark.parametrize("slug", ["fffs-2017-11", "sfs-2017-630", "sfs-2024-370"])
def test_the_converted_set_is_on_disk(slug):
    path = OUTPUT_DIR / "se" / f"{slug}.json"
    if not path.exists():
        pytest.skip(f"{path} not built — run sources.se.scripts.convert")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["document"]["language"] == "sv"
    assert data["document"]["authority"]["official"] is False


def test_conversion_covers_the_whole_fffs_code():
    se_dir = OUTPUT_DIR / "se"
    if not se_dir.exists():
        pytest.skip("output/se/ not built")
    fffs = list(se_dir.glob("fffs-*.json"))
    if not fffs:
        pytest.skip("no FFFS converted yet")
    # 171 FFFS are in the mirror; all of them map (0 refused).
    assert len(fffs) == 171


def test_convert_reports_what_it_wrote():
    """regen derives its out-of-scope set from this, not from a directory
    listing: convert() writes into output/se/ without clearing it, so a
    post-run listing is a superset of what was converted and the difference is
    always empty — which silently disabled the out-of-scope refresh."""
    from sources.se.scripts.convert import convert
    report = convert(list_only=True)
    if report is None:
        pytest.skip("mirror not present")
    assert "converted" in report
    assert isinstance(report["converted"], set)
