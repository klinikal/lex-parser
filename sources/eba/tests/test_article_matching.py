"""The gate pairs each served article with the source article it claims to be (forward only). A removed,
duplicated, reordered or renamed article must each fail the gate, and a removed one must be NAMED as
missing: the forward scan skips the unclaimed source articles, so another check has to catch them.
That check is the comparison of the source's marker trace with the served one (invariants.py,
"served markers differ from the source's"); these tests prove it does, on a real guideline (EBA/GL/2021/05)."""

import copy
from pathlib import Path

import pytest

from common.invariants import check_guidance_document
from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2021-05.pdf"
DOC = DOCUMENTS["eba-gl-2021-05"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


def gate(built, data):
    return check_guidance_document(built[1], data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def mutate(built, fn):
    data = copy.deepcopy(built[0])
    fn(data["articles"])
    return gate(built, data)


def test_the_unmutated_document_is_clean(built):
    assert gate(built, built[0]) == []


@pytest.mark.parametrize("index", [0, 3, 10, -1])
def test_a_removed_article_is_reported_missing_by_id(built, index):
    ids = [a["id"] for a in built[0]["articles"]]
    gone = ids[index]
    problems = mutate(built, lambda arts: arts.pop(index))
    assert any("served markers differ" in p and gone in p.split("missing")[1].split("extra")[0] for p in problems), \
        (gone, problems[:3])


def test_two_removed_articles_are_both_named(built):
    ids = [a["id"] for a in built[0]["articles"]]
    problems = mutate(built, lambda arts: [arts.pop(5), arts.pop(5)])
    text = " ".join(problems)
    assert ids[5] in text and ids[6] in text


def test_a_removed_article_between_two_claimed_ones_is_not_skipped_silently(built):
    """served [A, C] against source [A, B, C]: B is skipped by the forward scan and must still fail."""
    arts = built[0]["articles"]
    a, b, c = (arts[i]["id"] for i in (4, 5, 6))
    problems = mutate(built, lambda x: x.pop(5))
    trace = next(p for p in problems if "served markers differ" in p)
    missing = trace.split("missing")[1].split("extra")[0]
    assert b in missing and a not in missing and c not in missing


def test_a_duplicated_article_fails(built):
    problems = mutate(built, lambda arts: arts.insert(4, copy.deepcopy(arts[4])))
    assert problems


def test_two_reordered_articles_fail(built):
    def swap(arts):
        arts[4], arts[5] = arts[5], arts[4]
    assert mutate(built, swap)


def test_a_renamed_article_fails_on_id_and_on_label(built):
    def rename(arts):
        arts[6]["id"] = "s-renamed"
        arts[6]["label"] = "Renamed"
    problems = mutate(built, rename)
    assert any("does not match its position" in p for p in problems) or any("served markers differ" in p for p in problems)
    assert problems
    # a title changed to something the body does not print fails too
    def retitle(arts):
        arts[6]["title"] = arts[6]["title"] + " (altered)"
    assert mutate(built, retitle)
