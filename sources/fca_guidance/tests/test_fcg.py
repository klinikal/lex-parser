"""The Financial Crime Guide (FCG, May 2026) through the adapter: chapters 1-8.

A Handbook print, not an InDesign document: untagged, the structure is in the
text ("Section : FCG 2.1", "FCG 2.1.1"), lists are read down their columns."""

import re
import subprocess


from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import FCG_FIXTURE


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_the_handbook_s_own_numbering_quirks_are_declared_not_guessed(fcg):
    _, data, doc = fcg
    p = _paras(data)
    # the source prints no 7.1.3; 7.1.2 is followed by 7.1.4
    assert "7.1.3" not in p and {"7.1.2", "7.1.4"} <= set(p)
    # insertions carry the next letter: 3.2.5, 3.2.5A, 3.2.5B
    assert {"3.2.5", "3.2.5A", "3.2.5B", "7.2.3A", "7.2.3B", "7.2.3C"} <= set(p)
    # 7.2 opens with "FCG 7.2.-1", before 7.2.1
    assert p["7.2.-1"]["label"] == "FCG 7.2.-1" and "7.2.1" in p
    assert doc.scheme.skipped_numbers == ("7.1.3",) and doc.scheme.leading_numbers == ("7.2.-1",)


def test_an_undeclared_gap_still_fails(fcg):
    from dataclasses import replace

    body, data, doc = fcg
    scheme = replace(doc.scheme, skipped_numbers=())
    problems = check_guidance_document(body, data, scheme, doc.layout, doc.numbered_paragraphs)
    assert any("7.1.4" in x and "opens like a marker" in x for x in problems), problems
    scheme = replace(doc.scheme, leading_numbers=())
    problems = check_guidance_document(body, data, scheme, doc.layout, doc.numbered_paragraphs)
    assert problems, "7.2.-1 undeclared must not pass"


def test_labels_are_the_handbook_citation(fcg):
    _, data, _ = fcg
    p = _paras(data)["3.2.1"]
    assert (p["id"], p["label"]) == ("p3.2.1", "FCG 3.2.1")
    assert p["text"].startswith("The guidance in FCG 2.2.1G on governance in relation to financial crime also applies")
    assert "Self-assessment questions:" in p["text"] and "Examples of good practice" in p["text"]


def test_sections_and_chapters_equal_the_contents_page(fcg):
    _, data, _ = fcg
    toc = subprocess.run(["pdftotext", "-layout", "-f", "2", "-l", "3", str(FCG_FIXTURE), "-"],
                         capture_output=True, text=True, check=True).stdout
    sections = re.findall(r"^\s+FCG (\d+\.\d+) (.+?)\s*$", toc, re.M)
    chapters = re.findall(r"^FCG (\d+) (.+?)\s*$", toc, re.M)
    heads = data["extraction"]["headings"]
    assert [(m.group(1), m.group(2)) for h in heads if (m := re.match(r"Section: FCG (\d+\.\d+) (.+)", h))] == sections
    assert [(m.group(1), m.group(2)) for h in heads if (m := re.match(r"FCG (\d+) (.+)", h))] == chapters
    assert len(sections) == 29 and len(chapters) == 8


def test_good_and_poor_practice_are_read_down_their_columns(fcg):
    # poppler interleaves the two columns line by line; each item must stay whole
    _, data, _ = fcg
    text = _paras(data)["3.2.1"]["text"]
    assert "• Reward structures take account of any failings related to AML compliance." in text
    assert "• There is little evidence that AML is taken seriously by senior management." in text
    assert text.index("Examples of good practice") < text.index("Examples of poor practice")


def test_a_sub_heading_is_a_heading_not_paragraph_text(fcg):
    body, data, _ = fcg
    assert "Governance" in [body.lines[i] for i in body.heading_levels]
    assert len(body.heading_levels) == 61
    gov = next(a for a in data["articles"] if a["title"] == "Governance")
    assert gov["paragraphs"][0]["number"] == "2.2.1" or gov["paragraphs"]


def test_every_printed_paragraph_number_is_served(fcg):
    _, data, doc = fcg
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "137", str(FCG_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    printed = [m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,3}FCG (\d+\.\d+\.-?\d+[A-C]?)\.?(?:\s|$)", ln))]
    assert set(printed) == set(_paras(data)) and len(printed) == 141


def test_wrapped_cross_references_are_declared_prose(fcg):
    # "FCG 2.2.6G on staff recruitment" opens a line but is a reference, not paragraph 2.2.6
    body, data, doc = fcg
    assert any(ln.startswith("FCG 2.2.6G on staff recruitment") for ln in body.lines)
    assert "FCG 2.2.6G on staff recruitment" in " ".join(doc.scheme.prose_line_starts)


def test_corruption_a_deleted_sentence_is_caught(fcg):
    import copy

    body, data, doc = fcg
    d = copy.deepcopy(data)
    p = _paras(d)["1.1.4"]
    gone = " We will keep FCG under review"[:0] + " risks and concerns."
    assert p["text"].endswith(gone)
    p["text"] = p["text"][: -len(gone)]
    problems = check_guidance_document(body, d, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("body text not served" in x for x in problems), problems


def test_corruption_a_paragraph_folded_into_the_one_before_is_caught(fcg):
    import copy

    body, data, doc = fcg
    d = copy.deepcopy(data)
    a = next(x for x in d["articles"] if any(p["number"] == "1.1.5" for p in x["paragraphs"]))
    i = next(i for i, p in enumerate(a["paragraphs"]) if p["number"] == "1.1.5")
    gone = a["paragraphs"].pop(i)
    a["paragraphs"][i - 1]["text"] += " FCG 1.1.5 " + gone["text"]
    problems = check_guidance_document(body, d, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("p1.1.5" in x and "missing" in x for x in problems), problems
    assert any("marker-shaped token" in x or "numbered paragraphs parsed" in x for x in problems), problems


def test_the_document_block(fcg):
    _, data, _ = fcg
    d = data["document"]
    assert (d["issuer"], d["reference"], d["doc_type"]) == ("FCA", "FCG", "guide")
    assert d["version"] == "Handbook print, May 2026" and d["licence"]["redistribution"] == "forbidden"
    assert any("Annex 1" in x for x in data["extraction"]["region"]["not_modelled"])


def test_a_split_word_in_the_served_text_is_caught(fcg):
    import copy

    body, data, doc = fcg
    d = copy.deepcopy(data)
    p = _paras(d)["1.1.4"]
    assert "continue to update" in p["text"]
    p["text"] = p["text"].replace("continue to update", "contin ue to update")
    problems = check_guidance_document(body, d, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("p1.1.4" in x and "spacing of the served text" in x for x in problems), problems


def test_the_reference_resolves_and_ingest_round_trips(tmp_path, monkeypatch):
    from sources.fca_guidance import fetch as fetch_module
    from sources.fca_guidance import ingest as ingest_module
    from sources.fca_guidance.documents import DOCUMENTS, UnresolvableReference, resolve

    import pytest

    for ref in ("FCG", "fcg", "fca-fcg", " FCG "):
        assert resolve(ref) is DOCUMENTS["fca-fcg"]
    with pytest.raises(UnresolvableReference):
        resolve("FCG 3.2.1")
    pdf = FCG_FIXTURE.read_bytes()
    monkeypatch.setattr(fetch_module, "FCA_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest_module, "FCA_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(fetch_module, "_download", lambda url: pdf)
    assert ingest_module.ingest("FCG")["status"] == "ok"
    first = (tmp_path / "out" / "fca-fcg.json").read_bytes()
    (tmp_path / "out" / "fca-fcg.json").unlink()
    monkeypatch.setattr(fetch_module, "_download", lambda url: (_ for _ in ()).throw(AssertionError("network")))
    assert ingest_module.ingest("FCG")["status"] == "ok"
    assert (tmp_path / "out" / "fca-fcg.json").read_bytes() == first


# --- furniture is declared and counted, not matched loosely -----------------

def test_decoration_is_declared_by_page_and_by_count(fcg):
    from dataclasses import replace

    body, data, doc = fcg
    lay = doc.layout
    assert lay.decoration_pages == (4, 12, 26, 66, 77, 88, 102, 124) and lay.decoration_count == 48
    assert body.exclusions["decoration_lines"] == 48  # 8 pages x 6 lines
    # the gate asserts the declared count exactly
    wrong = replace(lay, decoration_count=47)
    problems = check_guidance_document(body, data, doc.scheme, wrong, doc.numbered_paragraphs)
    assert any("decoration_lines: removed 48, the layout declares 47" in x for x in problems), problems


def test_decoration_is_removed_only_on_declared_pages():
    from dataclasses import replace

    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body

    doc = DOCUMENTS["fca-fcg"]
    # drop chapter 2's title page from the declaration: its decoration is no longer removed there, so the
    # sideways title's small "2" is a stray number in a no-footnote document and the run FAILS, rather
    # than the decoration quietly becoming body text
    import pytest

    fewer = replace(doc.layout, decoration_pages=tuple(p for p in doc.layout.decoration_pages if p != 12))
    with pytest.raises(ValueError, match="page 12: footnote-sized number"):
        extract_body(FCG_FIXTURE, fewer)
    more = replace(doc.layout, decoration_pages=doc.layout.decoration_pages + (13,))
    with pytest.raises(ValueError, match="page 13: declared a decoration page but no decoration line"):
        extract_body(FCG_FIXTURE, more)


def test_every_page_matches_every_declared_footer_line_once():
    from dataclasses import replace

    import pytest

    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body

    doc = DOCUMENTS["fca-fcg"]
    assert len(doc.layout.footer_patterns) == 4
    extra = replace(doc.layout, footer_patterns=doc.layout.footer_patterns + (r"No such footer line",))
    with pytest.raises(ValueError, match=r"footer lines matched \[1, 1, 1, 1, 0\]"):
        extract_body(FCG_FIXTURE, extra)
    # a pattern broad enough to match two lines on a page is refused too
    broad = replace(doc.layout, footer_patterns=(r"FCG Financial.*|financial crime risks \(FCG\)|www.*|May 2026",) )
    with pytest.raises(ValueError, match="footer lines matched"):
        extract_body(FCG_FIXTURE, replace(broad, footer_patterns=(r".+",)))


def test_a_document_declared_to_have_no_footnotes_refuses_a_stray_superscript():
    from dataclasses import replace

    import pytest

    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests.conftest import FIXTURE

    assert DOCUMENTS["fca-fcg"].layout.footnote_count == 0
    # FG17/6 p70 carries footnote 17: read it as a no-footnote document and the run fails
    fg = DOCUMENTS["fca-fg17-6"]
    as_none = replace(fg.layout, first_page=70, last_page=70, footnote_first=1, footnote_count=0)
    with pytest.raises(ValueError, match="footnote"):
        extract_body(FIXTURE, as_none)


def test_a_table_item_that_runs_over_a_page_is_rejoined_and_the_repeated_headers_dropped(fcg):
    """A good/poor-practice table that spans a page repeats its two column headers at the top of the next page. The
    poor-practice item that began at the foot of p29 ends at the top of p30: it is read whole, and the repeated headers are
    furniture (counted, `repeated_box_headers`), not a new list (tests/test_fcg_boxes.py)."""
    _, data, _ = fcg
    text = _paras(data)["3.2.1"]["text"]
    assert "seen as a legal or regulatory necessity rather than a matter of true concern for the business." in text
    assert text.count("Examples of good practice") == 1 and text.count("Examples of poor practice") == 1


def test_a_section_with_only_sub_headings_is_served_as_a_title_unit(fcg):
    """Seven sections (1.3, 2.2 ... 8.2) and every chapter hold no paragraph of their own: their paragraphs sit under
    sub-headings. `title_unit_levels` serves each as a unit with no paragraphs, so an agent can find "FCG 2.2 Themes" or
    "Fraud" by its title; they were in `extraction.headings` only (and the sections check passed, as it compared
    headings). Section 7.2 holds `FCG 7.2.-1` and has a paragraph."""
    _, data, doc = fcg
    assert doc.scheme.title_unit_levels == (1, 2, 3)
    by_number = {a["number"]: a for a in data["articles"] if a["number"]}
    printed = {m.group(1) for h in data["extraction"]["headings"] if (m := re.match(r"Section: FCG (\d+\.\d+) ", h))}
    assert printed <= set(by_number) and len(printed) == 29
    empty = {n for n in printed if not by_number[n]["paragraphs"]}
    assert empty == {"1.3", "2.2", "3.2", "4.2", "5.2", "6.2", "8.2"}
    assert by_number["7.2"]["paragraphs"]
    titles = {a["title"] for a in data["articles"]}
    assert {"Introduction", "Financial crime systems and controls", "Fraud", "Data security"} <= titles
