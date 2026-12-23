"""App, Sch, TP and Annex citations resolve to their chapter (#119). Names and chapter ids are real Handbook ones."""

import json

import pytest

from gateway import verbs
from gateway.adapters import fca
from sources.fca import crawl
from sources.fca.citation import derive_chapter_id

CHAPTERS = {  # folder: {chapter id: ProvisionNames}
    "dispapp": {"dispapp5": ["DISP App 5.1.1", "DISP App 5.1.2", "DISP App 5.2.1"]},
    "apersch": {"apersch2": ["APER Sch 2.1", "APER Sch 2.2"]},
    "disptp": {"disptp1": ["DISP TP 1.1", "DISP TP 1.4"]},
    "mifidprutp": {"mifidprutp8": ["MIFIDPRU TP 8"]},
    "secn": {"secn11": ["SECN 11.1.1", "SECN 11 Annex 1"]},
    "feesapp": {"feesapp1": ["FEES App 1.1.1", "FEES App 1 Annex 2"]},
    "prmapp": {"prmapp2": ["PRM App 2 Annex 1.1"]},
    "insprusch": {"insprusch2": ["INSPRU Schedule 2.1"]},
    "mar": {"mar5": ["MAR 5.1.1"], "mar5a": ["MAR 5A.1.1"], "mar5a2": ["MAR 5-A.1.1", "MAR 5-A.1.2"]},
    "emps": {"emps2": ["EMPS 2.1", "EMPS Ann 1"]},
    "compintro": {"compintroa": ["COMP INTRO 1.1"]},
}
# citation -> (chapter id, provision name) as the cache spells it
RESOLVES = {
    "DISP App 5.1.1": ("dispapp5", "DISP App 5.1.1"),
    "disp app 5.1.1": ("dispapp5", "DISP App 5.1.1"),
    "DISP App 5.1": ("dispapp5", "DISP App 5.1"),
    "DISP App 5.1.1R": ("dispapp5", "DISP App 5.1.1"),
    "APER Sch 2.1": ("apersch2", "APER Sch 2.1"),
    "DISP TP 1": ("disptp1", "DISP TP 1"),
    "MIFIDPRU TP 8": ("mifidprutp8", "MIFIDPRU TP 8"),
    "SECN 11 Annex 1": ("secn11", "SECN 11 Annex 1"),
    "FEES App 1 Annex 2": ("feesapp1", "FEES App 1 Annex 2"),
    "PRM App 2 Annex 1.1": ("prmapp2", "PRM App 2 Annex 1.1"),
    "INSPRU Schedule 2.1": ("insprusch2", "INSPRU Schedule 2.1"),
    "MAR 5-A.1.1": ("mar5a2", "MAR 5-A.1.1"),  # not derivable by rule: the rule says mar5a, a different chapter
    "mar 5-a.1.2": ("mar5a2", "MAR 5-A.1.2"),
    "EMPS Ann 1": ("emps2", "EMPS Ann 1"),
    "COMP INTRO 1.1": ("compintroa", "COMP INTRO 1.1"),
}


@pytest.fixture(params=["off", ""], ids=["json", "index"])
def held(monkeypatch, tmp_path, request):
    for folder, chapters in CHAPTERS.items():
        for chapter, names in chapters.items():
            (tmp_path / "fca" / folder).mkdir(parents=True, exist_ok=True)
            (tmp_path / "fca" / folder / f"{chapter}.json").write_text(json.dumps(
                {"chapter_id": chapter, "provision": [
                    {"ProvisionName": n, "ProvisionType": "Rules", "Content": f"text of {n}"} for n in names]}))
    monkeypatch.setattr(fca, "FCA_CACHE_DIR", tmp_path / "fca")
    monkeypatch.setattr(crawl, "FCA_CACHE_DIR", tmp_path / "fca")
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "index" / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    monkeypatch.setenv("LEX_INDEX", request.param)


@pytest.mark.parametrize("citation,expected", [
    ("DISP App 5.1", ("dispapp5", "DISP App 5.1")), ("APER Sch 2", ("apersch2", "APER Sch 2")),
    ("DISP TP 1", ("disptp1", "DISP TP 1")), ("INSPRU Schedule 2.1", ("insprusch2", "INSPRU Schedule 2.1")),
    ("SECN 11 Annex 1", ("secn11", "SECN 11 Annex 1")), ("FEES App 1 Annex 2", ("feesapp1", "FEES App 1 Annex 2")),
    ("RFCCBS -1.1.1", ("rfccbs-1", "RFCCBS -1.1.1")), ("IPRU-INV 1.1.2", ("ipruinv1", "IPRU-INV 1.1.2")),
    ("cobs4", ("cobs4", "COBS 4")),
])
def test_the_rule_reads_every_derivable_shape_and_keeps_the_handbook_casing(citation, expected):
    assert derive_chapter_id(citation) == expected


@pytest.mark.parametrize("citation", RESOLVES)
def test_every_shape_resolves_to_the_chapter_that_holds_it(held, citation):
    assert fca.resolve(citation) == RESOLVES[citation]


def test_get_answers_a_section_of_an_app_sch_or_tp_chapter_as_its_rules(held):
    def ids(ref):
        answer = verbs.get(ref, source="fca")
        assert answer["status"] == "ok", (ref, answer)
        return [p["id"] for p in answer["provisions"]]

    assert ids("DISP App 5.1") == ["DISP App 5.1.1", "DISP App 5.1.2"]  # never 5.2
    assert ids("DISP App 5") == ["DISP App 5.1.1", "DISP App 5.1.2", "DISP App 5.2.1"]
    assert ids("APER Sch 2") == ["APER Sch 2.1", "APER Sch 2.2"]
    assert ids("MAR 5-A") == ["MAR 5-A.1.1", "MAR 5-A.1.2"]
    assert ids("MAR 5-A.1") == ["MAR 5-A.1.1", "MAR 5-A.1.2"]
    assert ids("SECN 11 Annex 1") == ["SECN 11 Annex 1"]
    assert ids("SECN 11") == ["SECN 11.1.1", "SECN 11 Annex 1"]  # the annex belongs to the numbered chapter


def test_a_cited_provision_the_cache_does_not_hold_is_not_found_not_a_wrong_chapter(held):
    assert verbs.get("DISP App 9.1", source="fca")["status"] == "not_cached"
    assert verbs.get("MAR 5-A.9", source="fca")["status"] == "not_found"


def test_resolve_claims_these_shapes_only_for_real_sourcebooks(held):
    assert fca.resolve("FSMA Sch 2") is None and fca.resolve("ZZZ App 1.2.3") is None
