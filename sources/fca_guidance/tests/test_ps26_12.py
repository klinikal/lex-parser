"""PS26/12 (Crypto Regime: A Prudential Regime for Cryptoasset Firms, June 2026): chapters 1-8."""

import collections
import copy
import re
import subprocess
import unicodedata
from dataclasses import replace

import pytest

import pypdf

from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import PS12_FIXTURE



def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_heading_is_served_and_the_question_labels_are_text(ps12):
    body, data, doc = ps12
    assert doc.scheme.title_unit_levels == (1, 3, 4, 5, 6)
    titles = [a["title"] for a in data["articles"]]
    for t in ("PMR – CP25/15", "K‑CCO, K‑CTF and K‑CCS", "Approach to PMR and FOR", "Own funds – definition and composition of capital"):
        assert t in titles or any(x.startswith(t) for x in titles), t
    # "CP25/15 Question 1:" is a purple label in the text, not a heading
    assert not any(re.search(r"Question \d+:$", body.lines[i]) for i in body.heading_levels)
    assert "CP25/15 Question 1:" in " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])


def test_a_forward_cross_reference_in_running_text_is_declared_not_a_boundary(ps12):
    _, data, doc = ps12
    # 3.54 ends with a bullet list; "Paragraphs 3.55 to 3.85 cover ..." is the closing paragraph that follows it
    # (its own unit, see the closing-block tests), and it cites later paragraphs in running text
    units = [p for a in data["articles"] for p in a["paragraphs"]]
    i = next(k for k, p in enumerate(units) if p["number"] == "3.54")
    closing = units[i + 1]
    assert closing["number"] == "" and closing["text"].startswith("Paragraphs 3.55 to 3.85 cover trading book positions")
    assert "Paragraphs 3.55" not in units[i]["text"] and units[i]["text"].endswith("• concentration risk (K‑CON)")
    assert len(doc.scheme.scan_ignore) == 1
    body, _, _ = ps12
    bare = replace(doc.scheme, scan_ignore=())
    problems = check_guidance_document(body, data, bare, doc.layout, doc.numbered_paragraphs)
    assert any("3.55" in x for x in problems), problems


def test_the_closing_paragraph_after_a_bullet_list_is_its_own_unit(ps12):
    """A block of text that starts back at the paragraph's indent after a bullet list is a closing paragraph, not
    more text of the last bullet. The extractor records where each starts (counted as `closing_blocks`), the scheme's
    closing_blocks reads them, and the gate refuses a unit that runs across one."""
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps12
    assert doc.layout.block_starts and doc.scheme.closing_blocks
    # the literal count, not only the self-consistent one: a regression in the recorder cannot hide behind it (it was 81
    # until three phantom starts, below, were removed)
    assert body.exclusions["closing_blocks"] == len(body.block_starts) == data["extraction"]["excluded"]["closing_blocks"] == 78
    p = {q["id"]: q for a in data["articles"] for q in a["paragraphs"]}
    # p15: a bulleted list in an "Our response" box, then two closing paragraphs
    units = [q for a in data["articles"] if a["title"] == "Our response" for q in a["paragraphs"]]
    first = next(q for q in units if q["text"].startswith("Overseas firms undertaking cryptoasset activities in the UK must be"))
    second = next(q for q in units if q["text"].startswith("However, we recognise that some jurisdictions have not yet"))
    assert first["id"] != second["id"] and first["number"] == "" == second["number"]
    assert "(unnumbered paragraph" in first["label"]
    bullets = next(q for q in units if "the 2 regimes" in q["text"])
    assert bullets["text"].rstrip().endswith("apply under each regime") and "Overseas firms" not in bullets["text"]
    # undeclared, the extractor records nothing and the closing text stays on the end of the list
    plain = extract_body(PS12_FIXTURE, replace(doc.layout, block_starts=False))
    assert plain.block_starts == [] and "closing_blocks" not in plain.exclusions
    # a unit that runs across a recorded block start fails the gate (two source blocks in one unit)
    glued = copy.deepcopy(data)
    for a in glued["articles"]:
        for k, q in enumerate(a["paragraphs"]):
            if q["id"] == first["id"]:
                prev = a["paragraphs"][k - 1]
                prev["text"] = prev["text"] + " " + q["text"]
                del a["paragraphs"][k]
                break
    problems = check_guidance_document(body, glued, doc.scheme, doc.layout, doc.numbered_paragraphs)
    assert any("runs across the start of a closing block" in x for x in problems), problems


@pytest.mark.documents
def test_the_decision_tree_figure_is_left_out_of_the_text_and_described(ps12):
    """Figure 1 (p12, a decision tree): its boxes were once read box by box (block order); now its text is left out, counted and
    described, so the page needs no declared reading order."""
    from sources.fca_guidance.extract import extract_body

    body, data, doc = ps12
    assert doc.layout.block_order_pages == () and 12 not in body.table_pages
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert "Is the cryptoasset classified as an intangible asset" not in text
    assert text.count("Figure 1 – Deduction of cryptoassets from regulatory capital") == 1
    assert "Is the cryptoasset classified as an intangible asset" in " ".join(body.figure_text[12])
    assert body.exclusions["figure_lines"] == 31
    # served, the figure read by printed row would splice a box with its Yes/No label
    spliced = extract_body(PS12_FIXTURE, replace(doc.layout, figures=()))
    assert "Is the cryptoasset classified as an | Yes intangible asset" in " ".join(spliced.lines)


def test_every_page_has_pypdfs_letters_and_the_served_words_equal_poppler_token_for_token(ps12):
    body, data, doc = ps12
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS12_FIXTURE))
    for page in range(4, 75):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        theirs = count(reader.pages[page - 1].extract_text())
        assert not ((served - theirs) + (theirs - served)), page
    assert body.exclusions["page_number_lines"] == 71 and all(body.furniture[p] == [str(p)] for p in range(4, 75) if p != 12)
    assert body.furniture[12] == ["12"] + body.figure_text[12]  # the page number, then the figure's left-out words
    assert doc.layout.footnote_count == 0 and body.footnotes == {}
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "74", str(PS12_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    keep = []
    for i, pg in enumerate(layout.split("\f")):
        # poppler prints a control character (BEL) before two list labels: not text
        keep += [ln.strip().replace("\x07", "") for ln in pg.split("\n") if ln.strip() and ln.strip() != str(4 + i)]
    theirs = collections.Counter(t for t in " ".join(keep).split() if t != "•")
    served = []
    for a in data["articles"]:
        served.append(f"{a['number']} {a['title']}" if a["type"] == "chapter" else a["title"])
        for p in a["paragraphs"]:
            served += [p["number"], p["text"], p["trailing_text"]]
        served.append(a["trailing_text"])
    served += [line for lines in body.figure_text.values() for line in lines]  # declared figure text, left out and counted
    mine = collections.Counter(t for t in " ".join(served).split() if t != "•")
    # the eight "Chapter" labels, and three words wrapped at a hyphen that are joined; the table cell joiners
    assert dict(theirs - mine) == {"Chapter": 8, "issued": 1, "non-UK-": 1, "near-": 1, "instantaneous.": 1,
                                   "wind-": 1, "down.": 1}
    assert dict(mine - theirs) == {"|": 57, "non-UK-issued": 1, "near-instantaneous.": 1, "wind-down.": 1}


def test_the_new_heading_key_is_off_unless_declared():
    from sources.fca_guidance.documents import DOCUMENTS

    for slug, doc in DOCUMENTS.items():
        keys = [k for k in doc.layout.heading_colour_text if isinstance(k, tuple)]
        # off unless the document declares it (PS26/12 and PS21/3 do: bold italic black lead-ins the tag tree tags)
        assert keys == ([("#000000", True)] if slug in ("fca-ps26-12", "fca-ps21-3") else []), slug


def test_reading_order_matches_poppler_on_every_non_table_page_except_the_declared_figure(ps12):
    """Words that MOVE between poppler -layout's order and the served order (deleted in one place, inserted in
    another) on a page that is not a row-read table page: none differs now that the p12 figure's text is left out."""
    import difflib

    body, _, doc = ps12
    by = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by[page].append(line)
    moved = []
    for page in range(4, 75):
        if page in body.table_pages:
            continue
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(PS12_FIXTURE), "-"],
                              capture_output=True, text=True, check=True).stdout
        theirs = [t for t in text.replace("\x07", "").split() if t not in ("•", "|")]
        mine = [t for t in " ".join(by[page]).split() if t not in ("•", "|")]
        dels, ins = collections.Counter(), collections.Counter()
        for op, a, b, c, d in difflib.SequenceMatcher(None, theirs, mine, autojunk=False).get_opcodes():
            if op in ("delete", "insert"):
                dels.update(theirs[a:b])
                ins.update(mine[c:d])
        if dels & ins:
            moved.append(page)
    assert moved == [] == list(doc.layout.block_order_pages)


def test_the_closing_block_count_is_recorded_and_the_gate_fails_if_it_is_wrong_or_a_block_is_merged_back(ps12):
    """Mutations: (1) every closing block merged back into the unit before it; (2) the recorded count altered."""
    body, data, doc = ps12
    n = doc.numbered_paragraphs
    assert check_guidance_document(body, data, doc.scheme, doc.layout, n) == []
    # (1) merge each unnumbered closing unit back into the previous unit of its article, one at a time: each fails
    failures = 0
    for a_i, a in enumerate(data["articles"]):
        for k, q in enumerate(a["paragraphs"]):
            if k and q["number"] == "" and q["id"].split(".")[-1].startswith("u") and "\u2022" in a["paragraphs"][k - 1]["text"]:
                mutated = copy.deepcopy(data)
                prev = mutated["articles"][a_i]["paragraphs"][k - 1]
                prev["text"] = prev["text"] + " " + q["text"]
                del mutated["articles"][a_i]["paragraphs"][k]
                problems = check_guidance_document(body, mutated, doc.scheme, doc.layout, n)
                assert any("runs across the start of a closing block" in x for x in problems), (q["id"], problems[:2])
                failures += 1
                if failures == 12:
                    break
        if failures == 12:
            break
    assert failures == 12
    # (2) a recorded count that is not what the extractor counted
    forged = copy.deepcopy(data)
    forged["extraction"]["excluded"]["closing_blocks"] -= 1
    assert any("recorded exclusions" in x and "closing_blocks" in x for x in check_guidance_document(body, forged, doc.scheme, doc.layout, n))


def _unit_after(data, number):
    for a in data["articles"]:
        for k, q in enumerate(a["paragraphs"]):
            if q["number"] == number:
                return a, k, q, a["paragraphs"][k + 1]
    raise AssertionError(number)


def test_3_2_and_3_13_end_at_their_last_bullet_and_the_closing_paragraph_is_the_next_unit(ps12):
    """The two splits the review pinned by name (3.2: Chapter 3's list of requirements; 3.13: a feedback list), and the
    gate refuses either merged back."""
    body, data, doc = ps12
    n = doc.numbered_paragraphs
    a, k, p32, closing32 = _unit_after(data, "3.2")
    assert p32["text"].endswith("• operational risk K‑factors • exposure‑based K‑factors")
    assert "K‑CON" not in p32["text"]
    assert closing32["number"] == "" and closing32["text"] == "We cover the K‑factor for concentration risk (K‑CON) in Chapter 4."
    assert closing32["label"] == "Chapter 3 (unnumbered paragraph 1)" and closing32["id"].endswith(".u18")
    b, j, p313, closing313 = _unit_after(data, "3.13")
    assert p313["text"].endswith("with potential implications for UK competitiveness")
    assert "£750k PMR" not in p313["text"]
    assert closing313["number"] == "" and closing313["text"] == (
        "This feedback was particularly in relation to the £750k PMR for dealing as principal.")
    assert closing313["label"] == "PMR – CP25/42 (unnumbered paragraph 1)" and closing313["id"].endswith(".u20")
    for art, idx, prev, closing in ((a, k, p32, closing32), (b, j, p313, closing313)):
        mutated = copy.deepcopy(data)
        i = next(x for x, art2 in enumerate(mutated["articles"]) if art2["id"] == art["id"])
        mutated["articles"][i]["paragraphs"][idx]["text"] += " " + closing["text"]
        del mutated["articles"][i]["paragraphs"][idx + 1]
        problems = check_guidance_document(body, mutated, doc.scheme, doc.layout, n)
        assert any("runs across the start of a closing block" in x for x in problems), (prev["number"], problems[:2])


def test_a_dash_that_continues_a_sentence_is_not_a_bullet_so_no_closing_block_starts_mid_sentence(ps12):
    """A line that wraps to start with a parenthetical dash ("– particularly in light of ...") is not a list bullet:
    it used to open a phantom list, and the next line back at the paragraph's indent was recorded as a closing block
    and served as a unit that began mid-sentence (3.66, p38, p43: 81 recorded, three of them wrong)."""
    body, data, doc = ps12
    text = {q["id"]: q["text"] for a in data["articles"] for q in a["paragraphs"]}
    # 3.66: one unit, through "traditional markets with defined trading hours."
    assert ("application of AVAs – particularly in light of the characteristics of cryptoasset markets, which differ from "
            "traditional markets with defined trading hours.") in text["p3.66"]
    # p37-38 and p43: the sentence runs on across the line the phantom start cut
    assert any("we have calibrated the requirement at a level intended to remain effective across varying market conditions. "
               "On this basis, a 40% capital requirement" in t for t in text.values())
    assert any("such as repurchasing agreements or other cryptoasset lending and borrowing activities. "
               "Spot transactions are excluded regardless of the settlement" in t for t in text.values())
    # the guard: a recorded block start never begins lowercase, except a lettered label "a)" / "b)"
    starts = [body.lines[i] for i in body.block_starts]
    assert all(not ln[:1].islower() or re.match(r"[a-z]\) ", ln) for ln in starts), [ln[:40] for ln in starts if ln[:1].islower()]
    # and so no closing unit begins lowercase (the lettered labels aside)
    lower = [q["text"][:40] for a in data["articles"] for q in a["paragraphs"]
             if q["number"] == "" and ".u" in q["id"] and q["text"][:1].islower() and not re.match(r"[a-z]\) ", q["text"])]
    assert lower == []
    # the rule is in the extractor: with a dash that continues a sentence read as a bullet again (the old rule),
    # the three phantoms come back
    from sources.fca_guidance import extract as E

    real = E._dash_is_bullet
    E._dash_is_bullet = lambda after_list_line, prev_text: True  # every dash a bullet, as before
    try:
        loose = E.extract_body(PS12_FIXTURE, doc.layout)
    finally:
        E._dash_is_bullet = real
    assert len(loose.block_starts) == 81  # the three phantoms come back

