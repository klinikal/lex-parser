"""Annex fixtures — three genuinely distinct structures found in real MiCA
HTML (not assumed), see sources/eu/annexes.py's module docstring.
"""

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.annexes import parse_annexes, roman_to_int
from sources.eu.core import load

MICA_HTML = "source_documents/mica.html"


@pytest.fixture(scope="module")
def annexes():
    return {a.roman: a for a in parse_annexes(load(require_source_document(MICA_HTML)))}


def test_roman_to_int():
    assert roman_to_int("I") == 1
    assert roman_to_int("IV") == 4
    assert roman_to_int("VI") == 6


def test_all_six_annexes_found(annexes):
    assert set(annexes) == {"I", "II", "III", "IV", "V", "VI"}


def test_annex_i_parts_and_items(annexes):
    """Annex I/II/III: title + "Part A/B/C" headers + numbered ("N.") items."""
    annex_i = annexes["I"]
    assert annex_i.title.startswith("DISCLOSURE ITEMS FOR THE CRYPTO-ASSET WHITE PAPER")
    assert len(annex_i.parts) == 9
    part_a = annex_i.parts[0]
    assert part_a.title.startswith("Part A:")
    assert part_a.items[0].key == "1"
    assert part_a.items[0].text == "Name;"


def test_annex_iv_is_a_literal_data_table(annexes):
    """Annex IV: a minimum-capital-by-service-class table, not a list of items."""
    annex_iv = annexes["IV"]
    assert annex_iv.parts == []
    assert annex_iv.data_table is not None
    assert len(annex_iv.data_table) == 4  # header row + 3 classes
    assert annex_iv.data_table[0][0] == "Crypto-asset service providers"
    assert annex_iv.data_table[1][0] == "Class 1"
    assert "EUR 50 000" in annex_iv.data_table[1][2]


def test_annex_v_infringement_list_span_content(annexes):
    """Annex V/VI: 3-cell rows (blank spacer + number + content-as-<span>)."""
    annex_v = annexes["V"]
    assert len(annex_v.parts) == 1
    items = annex_v.parts[0].items
    assert len(items) == 87
    assert items[0].key == "1"
    assert items[0].text.startswith("The issuer infringes Article 22(1)")
    assert items[-1].key == "87"


def test_annex_wrapper_div_form_text_is_kept():
    """32025R1126 Annex I prints its application form inside
    <div class="oj-enumeration-spacing"> wrappers: tick-box options and the
    certification sentence were silently dropped."""
    soup = load(require_source_document("source_documents/secondary/32025R1126.html"))
    annex = {a.roman: a for a in parse_annexes(soup)}["I"]
    text = " ".join(
        [part.trailing_text for part in annex.parts]
        + [item.text for part in annex.parts for item in part.items]
    )
    assert "Type of application (tick the relevant box)" in text
    assert "\u2610 First authorisation to offer to the public" in text
    assert "We certify that the information provided in this application is true" in text
