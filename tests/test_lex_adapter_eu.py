"""EU adapter tests."""

from collections import Counter
import pytest

from conftest import require_documents, require_output_json
from gateway.adapters import eu


def test_resolve_accepts_a_cached_slug_directly():
    require_output_json("mica")
    assert eu.resolve("mica") == ("mica", None)
    # The guideline's resolved pinpoints must exist in the real cached act.
    require_output_json("ondemand/02015L0849-20240709")
    from gateway.xref import references
    from test_xref import guideline_pdf_text
    for ref in references(guideline_pdf_text()):
        if ref['status'] == 'resolved' and ref['target_label']:
            doc = eu.document(ref['target_document_id'])
            labels = {u['label'] for u in eu.provisions(ref['target_document_id'])}
            labels.update(a.get('label') for a in doc['articles'])
            assert ref['target_label'] in labels, ref


def test_resolve_maps_a_eurlex_reference_to_its_cached_slug():
    require_output_json("mica")
    # CELEX 32023R1114 is cached as mica.json, not 32023R1114.json —
    # the mapping comes from conversion-index.json.
    document_id, provision_label = eu.resolve("Regulation (EU) 2023/1114")
    assert provision_label is None
    assert document_id in ("mica", "32023R1114")


def test_provisions_flattens_recitals_articles_points_and_annexes():
    require_output_json("mica")
    units = eu.provisions("mica")
    assert len(units) > 1000
    ids = {u["id"] for u in units}
    assert "rct_1" in ids                 # recital
    assert "006.001" in ids               # paragraph
    assert "006.001.point_a" in ids       # point
    assert "anx_I.001.point_1" in ids     # annex item
    _assert_corpus_gains_only_annex_part_text()
    for document_id in require_documents(eu):
        assert eu.unserved_text(eu.document(document_id), eu.provisions(document_id)) == [], document_id


def _words(node):
    """Words of a node's text, trailing_text and text between its lists, then of its descendants."""
    yield from " ".join((node.get("text", ""), node.get("trailing_text", ""))).split()
    for item in node.get("interstitial") or []:
        yield from item["text"].split()
    for child in node.get("points", []) + node.get("sub_points", []):
        yield from _words(child)


def _assert_corpus_gains_only_annex_part_text():
    """Over every cached document, the served words are the pre-existing
    served fields plus annex-part trailing_text, article, annex and
    part titles and annex data tables, exactly."""
    for document_id in require_documents(eu):
        data = eu.document(document_id)
        expected = Counter()
        for recital in data.get("recitals", []):
            expected.update(_words(recital))
        for article in data.get("articles", []):
            expected.update((article.get("title") or "").split())
            expected.update((article.get("trailing_text") or "").split())
            for paragraph in article.get("paragraphs", []):
                expected.update(_words(paragraph))
        for annex in data.get("annexes", []):
            expected.update((annex.get("title") or "").split())
            for row in annex.get("data_table") or []:
                expected.update(w for cell in row for w in cell.split())
            for part in annex.get("parts", []):
                expected.update((part.get("title") or "").split())
                expected.update(part.get("trailing_text", "").split())
                for item in part.get("items", []):
                    expected.update(_words(item))
        # " | " is the table-cell separator the adapter adds, not statute text.
        served = Counter(w for u in eu.provisions(document_id) for w in u["text"].split() if w != "|")
        assert served == expected, document_id


def test_recital_label_is_constructed():
    require_output_json("mica")
    recital = next(u for u in eu.provisions("mica") if u["id"] == "rct_1")
    assert recital["label"] == "Recital 1"


def test_annex_item_label_falls_back_to_its_id():
    require_output_json("mica")
    item = next(u for u in eu.provisions("mica") if u["id"] == "anx_I.001.point_1")
    assert item["label"] == "anx_I.001.point_1"


def test_paragraph_text_includes_trailing_text():
    # Article 6(1) has trailing text after its point list; dropping it
    # silently loses a legally operative sentence.
    require_output_json("mica")
    para = next(u for u in eu.provisions("mica") if u["id"] == "006.001-closing")
    assert "In cases where" in para["text"]


def test_closing_words_follow_all_descendants_without_losing_words(monkeypatch):
    tree = {"articles": [{"paragraphs": [{
        "id": "p", "label": "Article 1(1)", "text": "lead", "trailing_text": "end",
        "points": [
            {"id": "a", "label": "(a)", "text": "point", "trailing_text": "point end",
             "sub_points": [{"id": "i", "text": "child", "trailing_text": "leaf end"}]},
            {"id": "b", "text": "sibling"},
        ],
    }]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    units = eu.provisions("example")
    assert [u["id"] for u in units] == ["p", "a", "i", "a-closing", "b", "p-closing"]
    assert [u["text"] for u in units] == ["lead", "point", "child leaf end", "point end", "sibling", "end"]
    assert units[-1]["label"] == "Article 1(1)"
    assert Counter(" ".join(u["text"] for u in units).split()) == Counter(
        "lead end point point end child leaf end sibling".split()
    )
    assert len({u["id"] for u in units}) == len(units)


def test_closing_id_avoids_real_ids(monkeypatch):
    tree = {"articles": [{"paragraphs": [
        {"id": "p", "text": "lead", "trailing_text": "end", "points": [{"id": "a", "text": "item"}]},
        {"id": "p-closing", "text": "real"},
    ]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    assert [u["id"] for u in eu.provisions("example")] == ["p", "a", "p-closing-2", "p-closing"]


def test_document_returns_the_rich_tree():
    require_output_json("mica")
    tree = eu.document("mica")
    core = {"recitals", "articles", "annexes", "definitions"}
    assert core <= set(tree) <= core | {"celex", "source_check"}  # `celex` is recorded by newer parses (part 1 of #71); `source_check` is the ingest gate's report


def test_definitions_are_exposed():
    require_output_json("mica")
    terms = {d["term"] for d in eu.definitions("mica")}
    assert "distributed ledger technology" in terms


ANNEX_TREE = {"annexes": [
    {"id": "anx_V", "label": "Annex V", "parts": [
        {"title": None, "label": "", "trailing_text": "closing one",
         "items": [{"id": "anx_V.001", "text": "first"}, {"id": "anx_V.002", "text": "second"}]},
        {"title": "Part II", "label": "Annex V, Part II", "trailing_text": "text only", "items": []},
        {"title": "Part III", "label": "Annex V, Part III", "trailing_text": "",
         "items": [{"id": "anx_V.003", "text": "third"}]},
    ]},
    {"id": "anx_VI", "label": "", "parts": [{"title": None, "label": "", "trailing_text": "other annex", "items": []}]},
]}


def test_annex_part_text_follows_its_items_with_unique_ids_and_labels(monkeypatch):
    monkeypatch.setattr(eu, "document", lambda _: ANNEX_TREE)
    units = eu.provisions("example")
    assert [(u["id"], u["text"]) for u in units] == [
        ("anx_V.001", "first"),
        ("anx_V.002", "second"),
        ("anx_V-text-1", "closing one"),
        ("anx_V-part-2-title", "Part II"),
        ("anx_V-text-2", "text only"),
        ("anx_V-part-3-title", "Part III"),
        ("anx_V.003", "third"),
        ("anx_VI-text-1", "other annex"),
    ]
    assert [u["label"] for u in units if "-text-" in u["id"]] == [
        "Annex V", "Annex V, Part II", "anx_VI",
    ]
    assert len({u["id"] for u in units}) == len(units)


def test_annex_part_text_id_avoids_real_ids(monkeypatch):
    tree = {"annexes": [{"id": "anx_V", "parts": [
        {"trailing_text": "closing", "items": [{"id": "anx_V-text-1", "text": "real"}]},
    ]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    assert [u["id"] for u in eu.provisions("example")] == ["anx_V-text-1", "anx_V-text-1-2"]


TITLE_TREE = {
    "articles": [
        {"id": "art_1", "label": "Article 1", "title": "Subject matter",
         "paragraphs": [{"id": "001.001", "text": "body"}]},
        {"id": "art_2", "title": "", "paragraphs": [{"id": "002.001", "text": "other"}]},
        {"id": "art_3", "title": "Unnumbered", "paragraphs": []},
    ],
    "annexes": [
        {"id": "anx_IV", "label": "Annex IV", "title": "MINIMUM CAPITAL",
         "data_table": [["Class", "Capital"], ["", ""], ["Class 1", "EUR 50 000"]],
         "parts": [
             {"title": "Part A", "label": "Annex IV, Part A", "trailing_text": "", "items": [{"id": "anx_IV.001", "text": "one"}]},
             {"title": None, "label": "", "trailing_text": "", "items": []},
         ]},
        {"id": "anx_V", "label": "", "title": None, "parts": []},
    ],
}


def test_titles_and_annex_tables_are_served_in_statute_order(monkeypatch):
    monkeypatch.setattr(eu, "document", lambda _: TITLE_TREE)
    units = eu.provisions("example")
    assert [(u["id"], u["label"], u["text"]) for u in units] == [
        ("art_1-title", "Article 1", "Subject matter"),
        ("001.001", "001.001", "body"),
        ("002.001", "002.001", "other"),
        ("art_3-title", "art_3", "Unnumbered"),
        ("anx_IV-title", "Annex IV", "MINIMUM CAPITAL"),
        ("anx_IV-part-1-title", "Annex IV, Part A", "Part A"),
        ("anx_IV.001", "anx_IV.001", "one"),
        ("anx_IV-table", "Annex IV", "Class | Capital\nClass 1 | EUR 50 000"),
    ]
    assert len({u["id"] for u in units}) == len(units)
    assert eu.unserved_text(TITLE_TREE, units) == []


def test_article_trailing_text_is_served_after_its_paragraphs(monkeypatch):
    tree = {"articles": [{"id": "art_1", "label": "Article 1", "title": "T", "trailing_text": "tail",
                          "paragraphs": [{"id": "001.001", "text": "body"}]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    units = eu.provisions("example")
    assert [(u["id"], u["label"], u["text"]) for u in units] == [
        ("art_1-title", "Article 1", "T"), ("001.001", "001.001", "body"), ("art_1-closing", "Article 1", "tail"),
    ]
    assert eu.unserved_text(tree, units) == []
    assert eu.unserved_text(tree, units[:2]) == [("art_1.trailing_text", "tail")]


def test_unserved_text_checks_each_field_against_its_own_unit(monkeypatch):
    # The same words elsewhere in the document must not satisfy a dropped title.
    tree = {"articles": [
        {"id": "art_1", "title": "Scope", "paragraphs": [{"id": "001.001", "text": "this Scope applies"}]},
        {"id": "art_2", "title": "Scope", "paragraphs": []},
    ]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    units = eu.provisions("example")
    assert eu.unserved_text(tree, units) == []
    dropped = [u for u in units if u["id"] != "art_2-title"]
    assert eu.unserved_text(tree, dropped) == [("art_2.title", "Scope")]


def test_unserved_text_follows_an_extended_id_not_a_lookalike_real_id(monkeypatch):
    tree = {"articles": [{"id": "art_1", "title": "Scope", "paragraphs": [{"id": "art_1-title", "text": "Scope"}]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    units = eu.provisions("example")
    assert [u["id"] for u in units] == ["art_1-title-2", "art_1-title"]
    assert eu.unserved_text(tree, units) == []
    kept = [u for u in units if u["id"] != "art_1-title-2"]
    assert eu.unserved_text(tree, kept) == [("art_1.title", "Scope")]


def test_a_non_leaf_trailing_text_must_be_in_its_closing_unit(monkeypatch):
    tree = {"articles": [{"id": "art_1", "paragraphs": [
        {"id": "p", "text": "lead says end", "trailing_text": "end", "points": [{"id": "a", "text": "item"}]},
    ]}]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    units = eu.provisions("example")
    assert eu.unserved_text(tree, units) == []
    kept = [u for u in units if u["id"] != "p-closing"]
    assert eu.unserved_text(tree, kept) == [("p.trailing_text", "end")]


def test_unserved_text_catches_a_field_split_across_units():
    tree = {"articles": [{"id": "art_1", "title": "alpha beta", "paragraphs": []}]}
    units = [{"id": "art_1-title", "text": "alpha"}, {"id": "art_1-title-2", "text": "beta"}]
    assert eu.unserved_text(tree, units) == [("art_1.title", "alpha beta")]
    assert eu.unserved_text(tree, [{"id": "art_1-title", "text": "alpha beta"}]) == []


def test_deleting_real_title_units_is_caught_in_every_cached_document():
    for document_id in require_documents(eu):
        data, units = eu.document(document_id), eu.provisions(document_id)
        kept = [u for u in units if not u["id"].endswith("-title")]
        missing = {where for where, _ in eu.unserved_text(data, kept)}
        titled = {a["id"] + ".title" for a in data.get("articles", []) if a.get("title")}
        assert titled <= missing, document_id


def test_title_ids_avoid_real_ids(monkeypatch):
    tree = {"articles": [
        {"id": "art_1", "title": "T", "paragraphs": [{"id": "art_1-title", "text": "real"}]}
    ]}
    monkeypatch.setattr(eu, "document", lambda _: tree)
    assert [u["id"] for u in eu.provisions("example")] == ["art_1-title-2", "art_1-title"]


def test_unserved_text_names_dropped_titles_and_table_rows(monkeypatch):
    monkeypatch.setattr(eu, "document", lambda _: TITLE_TREE)
    units = [u for u in eu.provisions("example") if not u["id"].endswith(("-title", "-table"))]
    missing = {where for where, _ in eu.unserved_text(TITLE_TREE, units)}
    assert missing == {
        "art_1.title", "art_3.title", "anx_IV.title", "anx_IV.part1.title",
        "anx_IV.data_table[1]", "anx_IV.data_table[3]",
    }


# --- consolidated CELEX (0YYYYLNNNN-YYYYMMDD): hand-built strings, no fixtures ---

CONSOLIDATED = "02015L0849-20240709"


def test_resolve_accepts_a_consolidated_celex_and_its_urls():
    url = f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{CONSOLIDATED}"
    eli = "https://eur-lex.europa.eu/eli/dir/2015/849/2024-07-09/eng"
    for ref in (CONSOLIDATED, url, eli):
        assert eu.resolve(ref) == (CONSOLIDATED, None)


def test_original_reference_still_resolves_to_the_original_celex():
    assert eu.resolve("32015L0849") == ("32015L0849", None)
    assert eu.resolve("Directive (EU) 2015/849") == ("32015L0849", None)


def test_consolidated_celex_gets_an_eurlex_url():
    assert eu._celex_for(CONSOLIDATED) == CONSOLIDATED
    assert eu._url_for(CONSOLIDATED).endswith(f"CELEX:{CONSOLIDATED}")


def test_registry_routes_a_consolidated_celex_to_eu():
    from gateway import registry

    adapter, document_id, _ = registry.detect(CONSOLIDATED)
    assert adapter is eu and document_id == CONSOLIDATED


def test_citation_scope_and_evidence_follow_the_article_tree(monkeypatch):
    from pathlib import Path

    from gateway import verbs
    from sources.eu.export import to_json

    data = to_json(Path(__file__).resolve().parents[1] / "sources/eu/tests/fixtures/trailing_text.html")
    monkeypatch.setattr(eu, "document", lambda _: data)
    ref = "32022R2554"
    for parent in ("art_32", "Article 32", "032.004", "Article 32(4)"):
        closing = verbs.validate(ref, provision=parent, quote="seek the advice of independent experts")
        assert closing["result"]["quote_found"]
        assert closing["provisions"][0]["id"] == "032.004-closing"
        assert verbs.validate(ref, provision=parent, quote="the Chairpersons")["result"]["quote_found"]

    hit = verbs.validate(ref, quote="the Chairpersons")
    assert hit["provisions"][0]["id"] == "032.004.point_a"
    for other in ("Article 32(4)(b)", "032.004-closing", "art_32-title"):
        assert verbs.validate(ref, provision=other, quote="the Chairpersons")["result"]["quote_found"] is False
    assert verbs.validate(ref, provision="Article 32(4)", quote="  ")["status"] == "error"
    assert verbs.validate(ref, provision="Article 32(4)")["result"]["quote_found"] is None


def _isolate(monkeypatch, tmp_path):
    out = tmp_path / "output"
    for sub in ("ondemand", "secondary"):
        (out / sub).mkdir(parents=True)
    monkeypatch.setattr(eu, "OUTPUT_DIR", out)
    monkeypatch.setattr(eu, "_ONDEMAND", out / "ondemand")
    monkeypatch.setattr(eu, "CONVERSION_INDEX_PATH", tmp_path / "none.json")
    return out


def test_ondemand_output_wins_over_secondary_and_slug_follows_it(monkeypatch, tmp_path):
    import json
    out = _isolate(monkeypatch, tmp_path)
    celex = "32023R1114"
    (out / "secondary" / f"{celex}.json").write_text(json.dumps({"articles": [], "marker": "old"}))
    (out / "ondemand" / f"{celex}.json").write_text(json.dumps({"articles": [], "marker": "new"}))
    assert eu.document(celex)["marker"] == "new"

    (out / "mica.json").write_text(json.dumps({"articles": [], "marker": "stale"}))
    (tmp_path / "idx.json").write_text(json.dumps({"base_regulations": [{"slug": "mica", "celex": celex}]}))
    monkeypatch.setattr(eu, "CONVERSION_INDEX_PATH", tmp_path / "idx.json")
    document_id, _ = eu.resolve("mica")
    assert eu.document(document_id)["marker"] == "new"


def test_adapter_ingest_passes_force_to_eu_ingest(monkeypatch):
    import sources.eu.ingest as eu_ingest_module
    seen = {}
    monkeypatch.setattr(eu_ingest_module, "ingest", lambda ref, force=False: seen.update(force=force) or {})
    eu.ingest("x", force=True)
    assert seen["force"] is True


def test_a_citation_reaches_the_cached_act_by_the_celex_it_records(monkeypatch, tmp_path):
    """No conversion index: the act is found by the CELEX its own document carries, never guessed."""
    import json
    out = _isolate(monkeypatch, tmp_path)
    (out / "widgets.json").write_text(json.dumps({"celex": "32030R0001", "articles": []}))
    (out / "other.json").write_text(json.dumps({"celex": "32030R0002", "articles": []}))
    for ref in ("Regulation (EU) 2030/1", "32030R0001", "https://eur-lex.europa.eu/eli/reg/2030/1/oj"):
        assert eu.resolve(ref) == ("widgets", None)
    assert eu.resolve("Directive (EU) 2030/1") == ("32030L0001", None)  # another act: not cached, as before
    assert eu._url_for("widgets") is None  # the recorded CELEX feeds resolve() only; urls stay as before
    # Two ids claiming one act: neither is chosen.
    (out / "twin.json").write_text(json.dumps({"celex": "32030R0001", "articles": []}))
    assert eu.resolve("32030R0001") == ("32030R0001", None)


def test_a_short_name_is_case_insensitive_but_never_guesses(monkeypatch, tmp_path):
    import json
    from gateway import registry, verbs
    out = _isolate(monkeypatch, tmp_path)
    (out / "widgets.json").write_text(json.dumps({"articles": []}))
    for ref in ("Widgets", "WIDGETS", " widgets "):
        assert registry.detect(ref)[1:] == ("widgets", None)
        assert verbs._resolve(ref, "eu")[1:] == ("widgets", None)
    assert verbs._resolve("widgets", None)[1:] == ("widgets", None)  # as typed: unchanged
    assert registry.detect("gadgets") is None
    # Two ids that fold alike: the exact one still resolves, a third spelling is not guessed.
    paths = {"widgets": out / "widgets.json", "WIDGETS": out / "WIDGETS.json"}  # a case-sensitive disk
    monkeypatch.setattr(eu, "_paths", lambda: paths)
    assert registry.detect("widgets")[1] == "widgets" and registry.detect("WIDGETS")[1] == "WIDGETS"
    assert registry.detect("Widgets") is None


def test_text_between_two_lists_is_a_continuation_unit_between_them_not_a_point_s_text():
    """DORA Art 36(1) / 32025R1142 Art 6(1): the lead-in to the second list is not part of point (b)."""
    from pathlib import Path
    from sources.eu.export import to_json

    path = Path(__file__).parents[1] / "sources/eu/tests/fixtures/duplicate_point_ids.html"
    units = eu._build(to_json(path), "x", None)[0]
    ids = [u["id"] for u in units]
    point_b, cont, grp = (ids.index(i) for i in ("006.001.point_b", "006.001.cont_1", "006.001.grp1.point_a"))
    assert point_b < cont < grp
    assert units[cont]["kind"] == "continuation" and units[cont]["label"] == "Article 6(1), continued"
    assert "family relationship" in units[cont]["text"] and "family relationship" not in units[point_b]["text"]


def test_a_second_continuation_on_one_owner_gets_a_numbered_label():
    from pathlib import Path
    from sources.eu.export import to_json

    path = Path(__file__).parents[1] / "sources/eu/tests/fixtures/duplicate_point_ids.html"
    data = to_json(path)
    para = data["articles"][0]["paragraphs"][0]
    para["interstitial"].append({"after": "006.001.grp1.point_c", "text": "A second sentence."})
    labels = [u["label"] for u in eu._build(data, "x", None)[0] if u.get("kind") == "continuation"]
    assert labels == ["Article 6(1), continued", "Article 6(1), continued 2"]


def test_an_act_cached_under_two_ids_is_flagged_on_both(tmp_path, monkeypatch):
    import json

    for directory, name in ((tmp_path, "psd2"), (tmp_path / "ondemand", "32015L2366"), (tmp_path, "mica")):
        directory.mkdir(exist_ok=True)
        celex = "32023R1114" if name == "mica" else "32015L2366"
        (directory / f"{name}.json").write_text(json.dumps({"celex": celex}), encoding="utf-8")
    monkeypatch.setattr(eu, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(eu, "_ONDEMAND", tmp_path / "ondemand")
    for held, other in (("psd2", "32015L2366"), ("32015L2366", "psd2")):
        (note,) = eu.warnings(held)
        assert "cached twice" in note and repr(other) in note
    assert eu.warnings("mica") == []
    assert eu.warnings("absent") == []


def test_a_stem_in_both_output_and_secondary_is_flagged_on_the_served_one(tmp_path, monkeypatch):
    import json

    (tmp_path / "secondary").mkdir()
    for directory in (tmp_path, tmp_path / "secondary"):
        (directory / "32099L0001.json").write_text(json.dumps({"celex": "32099L0001"}), encoding="utf-8")
    monkeypatch.setattr(eu, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(eu, "_ONDEMAND", tmp_path / "ondemand")
    (note,) = eu.warnings("32099L0001")
    assert "also exists" in note and str(tmp_path / "secondary") in note
