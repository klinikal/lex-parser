"""FCG good/poor-practice boxes that run over a page break are one list (`FcaLayout.repeated_box_headers`).

A box continued on the next page repeats its two column headings there and goes on with the text of the item it cut. The
repeated headings are furniture (counted and declared), the cut item is rejoined, and each column is read through."""

import re

from sources.fca_guidance.tests.conftest import built


def _text(data, number):
    return next(p["text"] for a in data["articles"] for p in a["paragraphs"] if p["number"] == number)


def test_an_item_cut_by_a_page_break_is_rejoined_and_the_headings_do_not_repeat():
    body, data, doc = built("fca-fcg")
    t = _text(data, "3.2.5")
    # p45 ends "... by using an automated" / p46 goes on "system to monitor transactions" (it used to be read
    # "using an automated Examples of poor practice • The firm fails ... Examples of good practice system to monitor")
    assert "by using an automated system to monitor transactions" in t
    # the box in 3.2.5A runs over pages 45-46 yet has one heading per column, and the good column is read through
    # (its last item, on p46) before the poor one starts
    u = _text(data, "3.2.5A")
    assert len(re.findall(r"Examples of good practice", u)) <= 1 and len(re.findall(r"Examples of poor practice", u)) == 1
    assert u.index("interpretable model can be maintained") < u.index("Examples of poor practice")
    assert "a review is performed to learn how monitoring methods could be improved to lessen the risk of recurrence" in u


def test_the_repeated_headings_are_counted_and_declared_not_lost():
    body, data, doc = built("fca-fcg")
    assert body.exclusions["repeated_box_headers"] == doc.layout.repeated_box_headers == 106
    # they are the page's furniture, so the per-page letters check still accounts for them
    assert sum(t in ("Examples of good practice", "Examples of poor practice") for ls in body.furniture.values() for t in ls) == 106


# ---- every item of every box, read independently from pdftotext -bbox --------------------------------------------------

import subprocess
import xml.etree.ElementTree as ET

import pytest

from sources.fca_guidance.tests.conftest import fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents


def _bbox_pages(first, last):
    out = subprocess.run(["pdftotext", "-bbox", "-f", str(first), "-l", str(last), str(fixture_pdf("fca-fcg")), "-"],
                         capture_output=True, text=True, check=True).stdout
    root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", out).replace('xmlns="http://www.w3.org/1999/xhtml"', ""))
    for pg in root.iter("page"):
        yield [(float(w.get("xMin")), float(w.get("yMin")), float(w.get("xMax")), w.text or "") for w in pg.iter("word")]


def _clean(text):
    return "".join(c for c in text if c.isalnum())


def _boxes_from_geometry(first=4, last=137):
    """[{col: [item strings]}] over the document, in order. A box's columns are the two clusters of its own bullets (the
    heading of the second can be set in from them); an item is the words right of its bullet, down to the next bullet of
    its column; words under the repeated headings and above the first bullet go on the item the page before cut."""
    boxes, open_box = [], None
    for pageno, words in zip(range(first, last + 1), _bbox_pages(first, last)):
        heads = [(i, w) for i, w in enumerate(words) if w[3] == "Examples" and [x[3] for x in words[i:i + 4]] == ["Examples", "of", "good", "practice"]]
        used_open = False
        words = [w for w in words]
        for h_i, (_, hy, _, _) in [(i, (0, w[1], 0, 0)) for i, w in heads]:
            hx = words[h_i][0]
            body_words = [w for w in words if w[1] > hy + 8 and w[1] < 790]
            # (box text is right of the good column's bullets, which sit under the good heading; prose is left of them)
            bullets = sorted(w for w in body_words if w[3] == "•" and w[0] >= hx - 2)
            # the PDF prints some bullets twice on one line ("• • The firm's"): one item, one bullet
            bullets = [b for b in bullets if not any(a is not b and abs(a[1] - b[1]) < 2 and 0 < b[0] - a[0] < 130 for a in bullets)]
            # ... and a bullet with no text beside it (an empty cell's) is no item
            bullets = [b for b in bullets if any(0 < w[0] - b[0] < 140 and abs(w[1] - b[1]) < 4 and w[3] != "•" for w in body_words)]
            # extent: down to the first word left of the first bullet column (the prose under the box), if any
            if not bullets:
                continue
            below_prose = [w for w in body_words if w[0] < hx - 2 and w[1] > hy + 8]
            end_y = min((w[1] for w in below_prose), default=790)
            bullets = [b for b in bullets if b[1] < end_y]
            xs = sorted({round(b[0]) for b in bullets})
            cols = []
            for x in xs:
                if not cols or x - cols[-1] > 40:
                    cols.append(x)
            assert len(cols) <= 2, (pageno, cols)
            # a column is the good one if its bullets sit under the good heading, the poor one otherwise (a page may carry
            # only one column's bullets)
            edges = {(0 if abs(c - hx) < 40 else 1): float(c) for c in cols}
            px = next((w[0] for w in words if w[3] == "Examples" and abs(w[1] - hy) < 2 and w[0] > hx + 50), hx + 190)
            box_words = [w for w in body_words if w[1] < end_y]
            continuing = open_box is not None and not used_open and hy < 120
            box = open_box if continuing else {0: [], 1: [], "pages": []}
            used_open = used_open or continuing
            known = box.setdefault("edges", {})  # the columns' bullets as an earlier page of the box showed them
            known.update(edges)
            edges_all = dict(known)
            for c in (0, 1):
                if c not in edges and not (continuing and edges):
                    continue
                edge = edges.get(c, 1e9 if c else hx)
                lower = edge - 3 if c in edges else (edges_all[1] - 3 if c == 1 and 1 in edges_all else px - 5 if c == 1 else hx - 3)
                upper = edges[1] - 3 if (c == 0 and 1 in edges) else (edges_all[1] - 3 if c == 0 and 1 in edges_all else px - 5 if c == 0 else 1e9)
                mine = [w for w in box_words if lower <= w[0] < upper and w[3] != "•"]
                cb = sorted(b for b in bullets if c in edges and abs(b[0] - edge) < 4)
                ys = [b[1] for b in cb]
                head = [w for w in mine if w[1] < (ys[0] - 1 if ys else 1e9)]
                if head and box[c]:
                    box[c][-1] += _clean("".join(w[3] for w in sorted(head, key=lambda w: (round(w[1]), w[0]))))
                for k, b in enumerate(cb):
                    nxt = ys[k + 1] - 1 if k + 1 < len(ys) else 1e9
                    item = [w for w in mine if b[1] - 1 <= w[1] < nxt]
                    box[c].append(_clean("".join(w[3] for w in sorted(item, key=lambda w: (round(w[1]), w[0])))))
            box["pages"].append(pageno)
            if not continuing:
                boxes.append(box)
            open_box = box if max((b[1] for b in bullets), default=0) > 0 and end_y >= 780 else None
    return boxes


def _served_boxes(data):
    """The same boxes as the output serves them: after each column heading, the items opened by "•"."""
    boxes, box, col = [], None, None
    for a in data["articles"]:
        for p in a["paragraphs"]:
            toks = p["text"].split()
            i = 0
            while i < len(toks):
                if toks[i:i + 4] == ["Examples", "of", "good", "practice"]:
                    box, col = {0: [], 1: []}, 0
                    boxes.append(box)
                    i += 4
                elif toks[i:i + 4] == ["Examples", "of", "poor", "practice"] and box is not None:
                    col = 1
                    i += 4
                elif toks[i] == "•" and box is not None:
                    box[col].append("")
                    i += 1
                elif box is not None and box[col]:
                    box[col][-1] += _clean(toks[i])
                    i += 1
                else:
                    i += 1
            box, col = None, None  # a box does not run into the next unit
    return boxes


def test_every_item_of_every_box_is_whole_and_in_its_own_column():
    body, data, doc = built("fca-fcg")
    geometry, served = _boxes_from_geometry(), _served_boxes(data)
    assert len(geometry) == len(served), (len(geometry), len(served))
    checked = 0
    for g, s in zip(geometry, served):
        for c in (0, 1):
            assert len(s[c]) == len(g[c]), (g["pages"], c, len(g[c]), len(s[c]), [x[:30] for x in s[c]])
            for a, b in zip(g[c], s[c]):
                # the box's last item may be followed in the unit by the prose that comes after the box
                assert b == a or b.startswith(a), (g["pages"], c, a[:50], b[:50])
                checked += 1
    assert checked > 300
    # one item, one bullet, before its first word: no bullet is served on its own or doubled
    assert not [b for b in served for c in (0, 1) for x in b[c] if x == ""]
    texts = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    assert not re.search(r"•\s*•|•\s+(?:Examples of (?:good|poor) practice)", texts)
    print("items checked", checked)
