"""Guidance tags (issue #90): every declared tag is in the vocabulary, a tagged document says where it read them from."""

from common import guidance_tags as gt


def test_every_declared_tag_is_in_the_vocabulary_and_has_a_source_note():
    bad = [(pub, doc.reference, p) for pub, docs in gt.registries().items() for doc in docs.values() for p in gt.problems(doc.tags)]
    assert not bad, bad


def test_vocabulary_instruments_name_their_document_and_ids_are_plain():
    for facet, entries in gt.vocabulary().items():
        assert all(k == k.lower() and " " not in k for k in entries), facet
    assert all("name" in v and "document_id" in v for v in gt.vocabulary()["instruments"].values())


def test_every_guidance_document_is_tagged():
    assert gt.untagged() == []


def test_problems_names_what_is_wrong():
    assert gt.problems(gt.GuidanceTags(topics=("not-a-topic",), source_note="x", about="x")) == ["topics: 'not-a-topic' is not in the vocabulary"]
    assert gt.problems(gt.GuidanceTags(topics=("aml",))) == ["tagged without a source_note", "tagged without an about line"]
