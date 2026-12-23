"""The mapping-level invariant: source tree in, served units out.

Text can be present in lagen.nu's tree and absent from what the gateway
served, with every count reconciling. This is the check that catches it, and — as sources/se/tests/test_verify_pdf.py
insists for the PDF check — it has to be shown catching a loss, because a
checker that reports nothing is indistinguishable from one that does nothing.
"""

from sources.se.invariants import check_se_document
from gateway.adapters import se as se_adapter
from sources.se.export import to_json

ARTIFACT = {
    "structure": [
        {"type": "ingress", "children": [{"type": "stycke", "text": ["Finansinspektionen föreskriver följande."]}]},
        {"type": "rubrik", "text": ["Tillämpningsområde"]},
        {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
         "children": [
             {"type": "stycke", "id": "P1S1", "text": ["Dessa föreskrifter gäller ", {"predicate": "dcterms:references", "text": "FFFS 2007:17", "uri": "x"}, "."]},
             {"type": "allmanna_rad", "id": "AR1", "text": ["Allmänna råd"],
              "children": [{"type": "stycke", "id": "AR1S1", "text": ["Bolaget bör dokumentera."]}]},
         ]},
        {"type": "rubrik", "text": ["Bilaga 1 Ansökan"]},
        {"type": "lista", "children": [{"type": "punkt", "text": ["Organisationsnummer."]}]},
        {"type": "tabell", "children": [{"type": "rad", "cells": [["Fält", "Värde"]]}]},
        {"type": "redaktionell", "text": ["Har upphävts genom FFFS 2020:1."]},
    ],
    "amendments": [{"content": [{"type": "stycke", "text": ["Dessa föreskrifter träder i kraft den 1 juli 2020."]}]}],
}


def _served(data, document_id="fffs/2020:1"):
    """Flatten an export exactly as the gateway would, without touching disk."""
    original = se_adapter.document
    se_adapter.document = lambda _id: data
    try:
        return se_adapter.provisions(document_id)
    finally:
        se_adapter.document = original


def test_a_faithful_mapping_is_proved_clean():
    data = to_json(ARTIFACT, "fffs/2020:1")
    assert check_se_document(ARTIFACT, _served(data)) == []


def test_every_kind_of_loss_is_named():
    """Drop each vessel the gateway reads from in turn; each must be reported.
    These are the three real losses (guidance inside a provision, the trailing
    form annex, a provision-less body/preamble) plus the transitional notes."""
    data = to_json(ARTIFACT, "fffs/2020:1")

    lost_guidance = dict(data, articles=data["articles"][:1])  # drop the nested allmänna råd
    assert any("Bolaget bör dokumentera" in p for p in check_se_document(ARTIFACT, _served(lost_guidance)))

    lost_annex = dict(data, annexes=[])
    problems = check_se_document(ARTIFACT, _served(lost_annex))
    assert any("Organisationsnummer" in p for p in problems)
    assert any("Fält | Värde" in p for p in problems), "a table row's cells are text too"

    lost_preamble = dict(data, preliminary="")
    assert any("föreskriver följande" in p for p in check_se_document(ARTIFACT, _served(lost_preamble)))

    lost_notes = dict(data, explanatory_notes="")
    assert any("träder i kraft" in p for p in check_se_document(ARTIFACT, _served(lost_notes)))

    # Ids, not just text (issue #19): a colliding or None-built id passes every
    # text check while making an id lookup ambiguous.
    served = _served(data)
    clashing = [dict(u, id="NoneS1") for u in served[:2]] + served[2:]
    problems = check_se_document(ARTIFACT, clashing)
    assert any("shared by 2 units" in p for p in problems)
    assert any("missing source id" in p for p in problems)


def test_a_document_serving_nothing_is_loud():
    problems = check_se_document(ARTIFACT, [])
    assert problems[0] == "document serves NO units at all"
    assert len(problems) > 1


def test_editorial_notes_are_an_explicit_named_exclusion():
    """lagen.nu's own "Har upphävts genom ..." notes are not the instrument's
    text. They are excluded by NAME in sources/se/invariants.py, never by a type
    filter inside a walker — a quiet filter is how the first loss hid."""
    data = to_json(ARTIFACT, "fffs/2020:1")
    served = _served(data)
    assert not any("Har upphävts" in u["text"] for u in served)
    assert check_se_document(ARTIFACT, served) == []


def _two_provisions_one_number(date=None):
    twin = {"type": "paragraf", "id": None, "ordinal": "1", "children": [
        {"type": "stycke", "id": None, "text": ["En annan bestämmelse."]}]}
    if date:
        twin["ikrafttrader"] = date
    return {
        "uri": "https://lagen.nu/2099:1",
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "children": [
                {"type": "stycke", "id": "P1S1", "text": ["Första bestämmelsen."]}]},
            twin,
        ],
    }


def test_the_same_label_served_twice_without_a_date_is_reported():
    """#23: a fragment served as a provision of its own shares its number."""
    artifact = _two_provisions_one_number()
    problems = check_se_document(artifact, _served(to_json(artifact, "2099:1"), "2099:1"))
    assert any("known duplicates allow" in p for p in problems)


def test_a_dated_pending_twin_may_repeat_its_label():
    artifact = _two_provisions_one_number(date="2099-01-01")
    assert check_se_document(artifact, _served(to_json(artifact, "2099:1"), "2099:1")) == []


def test_a_none_inside_a_label_or_chapter_prefixed_id_is_caught():
    """#126: "5 kap. None §" slipped past a check that only saw ids starting with None."""
    served = _served(to_json(ARTIFACT, "fffs/2099:1"))
    broken = [dict(served[0], id="5 kap. None §", label="5 kap. None §")] + served[1:]
    problems = check_se_document(ARTIFACT, broken)
    assert any("missing source id" in p for p in problems)
    assert any("label" in p and "missing source value" in p for p in problems)
