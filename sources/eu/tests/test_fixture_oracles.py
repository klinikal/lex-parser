"""Committed regression oracles for source-independent EU parser coverage."""

import json
from pathlib import Path

import pytest

from sources.eu.core import load, parse_articles
from sources.eu.export import to_json


FIXTURES = Path(__file__).parent / "fixtures"

# Explicit, not globbed. A glob silently shrinks the suite when a fixture
# pair is deleted — the parametrisation just gets shorter and the run stays
# green, so coverage can be removed without anything going red. Naming them
# here means a missing pair fails. Adding a fixture means adding its name.
ORACLE_NAMES = (
    "annex_labels",
    "annex_parts_items",
    "annex_pretitle",
    "annex_wrapper_form",
    "bare_letter_keys",
    "bridging_text_nested",
    "consolidated_4mld",
    "duplicate_point_ids",
    "formula_table",
    "infringement_list",
    "lettered_points",
    "literal_data_table",
    "multi_p_recital",
    "subtitle_lines",
    "trailing_text",
    "unnumbered_annex",
    "wrapper_div_statement",
    "wrapper_div_unnumbered_article",
)


def test_every_committed_fixture_is_named_in_oracle_names():
    """The other direction: a fixture added to the directory but not listed
    above would never run. Keeps the explicit list honest."""
    on_disk = sorted(
        path.stem.removesuffix(".expected") for path in FIXTURES.glob("*.expected.json")
    )
    assert on_disk == sorted(ORACLE_NAMES)


@pytest.mark.parametrize("name", ORACLE_NAMES)
def test_fixture_oracle(name):
    expected_path = FIXTURES / f"{name}.expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))

    assert to_json(FIXTURES / f"{name}.html") == expected


def test_closing_prose_outside_numbered_paragraph_belongs_to_article():
    soup = load(FIXTURES / "trailing_text.html")
    article = soup.find(id="art_32")
    paragraph = soup.find(id="032.004")
    original, = parse_articles(soup)
    # Move the real closing sentence one level out, keeping the words in order.
    article.append(paragraph.find_all("p", recursive=False)[-1].extract())

    parsed, = parse_articles(soup)
    assert parsed.trailing_text == original.paragraphs[0].trailing_text != ""
    assert parsed.paragraphs[0].trailing_text == ""
    assert parsed.paragraphs[0].text == original.paragraphs[0].text
    assert parsed.paragraphs[0].points == original.paragraphs[0].points
