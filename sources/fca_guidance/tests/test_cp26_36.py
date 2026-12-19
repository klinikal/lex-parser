"""CP26/36 (Cryptoasset Perimeter Guidance, October 2026): chapters 1-7."""

import collections
import difflib
import re
import subprocess
import unicodedata

import pypdf

from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


CP36_FIXTURE = fixture_pdf("fca-cp26-36")


@pytest.fixture(scope="session")
def cp36():
    """(body, data, doc) for fca-cp26-36."""
    return built("fca-cp26-36")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_question_boxes_are_text_and_a_question_row_keeps_its_label_and_text_together(cp36):
    _, data, _ = cp36
    p = _paras(data)
    # the questions are printed again in Annex 1 and numbered across chapters: text, not nodes (as CP26/38)
    assert "Question 5: Do you agree with the FCA’s interpretation of the legislative provisions" in p["3.6"]["text"]
    assert "Question 7: Do you agree with the FCA’s interpretation" in p["3.8"]["text"]
    assert 9 in cp36[0].table_pages


def test_every_page_has_pypdfs_letters_and_the_served_words_equal_poppler_in_order(cp36):
    body, data, doc = cp36
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(CP36_FIXTURE))
    for page in range(3, 15):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        assert not ((served - count(reader.pages[page - 1].extract_text())) +
                    (count(reader.pages[page - 1].extract_text()) - served)), page
    assert body.exclusions["page_number_lines"] == 12 and all(body.furniture[p] == [str(p)] for p in range(3, 15))
    layout = subprocess.run(["pdftotext", "-layout", "-f", "3", "-l", "14", str(CP36_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        keep += [ln.strip() for ln in pg.split("\n") if ln.strip() and ln.strip() != str(3 + i)]
    theirs = [t for t in " ".join(keep).split() if t != "•"]
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for q in a["paragraphs"]:
            served += [q["number"], q["text"], q["trailing_text"]]
        served.append(a["trailing_text"])
    mine = [t for t in " ".join(served).split() if t != "•"]
    # the seven "Chapter" labels, and no cell joiner on p9: its three question rows are boxes, read as one sentence
    assert dict(collections.Counter(theirs) - collections.Counter(mine)) == {"Chapter": 7}
    assert dict(collections.Counter(mine) - collections.Counter(theirs)) == {}
    # order: no page other than the table page reads in a different order from poppler
    moved = []
    for page in range(3, 15):
        if page in body.table_pages:
            continue
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(CP36_FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout
        t = [x for x in text.split() if x not in ("•", "|")]
        m = [x for x in " ".join(by_page[page]).split() if x not in ("•", "|")]
        dels, ins = collections.Counter(), collections.Counter()
        for op, a, b, c, d in difflib.SequenceMatcher(None, t, m, autojunk=False).get_opcodes():
            if op in ("delete", "insert"):
                dels.update(t[a:b])
                ins.update(m[c:d])
        if dels & ins:
            moved.append(page)
    assert moved == []


def test_a_closed_consultation_is_a_proposal_with_its_close_date_and_is_never_guidance_in_force(cp36, tmp_path, monkeypatch):
    import json

    from gateway import verbs
    from gateway.adapters import guidance

    _, data, _ = cp36
    d = data["document"]
    assert (d["issuer"], d["reference"], d["doc_type"], d["legal_weight"]) == ("FCA", "CP26/36", "consultation_paper", "proposal")
    lc = d["lifecycle"]
    # read off the FCA page (2026-11-21): First published 21/10/2026, opens 21/10/2026, closes 18/11/2026: closed
    # three days before status_as_of. The final guidance will be in a later policy statement.
    assert (lc["status"], lc["responses_close"], lc["status_as_of"]) == ("consultation_closed", "2026-11-18", "2026-11-21")
    assert (lc["published"], lc["published_precision"], lc["published_source"]) == ("2026-10-21", "day", d["landing_url"])
    assert d["landing_url"].endswith("/cp26-36-cryptoasset-perimeter-guidance")
    assert any("Appendix 1" in x and "61" in x for x in data["extraction"]["region"]["not_modelled"])
    out = tmp_path / "fca"
    out.mkdir()
    (out / "fca-cp26-36.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    unit = verbs.get("CP26/36, paragraph 1.1")["provisions"][0]
    assert (unit["legal_weight"], unit["lifecycle_status"], unit["responses_close"]) == (
        "proposal", "consultation_closed", "2026-11-18")
    assert unit["text"].startswith("From 25 October 2027, the Financial Services and Markets Act")
    every = verbs.get("CP26/36", limit=0)["provisions"]
    assert every and {(p["legal_weight"], p["lifecycle_status"]) for p in every} == {("proposal", "consultation_closed")}


