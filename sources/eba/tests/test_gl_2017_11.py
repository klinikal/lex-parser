"""EBA/GL/2017/11 (internal governance, repealed) against the real PDF.

The predecessor of EBA/GL/2021/05: the same template, so it is the check that
the scheme generalises. What it adds: a REPEALED status with the document that
replaced it, and two spacing defects only the independent comparison saw
("institution’ s", "on - and off-balance-sheet").
"""

import re
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2017-11.pdf"
DOC = DOCUMENTS["eba-gl-2017-11"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


def _all_text(data):
    out = []

    def walk(n):
        out.append(n.get("text", ""))
        for c in n.get("points", []) + n.get("sub_points", []):
            walk(c)

    for a in data["articles"]:
        for p in a["paragraphs"]:
            walk(p)
    return " ".join(out)


def test_lifecycle_records_that_it_was_repealed_and_by_what(built):
    data, _ = built
    life = data["document"]["lifecycle"]
    assert life["status"] == "repealed" and life["superseded_by"] == ["EBA/GL/2021/05"]
    assert life["applies_from"] == "2018-06-30" and life["supersedes"] == []
    # the registry is where a person records it; the other guidelines stay empty
    assert DOCUMENTS["eba-gl-2021-05"].superseded_by == ()


def test_apostrophe_and_suspended_hyphen_spacing_repaired_in_real_text(built):
    text = _all_text(built[0])
    assert "institution’s overall structure" in text and "arm’s length" in text
    assert not re.search(r"’ s\b", text)
    assert "encompass on- and off-balance-sheet risks" in text
