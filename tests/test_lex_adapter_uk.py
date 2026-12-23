"""UK adapter — real cached output under output/uk/."""

import pytest

from common.paths import OUTPUT_DIR
from gateway.adapters import uk
from conftest import require_documents

PSR = "uksi/2017/752"


def _require_psr():
    if not (OUTPUT_DIR / "uk" / "uksi-2017-752.json").exists():
        pytest.skip("output/uk/uksi-2017-752.json not found — run scripts/regen_uk_outputs.py")


def test_resolve_maps_a_bare_id_to_the_slug_document_id():
    _require_psr()
    assert uk.resolve(PSR) == (PSR, None)


def test_resolve_accepts_a_full_url():
    _require_psr()
    document_id, provision_label = uk.resolve("https://www.legislation.gov.uk/uksi/2017/752")
    assert (document_id, provision_label) == (PSR, None)


def test_documents_lists_slug_ids_not_file_stems():
    _require_psr()
    assert PSR in uk.documents()


def test_provisions_flattens_regulations_and_schedules():
    _require_psr()
    units = uk.provisions(PSR)
    ids = {u["id"] for u in units}
    assert "regulation-6-1" in ids
    assert "schedule-1-paragraph-1" in ids
    # containment over every cached UK document, not just this one
    for doc_id in require_documents(uk):
        assert uk.unserved_text(uk.document(doc_id), uk.provisions(doc_id)) == [], doc_id


def test_labels_use_uk_citation_wording_not_class_names():
    # CLAUDE.md: never build a citation from the dataclass name. What the
    # code calls an Article is a *regulation* in a UK instrument.
    _require_psr()
    unit = next(u for u in uk.provisions(PSR) if u["id"] == "regulation-6-1")
    assert unit["label"] == "regulation 6(1)"


def test_url_comes_from_the_documents_own_metadata():
    _require_psr()
    unit = next(u for u in uk.provisions(PSR) if u["id"] == "regulation-6-1")
    assert "legislation.gov.uk/uksi/2017/752" in unit["url"]


def test_explanatory_notes_are_not_flattened_into_provisions():
    # They aren't citable provisions and would pollute search results.
    _require_psr()
    tree = uk.document(PSR)
    assert "explanatory_notes" in tree
    texts = {u["text"] for u in uk.provisions(PSR)}
    for note in tree["explanatory_notes"]:
        note_text = note.get("text") if isinstance(note, dict) else str(note)
        if note_text:
            assert note_text not in texts


def test_definitions_are_exposed():
    _require_psr()
    terms = {d["term"] for d in uk.definitions(PSR)}
    assert "the 2000 Act" in terms


def test_dated_version_is_its_own_document_id():
    assert uk.resolve("ukpga/2007/3@2026-03-01") == ("ukpga/2007/3@2026-03-01", None)
    assert uk.resolve("https://www.legislation.gov.uk/ukpga/2007/3/2026-03-01") == (
        "ukpga/2007/3@2026-03-01",
        None,
    )
    assert uk.resolve("ukpga/2007/3") == ("ukpga/2007/3", None)


def test_dated_document_reads_its_own_file(monkeypatch, tmp_path):
    import json

    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", tmp_path)
    (tmp_path / "ukpga-2007-3.json").write_text('{"document": {"v": "current"}}', encoding="utf-8")
    (tmp_path / "ukpga-2007-3@2026-03-01.json").write_text('{"document": {"v": "dated"}}', encoding="utf-8")
    assert uk.document("ukpga/2007/3")["document"]["v"] == "current"
    assert uk.document("ukpga/2007/3@2026-03-01")["document"]["v"] == "dated"
    assert uk.documents() == ["ukpga/2007/3"]  # current text only; dated ids are reached directly


# --- closing words follow the points ---------------------------
# Hand-built tree, so these run on a clean checkout with no cached output.
# Shapes mirror real instruments: a lead-in with lettered points and closing
# words, a proviso after a list, a point with sub-points and its own closing
# words, and a childless node with trailing_text.

DOC = "uksi/2099/1"


def _node(id, label, text, trailing=None, **kids):
    node = {"id": id, "label": label, "text": text, **kids}
    if trailing:
        node["trailing_text"] = trailing
    return node


TREE = {
    "document": {"source_url": "http://example.test/uksi/2099/1"},
    "articles": [
        {
            "paragraphs": [
                _node(
                    "regulation-4-3",
                    "regulation 4(3)",
                    "Where a person is listed—",
                    "the person must give notice.",
                    points=[
                        _node("regulation-4-3-a", "regulation 4(3)(a)", "is not registered; and"),
                        _node("regulation-4-3-b", "regulation 4(3)(b)", "issues money,"),
                    ],
                ),
                _node(
                    "regulation-45-10E",
                    "regulation 45(10E)",
                    "The trustees must provide—",
                    "but if paragraph (10F) applies, this need not be provided.",
                    points=[_node("regulation-45-10E-a", "regulation 45(10E)(a)", "the residence;")],
                ),
                _node(
                    "regulation-45ZA-3",
                    "regulation 45ZA(3)",
                    "The register must hold—",
                    points=[
                        _node(
                            "regulation-45ZA-3-a",
                            "regulation 45ZA(3)(a)",
                            "the information in—",
                            "but if sub-paragraph (b) applies, it is not required.",
                            sub_points=[
                                _node("regulation-45ZA-3-a-i", "regulation 45ZA(3)(a)(i)", "the name;"),
                                _node("regulation-45ZA-3-a-ii", "regulation 45ZA(3)(a)(ii)", "the birth date,"),
                            ],
                        ),
                        _node("regulation-45ZA-3-b", "regulation 45ZA(3)(b)", "other matters."),
                    ],
                ),
                _node("regulation-9-1", "regulation 9(1)", "A leaf", "with trailing words."),
                _node(
                    "schedule-1-paragraph-6",
                    "paragraph 6",
                    "",
                    "closing words after an empty lead-in.",
                    points=[_node("schedule-1-paragraph-6-a", "paragraph 6(a)", "first point;")],
                ),
            ]
        }
    ],
    "annexes": [],
}


@pytest.fixture
def tree(monkeypatch):
    monkeypatch.setattr(uk, "document", lambda document_id: TREE)
    return TREE


def _ids():
    return [u["id"] for u in uk.provisions(DOC)]


def test_closing_words_come_after_the_points_plain_case(tree):
    ids = _ids()
    start = ids.index("regulation-4-3")
    assert ids[start : start + 4] == [
        "regulation-4-3",
        "regulation-4-3-a",
        "regulation-4-3-b",
        "regulation-4-3-closing",
    ]
    units = {u["id"]: u for u in uk.provisions(DOC)}
    assert units["regulation-4-3"]["text"] == "Where a person is listed—"
    assert units["regulation-4-3-closing"]["text"] == "the person must give notice."
    assert units["regulation-4-3-closing"]["label"] == "regulation 4(3)"


def test_proviso_comes_after_the_points(tree):
    ids = _ids()
    start = ids.index("regulation-45-10E")
    assert ids[start : start + 3] == ["regulation-45-10E", "regulation-45-10E-a", "regulation-45-10E-closing"]
    closing = next(u for u in uk.provisions(DOC) if u["id"] == "regulation-45-10E-closing")
    assert closing["text"].startswith("but if paragraph (10F) applies")


def test_a_point_with_sub_points_gets_its_own_closing_unit(tree):
    ids = _ids()
    start = ids.index("regulation-45ZA-3-a")
    assert ids[start : start + 4] == [
        "regulation-45ZA-3-a",
        "regulation-45ZA-3-a-i",
        "regulation-45ZA-3-a-ii",
        "regulation-45ZA-3-a-closing",
    ]
    # the sibling point follows the closing words, not the other way round
    assert ids[start + 4] == "regulation-45ZA-3-b"
    units = {u["id"]: u for u in uk.provisions(DOC)}
    assert "but if" not in units["regulation-45ZA-3-a"]["text"]
    assert "regulation-45ZA-3-closing" not in units  # no trailing_text, no unit


def test_a_node_without_children_keeps_text_and_trailing_text_joined(tree):
    units = {u["id"]: u for u in uk.provisions(DOC)}
    assert units["regulation-9-1"]["text"] == "A leaf with trailing words."
    assert "regulation-9-1-closing" not in units


def test_no_words_lost_and_ids_unique(tree):
    from collections import Counter

    def joined(node):
        yield " ".join(t for t in (node.get("text", ""), node.get("trailing_text", "")) if t)
        for child in node.get("points", []) + node.get("sub_points", []):
            yield from joined(child)

    expected = Counter()
    for paragraph in TREE["articles"][0]["paragraphs"]:
        for text in joined(paragraph):
            expected.update(text.split())
    units = uk.provisions(DOC)
    served = Counter(w for u in units for w in u["text"].split())
    assert served == expected
    assert len(_ids()) == len(set(_ids()))


def test_get_and_validate_still_find_the_closing_words(tree):
    from gateway import verbs

    got = verbs.get(DOC, provision="regulation 4(3)", source="uk")
    assert [u["id"] for u in got["provisions"]] == [
        "regulation-4-3", "regulation-4-3-a", "regulation-4-3-b", "regulation-4-3-closing",
    ]
    assert verbs.get(DOC, provision="regulation-4-3", source="uk") == got
    checked = verbs.validate(DOC, quote="the person must give notice.", provision="regulation 4(3)", source="uk")
    assert checked["result"]["exists"] and checked["result"]["quote_found"]
    assert checked["provisions"][0]["id"] == "regulation-4-3-closing"


def test_empty_lead_in_keeps_an_empty_parent_unit_then_points_then_closing(tree):
    ids = _ids()
    start = ids.index("schedule-1-paragraph-6")
    assert ids[start : start + 3] == ["schedule-1-paragraph-6", "schedule-1-paragraph-6-a", "schedule-1-paragraph-6-closing"]
    units = {u["id"]: u for u in uk.provisions(DOC)}
    assert units["schedule-1-paragraph-6"]["text"] == ""
    assert units["schedule-1-paragraph-6-closing"]["text"] == "closing words after an empty lead-in."


def test_a_real_id_equal_to_a_closing_id_is_never_duplicated(monkeypatch):
    from collections import Counter

    from gateway import verbs

    clash = {
        "articles": [
            {
                "paragraphs": [
                    _node("regulation-1", "regulation 1", "Lead—", "end words.", points=[_node("regulation-1-a", "regulation 1(a)", "x;")]),
                    _node("regulation-1-closing", "regulation 1-closing", "a real paragraph"),
                    _node("regulation-1-closing-2", "regulation 1-closing-2", "another real paragraph"),
                ]
            }
        ],
        "annexes": [],
    }
    monkeypatch.setattr(uk, "document", lambda document_id: clash)
    monkeypatch.setattr(uk, "documents", lambda: [DOC])
    units = uk.provisions(DOC)
    ids = [u["id"] for u in units]
    assert len(ids) == len(set(ids))
    by_id = {u["id"]: u for u in units}
    assert by_id["regulation-1-closing"]["text"] == "a real paragraph"  # real unit keeps its id
    assert by_id["regulation-1-closing-3"]["text"] == "end words."  # -2 is also real
    assert by_id["regulation-1-closing-3"]["label"] == "regulation 1"
    assert ids.index("regulation-1-closing-3") == ids.index("regulation-1-a") + 1
    words = Counter(w for u in units for w in u["text"].split())
    assert words == Counter("Lead— x; end words. a real paragraph another real paragraph".split())

    parent = verbs.get(DOC, provision="regulation-1", source="uk")
    assert [u["id"] for u in parent["provisions"]] == ["regulation-1", "regulation-1-a", "regulation-1-closing-3"]
    got = verbs.get(DOC, provision="regulation-1-closing-3", source="uk")
    assert [u["text"] for u in got["provisions"]] == ["end words."]
    found = verbs.search(["end words"], source="uk")
    assert any(u["id"] == "regulation-1-closing-3" for u in found["provisions"])
    checked = verbs.validate(DOC, quote="end words.", provision="regulation-1-closing-3", source="uk")
    assert checked["result"]["exists"] and checked["result"]["quote_found"]


# --- article- and schedule-part-level trailing_text ------------

PROSE = {
    "document": {"source_url": "http://example.test/uksi/2099/2"},
    "articles": [
        {
            "id": "regulation-2",
            "label": "regulation 2",
            "trailing_text": "Prose after the last paragraph.",
            "paragraphs": [_node("regulation-2-1", "regulation 2(1)", "A paragraph.")],
        },
        {
            "id": "regulation-3",
            "label": "regulation 3",
            "trailing_text": ". . . . . . . . . .",
            "paragraphs": [_node("regulation-3-1", "regulation 3(1)", "Another.")],
        },
    ],
    "annexes": [
        {
            "id": "schedule-2",
            "label": "Schedule 2",
            "parts": [
                {"title": None, "label": "Schedule 2", "items": [], "trailing_text": "The activities are— (1) lending."},
                {"title": "Part 2", "label": "Schedule 2, Part 2", "items": [_node("schedule-2-1", "paragraph 1", "Item.")], "trailing_text": ". . . ."},
                {"title": "Part 3", "label": "Schedule 2, Part 3", "items": [_node("schedule-2-2", "paragraph 2", "Item two.")], "trailing_text": "Closing list."},
            ],
        }
    ],
}


def test_article_trailing_text_is_served_after_its_paragraphs(monkeypatch):
    monkeypatch.setattr(uk, "document", lambda document_id: PROSE)
    units = uk.provisions(DOC)
    ids = [u["id"] for u in units]
    assert ids[:2] == ["regulation-2-1", "regulation-2-closing"]
    closing = units[1]
    assert closing["text"] == "Prose after the last paragraph."
    assert closing["label"] == "regulation 2"


def test_schedule_part_trailing_text_is_served_in_order_with_the_part_label(monkeypatch):
    monkeypatch.setattr(uk, "document", lambda document_id: PROSE)
    units = uk.provisions(DOC)
    by_id = {u["id"]: u for u in units}
    assert by_id["schedule-2-text-1"]["text"] == "The activities are— (1) lending."
    assert by_id["schedule-2-text-1"]["label"] == "Schedule 2"
    ids = [u["id"] for u in units]
    assert ids.index("schedule-2-text-1") < ids.index("schedule-2-1") < ids.index("schedule-2-2") < ids.index("schedule-2-text-3")
    assert by_id["schedule-2-text-3"]["label"] == "Schedule 2, Part 3"


def test_dot_fill_is_not_served(monkeypatch):
    monkeypatch.setattr(uk, "document", lambda document_id: PROSE)
    ids = [u["id"] for u in uk.provisions(DOC)]
    assert "regulation-3-closing" not in ids
    assert "schedule-2-text-2" not in ids


def test_containment_check_passes_on_the_adapter_and_catches_a_drop(monkeypatch):
    monkeypatch.setattr(uk, "document", lambda document_id: PROSE)
    units = uk.provisions(DOC)
    assert uk.unserved_text(PROSE, units) == []
    # negative control: an adapter that forgot article- and part-level prose
    dropped = [u for u in units if not u["id"].endswith(("-closing", "-text-1", "-text-3"))]
    missing = {where for where, _ in uk.unserved_text(PROSE, dropped)}
    assert missing == {
        "regulation-2.trailing_text",
        "schedule-2.part1.trailing_text",
        "schedule-2.part3.trailing_text",
    }


def test_containment_is_per_unit_not_pooled_across_units(monkeypatch):
    # Same words in two regulations: dropping them from one must not be excused
    # by the other still containing them.
    tree = {
        "document": {"source_url": "http://example.test/uksi/2099/3"},
        "articles": [
            {"id": "regulation-1", "label": "regulation 1", "paragraphs": [_node("regulation-1-1", "regulation 1(1)", "The payer must consent.")]},
            {"id": "regulation-2", "label": "regulation 2", "paragraphs": [_node("regulation-2-1", "regulation 2(1)", "The payer must consent.")]},
        ],
        "annexes": [],
    }
    monkeypatch.setattr(uk, "document", lambda document_id: tree)
    units = uk.provisions(DOC)
    assert uk.unserved_text(tree, units) == []
    dropped = [dict(u, text="") if u["id"] == "regulation-2-1" else u for u in units]
    assert uk.unserved_text(tree, dropped) == [("regulation-2-1.text", "The payer must consent.")]


def test_a_title_reaches_the_cached_act_with_that_exact_title_only(monkeypatch, tmp_path):
    import json
    from gateway import registry, verbs
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", tmp_path)
    for stem, title in (("ukpga-2000-8", "Widgets Act 2000"), ("uksi-2017-5", "The Gadget Regulations 2017"),
                        ("ukpga-2018-12", "Data Protection Act 2018"),
                        ("ukpga-2001-1", "Twin Act 2001"), ("ukpga-2002-1", "Twin Act 2001")):
        (tmp_path / f"{stem}.json").write_text(json.dumps({"document": {"title": title}, "articles": []}))
    # A point-in-time copy shares its act's title and must neither clash with it nor be picked.
    (tmp_path / "ukpga-2000-8@2020-01-01.json").write_text(json.dumps({"document": {"title": "Widgets Act 2000"}}))
    for ref in ("widgets act 2000", "The Widgets Act 2000", " Widgets  ACT 2000 "):
        assert registry.detect(ref)[1:] == ("ukpga/2000/8", None)
    assert registry.detect("Gadget Regulations 2017")[1] == "uksi/2017/5"
    assert verbs._resolve("The Gadget Regulations 2017", "uk")[1] == "uksi/2017/5"
    for ref in ("Widgets Act", "Widgets Act 2000 (Amendment) Regulations 2001"):
        assert registry.detect(ref) is None  # a prefix, a longer title
    with pytest.raises(registry.AmbiguousReference):
        registry.detect("Twin Act 2001")  # two cached documents carry it: never a pick
    if "act/2018/7" in registry.ADAPTERS["ie"].documents():  # the Irish Act shares the title: never a silent pick
        with pytest.raises(registry.AmbiguousReference):
            registry.detect("Data Protection Act 2018")
    assert uk.resolve_loose("Data Protection Act 2018") is None


def test_a_title_another_source_also_holds_is_not_resolved_to_uk(monkeypatch, tmp_path):
    import json
    from gateway import registry
    from gateway.adapters import au
    uk_dir, au_dir = tmp_path / "uk", tmp_path / "au"
    uk_dir.mkdir(), au_dir.mkdir()
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", uk_dir)
    monkeypatch.setattr(au, "AU_OUTPUT_DIR", au_dir)
    for name, title in (("ukpga-2002-29", "Proceeds of Crime Act 2002"), ("ukpga-2000-8", "Widgets Act 2000")):
        (uk_dir / f"{name}.json").write_text(json.dumps({"document": {"title": title}}))
    (au_dir / "C2002A00086.json").write_text(json.dumps({"document": {"title": "PROCEEDS OF CRIME ACT 2002."}}))
    with pytest.raises(registry.AmbiguousReference) as raised:  # a UK and an Australian Act: neither is picked
        registry.detect("Proceeds of Crime Act 2002")
    assert {c["source"] for c in raised.value.candidates} == {"uk", "au"}
    assert registry.detect("Proceeds of Crime Act 2002", jurisdictions=["Australia (Commonwealth)"])[1] == "C2002A00086"
    assert registry.detect("widgets act 2000")[1] == "ukpga/2000/8"
