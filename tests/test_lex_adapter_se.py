"""Swedish adapter — real cached output under output/se/."""

import pytest

from common.paths import OUTPUT_DIR
from gateway.adapters import se

AML_ACT = "2017:630"
FFFS = "fffs/2017:2"


def _require(slug):
    if not (OUTPUT_DIR / "se" / f"{slug}.json").exists():
        pytest.skip(f"output/se/{slug}.json not found — run sources.se.ingest")


def test_cannot_define():
    """lagen.nu does not mark up defined terms, so claiming a glossary would
    mean inventing one — the verb is omitted rather than answered emptily."""
    assert "define" not in se.CAPABILITIES
    assert not hasattr(se, "definitions")


def test_resolve_maps_a_statute_reference_to_its_document_id():
    assert se.resolve("Lag (2017:630) om åtgärder mot penningtvätt")[0] == AML_ACT


def test_resolve_carries_a_pinpoint_when_the_reference_has_one():
    document_id, provision_label = se.resolve("1 kap. 1 § lag (2017:630)")
    assert (document_id, provision_label) == (AML_ACT, "1 kap. 1 §")


def test_provisions_are_labelled_with_swedish_citations():
    _require("sfs-2017-630")
    labels = [p["label"] for p in se.provisions(AML_ACT)]
    assert "1 kap. 1 §" in labels
    assert any(label.endswith("andra stycket") for label in labels)


def test_a_provision_is_addressable_at_both_citation_levels():
    """'1 kap. 2 §' is the whole provision; '... andra stycket' one part of
    it. A caller may hold either form."""
    _require("sfs-2017-630")
    labels = {p["label"] for p in se.provisions(AML_ACT)}
    assert "1 kap. 2 §" in labels
    assert "1 kap. 2 § andra stycket" in labels


def test_pending_amendment_twins_both_surface_with_their_dates():
    """The single most dangerous thing this source could do is answer "what
    does 1 kap. 2 § say" with one of two versions and no date."""
    _require("sfs-2017-630")
    twins = [p for p in se.provisions(AML_ACT) if p["label"] == "1 kap. 2 §"]
    assert len(twins) == 2
    assert {t.get("ceases") for t in twins} == {"2026-11-20", None}
    assert {t.get("in_force_from") for t in twins} == {"2026-11-20", None}


def test_unknown_document_returns_none_rather_than_raising():
    assert se.document("1999:99999") is None
    assert se.provisions("1999:99999") is None


def test_documents_round_trips_both_series():
    _require("sfs-2017-630")
    _require("fffs-2017-2")
    ids = se.documents()
    assert AML_ACT in ids
    assert FFFS in ids


def test_annex_content_reaches_the_flat_provision_list():
    """The gateway's flat list is what `get`/`search`/`validate` read. FFFS
    form-annex text used to exist in the document tree and nowhere in the flat
    list, so ~1M characters of regulator text were unqueryable."""
    _require("fffs-2023-12")
    provisions = se.provisions("fffs/2023:12")
    text = " ".join(p["text"] for p in provisions)
    assert "organisationsnummer" in text
    labels = {p["label"] for p in provisions}
    assert any("Ansökan" in label for label in labels), "form headings must be citable"


def test_no_duplicate_provision_ids():
    """Form annexes repeat their headings — FFFS 2023:12 carries four
    applications, each with its own "1 Allmänt" — so ids cannot be derived
    from heading text alone."""
    _require("fffs-2023-12")
    ids = [p["id"] for p in se.provisions("fffs/2023:12")]
    assert len(ids) == len(set(ids))


def test_explicit_provision_letter_is_case_folded_like_a_reference():
    from gateway.adapters import se
    assert se.normalise_provision("3 kap. 8 A §") == se.resolve("3 kap. 8 A § lagen (2017:630)")[1] == "3 kap. 8 a §"
    assert se.normalise_provision("K3P8a") == "K3P8a"
    from gateway import verbs
    assert verbs._spell(se, "3 kap. 8 A §") == "3 kap. 8 a §" and verbs._spell(se, None) is None


def test_provision_without_the_dot_after_kap_matches_the_cited_form():
    """#109: "3 kap 1 §" (no dot) was not_found through the name path."""
    from gateway.adapters import se
    assert se.normalise_provision("3 kap 1 §") == "3 kap. 1 §"
    assert se.normalise_provision("3 KAP 8 A §") == "3 kap. 8 a §"
    assert se.normalise_provision("3 kap. 1 §") == "3 kap. 1 §"
