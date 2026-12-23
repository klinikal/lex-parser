"""Topic groups (common/guidance_relations.py): the file is sound, and the export key appears only where a group applies."""

import json

from common import guidance_relations as rel


def test_groups_file_has_no_problems():
    assert rel.problems() == []


def test_member_lists_the_others_newest_first_and_non_member_omits_the_key():
    block = rel.document_keys("fca-ps26-2")["related"][0]
    assert block["group"] and block["about"]
    assert {p["document"] for p in block["papers"]} == {"fca-fg26-3", "fca-fg26-4"}
    assert [p["date"] for p in block["papers"]] == sorted((p["date"] for p in block["papers"]), reverse=True)
    assert rel.document_keys("jmlsg-part-3") == {}


def test_a_bad_group_fails(monkeypatch):
    data = json.loads(json.dumps(rel._file()))
    data["groups"] += [{"id": "x", "name": "x", "about": "x", "members": ["fca-ps26-2", "no-such-paper"]},
                       {"id": "y", "name": "y", "about": "y", "members": ["fca-ps26-2"]}]
    monkeypatch.setattr(rel, "_file", lambda: data)
    found = " ".join(rel.problems())
    assert "unknown paper 'no-such-paper'" in found and "group y: needs two" in found
