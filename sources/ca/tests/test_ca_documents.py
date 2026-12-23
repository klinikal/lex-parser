"""Whole-document verification of every cached Canadian Act and regulation (`-m documents`).

Needs the XML under source_documents/ca/ (scripts/ingest_ca_cli.py fetches it); skips otherwise.
"""

import pytest

from sources.ca.invariants import check_ca_document
from gateway.adapters import ca as adapter
from sources.ca.export import to_json
from sources.ca.fetch import CA_SOURCE_DIR
from sources.ca.laws import load

pytestmark = pytest.mark.documents

PATHS = sorted(CA_SOURCE_DIR.glob("*.xml"))


@pytest.fixture(params=PATHS or [None], ids=lambda p: p.stem if p else "none")
def document(request):
    if request.param is None:
        pytest.skip("no Canadian XML under source_documents/ca/ - run scripts/ingest_ca_cli.py")
    return request.param, to_json(request.param)


def test_invariant_is_clean(document):
    path, data = document
    assert check_ca_document(load(path), data) == []


def test_reparse_is_identical(document):
    path, data = document
    assert to_json(path) == data


def test_served_in_full_with_unique_ids(document):
    path, data = document
    units = adapter._build(data, data["document"]["id"])[0]
    assert units and adapter.unserved_text(data, units) == []
    ids = [u["id"] for u in units]
    assert len(ids) == len(set(ids)) and all(u["label"] for u in units)


def test_provenance_is_recorded(document):
    _path, data = document
    meta = data["document"]
    assert meta["source_commit"] and len(meta["source_commit"]) == 40 and meta["language"] == "en"


def test_interrupting_text_is_served_in_place():
    """Bank Act ss. 96, 426-428, 477, 478, 497, 939, 940: continued text printed between two list items
    ("together with", "if the aggregate value of") is a `-cont-` unit right after the item above it, typed
    "continuation", labelled through its owner; the gate fails if it is pushed back into `trailing_text`."""
    import copy

    path = CA_SOURCE_DIR / "B-1.01.xml"
    if not path.exists():
        pytest.skip("Bank Act XML not cached")
    data = to_json(path)
    units = adapter._build(data, "B-1.01")[0]
    cont = [u for u in units if "-cont-" in u["id"]]
    owners = {u["id"].split("-cont-")[0] for u in cont}
    assert owners == {"section-96-1", "section-426-8", "section-427-2", "section-428-3", "section-477-text",
                      "section-478-text", "section-497-1", "section-497-2", "section-939-text", "section-940-text"}
    by_id = {u["id"]: n for n, u in enumerate(units)}
    for u in cont:
        owner = u["id"].split("-cont-")[0]
        assert u["kind"] == "continuation" and u["label"] == units[by_id[owner]]["label"]
        before, after = units[by_id[u["id"]] - 1], units[by_id[u["id"]] + 1]
        assert before["id"].startswith(owner + "-") and after["id"].startswith(owner + "-")  # between two items
    broken = copy.deepcopy(data)
    for article in broken["articles"]:
        for paragraph in article["paragraphs"]:
            if paragraph.get("interstitial"):
                paragraph["trailing_text"] = " ".join([i["text"] for i in paragraph.pop("interstitial")]
                                                      + [paragraph["trailing_text"]])
    assert check_ca_document(load(path), broken)


def test_matches_the_official_html(document):
    """Independent rendering of the same law (sources/ca/verify_html.py). Skips until a Justice Laws page has
    been cached under source_documents/ca/ (the site serves scripted clients a bot challenge; see the module)."""
    from sources.ca import verify_html

    path, data = document
    cached = verify_html.html_path(data["document"]["id"])
    if not cached.exists():
        pytest.skip(f"no Justice Laws HTML cached for {data['document']['id']} (see sources/ca/verify_html.py)")
    report = verify_html.compare(data, cached.read_text(encoding="utf-8", errors="replace"))
    assert report["compared"] and not report["mismatches"], report["mismatches"][:5]
    assert not report["not_in_html"], report["not_in_html"][:5]


def _nodes(data):
    def walk(node):
        yield node
        for sub in node.get("sub_points", []) + node.get("points", []):
            yield from walk(sub)

    for article in data["articles"]:
        yield article
        for paragraph in article["paragraphs"]:
            yield from walk(paragraph)
    for annex in data["annexes"]:
        for part in annex["parts"]:
            for item in part["items"]:
                yield from walk(item)


# QA findings (cross-references as definitions, repealed markers, caption shift, "*83", quoted text), per document.
FALSE_SITES = {  # glossary entries that cited somebody else's definition ("... of the definition X in section 2")
    "B-1.01": ["section-24-text", "section-157-3-a", "section-268-text-a", "section-371-2-c", "section-396-3",
               "section-401.2-2.1", "section-487-4", "section-925-1", "section-522.23-text-h", "section-746-text-f"],
}


def test_glossary_holds_only_real_definition_sites(document):
    _path, data = document
    ids = {d["citation_id"] for d in data["definitions"]}
    assert not ids & set(FALSE_SITES.get(data["document"]["id"], []))
    for d in data["definitions"]:
        assert d["status"] in ("", "repealed") and d["text"].strip()
    if data["document"]["id"] == "B-1.01":
        assert {"loan", "senior officer", "foreign bank"} <= {d["term"] for d in data["definitions"]}  # kept: real sites
        assert len(data["definitions"]) == 320


def test_repealed_definitions_and_leads_are_marked(document):
    _path, data = document
    by_id = {n["id"]: n for n in _nodes(data)}
    for d in data["definitions"]:
        # a repealed paragraph INSIDE a live definition (Bank Act 522.29(1) "affected foreign bank" (c)) leaves it live
        assert d["status"] != "repealed" or "[Repealed" in d["text"], d["citation_id"]
        assert (d["status"] == "repealed") == (by_id[d["citation_id"]]["status"] == "repealed"), d["citation_id"]
        if d["status"] == "repealed":
            assert " [Repealed" in d["text"] and "[Repealed" not in d["text"].replace(" [Repealed", "")  # a space, not "term[Repealed"
    for article in data["articles"]:
        if article["status"]:
            assert all(p["status"] == article["status"] for p in article["paragraphs"]
                       if not p["number"] and p["id"].startswith(article["id"] + "-text"))
    ids = {d["citation_id"]: d for d in data["definitions"]}
    expect = {"B-1.01": ["section-2-def-foreign-bank-subsidiary", "section-2-def-nafta-country-resident",
                         "section-156.01-def-registrant", "section-265-1-def-distributing-bank",
                         "section-265-1-def-insider", "section-283-1-def-exempt-offer"],
              "P-24.501": ["section-2-1-def-commissioner"],
              "SOR/2001-317": ["section-1-2-def-cash-dup2"]}.get(data["document"]["id"], [])
    assert all(ids[i]["status"] == "repealed" for i in expect)


def test_footnote_markers_stay_out_of_numbers(document):
    _path, data = document
    assert not [a["label"] for a in data["articles"] if "*" in a["number"] or "*" in a["label"]]
    marked = {a["number"]: a for a in data["articles"] if a["footnote_marker"]}
    expect = {"P-24.501": {"83", "99"}, "SOR/2023-229": {"55"}}.get(data["document"]["id"], set())
    assert set(marked) == expect
    for article in marked.values():
        assert article["footnote_ref"] and article["trailing_text"].startswith(article["footnote_marker"])


def test_each_table_caption_is_its_own_groups(document):
    path, data = document
    source = [g for g in load(path).iter("TableGroup")]
    served = [t for a in data["annexes"] for p in a["parts"] for t in p["tables"]]
    assert [t["caption"] for t in served] == [
        " ".join(" ".join("".join(c.itertext()).split()) for c in g if c.tag == "Caption") for g in source]
    if data["document"]["id"] == "SOR/2007-292":
        assert [t["caption"] for t in served] == ["PART 1", "PART 2", "PART 3"]
    if data["document"]["id"] == "SOR/2023-229":
        assert [t["caption"] for t in served] == ["PART 1", "PART 2"]
    if data["document"]["id"] == "B-1.01":
        assert [t["caption"] for t in served if t["caption"]] == ["TABLE 1", "TABLE 2"]
        assert not any("TABLE 1" in p["trailing_text"] for a in data["annexes"] for p in a["parts"])


def test_quoted_text_is_untagged_and_labelled_once(document):
    _path, data = document
    for node in _nodes(data):
        if node.get("quoted"):
            assert not node["terms_used"]
        if "label" in node and "[quoted text]" in node["label"]:
            assert node["quoted"] and node["label"].count("[quoted text]") == 1 and "](" not in node["label"]


# ---- labels are citations (issue #26) -------------------------------------------------------------------------

def _first_part_with_items(data, at_least=3):
    for annex in data["annexes"]:
        for part in annex["parts"]:
            if len(part["items"]) >= at_least:
                return part
    pytest.skip("no schedule part with items")


def test_item_table_rows_are_cited_by_their_printed_item(document):
    _path, data = document
    for annex in data["annexes"]:
        for part in annex["parts"]:
            for table in part["tables"]:
                header = table["header_rows"][-1][0] if table["header_rows"] else ""
                labels = {i["id"]: i["label"] for i in part["items"]}
                if header.strip().lower() != "item":
                    continue
                for rid, cells in zip(table["row_ids"], table["rows"]):
                    assert labels[rid].endswith(f"item {cells[0].strip()}")
    if data["document"]["id"] == "SOR/2007-292":
        labels = {i["id"]: i["label"] for a in data["annexes"] for p in a["parts"] for i in p["items"]}
        assert labels["schedule-1-row-49"] == "Schedule, PART 2, item 10"  # was "Schedule, table row 49"
        assert labels["schedule-1-row-13"] == "Schedule, PART 1, item 10"


def test_gate_sees_two_units_sharing_a_label_and_a_positional_row_label(document):
    import copy

    path, data = document
    root = load(path)
    part = _first_part_with_items(data)
    broken = copy.deepcopy(data)
    items = next(p for a in broken["annexes"] for p in a["parts"] if p["id"] == part["id"])["items"] \
        if "id" in part else None
    if items is None:
        items = next(p for a in broken["annexes"] for p in a["parts"] if len(p["items"]) >= 3)["items"]
    items[1]["label"] = items[0]["label"]
    assert any("cannot be told apart" in p for p in check_ca_document(root, broken))
    for annex in broken["annexes"]:  # a row labelled by position again, not by its printed item
        for p in annex["parts"]:
            for table in p["tables"]:
                if table["header_rows"] and table["header_rows"][-1][0].strip().lower() == "item":
                    row = next(i for i in p["items"] if i["id"] == table["row_ids"][0])
                    row["label"] = f"{annex['label']}, table row 9"
                    assert any("not by its printed item" in x for x in check_ca_document(root, broken))
                    return
