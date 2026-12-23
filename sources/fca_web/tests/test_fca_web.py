"""The reader and its check, on invented pages in the FCA site's markup (its pages are not redistributable)."""

import copy

import pytest

from sources.fca_web.check import problems
from sources.fca_web.documents import DOCUMENTS, resolve
from sources.fca_web.parse import UnknownMarkup, parse, text_sha256

CHART = ('{"title":{"text":"Figure 1: Widgets"},"xAxis":{"title":{"text":"Year"},"categories":["2024","2025"]},'
         '"series":[{"name":"Lost","data":[3,4.5]}]}').replace('"', "&quot;")
PAGE = f"""<html><head><script type="application/ld+json">{{"hasPart":[{{"@type":"Chapter","name":"What we found"}},
{{"@type":"Chapter","name":"Next steps"}}]}}</script></head><body><h1>Widgets: our findings</h1><p>Site menu</p>
<article class="content-main">
<section class="copy-highlighted component"><p>A summary.</p></section>
<div class="sidebar-jumplinks"><a class="sidebar-jumplinks__link">1. What we found</a></div>
<div class="chapter"><h2 class="chapter__title">1. What we found</h2><p>We saw that:&nbsp;</p>
<ul><li>one <a href="#">link</a>, kept<ul><li>nested</li></ul></li><li>two</li></ul>
<div class="tabs component"><div class="tabs__tablist"><a>Good</a></div>
<h2 class="tabs__accordion-heading">Good</h2><div class="tabs__tabpanel"><body><p>In the tab.</p></body></div></div>
<p>After the tab, before a heading.</p><div class="sub-chapter"><h3 class="sub-chapter__title">1.1. After the tab</h3>
<h3>Good practice</h3><table><tr><th>Term</th><th>Meaning</th></tr><tr><td>Firm</td><td><p>could:</p><ol><li>first</li>
<li>second</li></ol></td></tr></table>
<div class="graph component"><p class="toggle-chart">Chart</p><div data-chart="{CHART}"></div></div></div></div>
<div class="chapter"><h2 class="chapter__title">2. Next steps</h2><p>Write to us.</p></div>
</article><footer>Footer</footer></body></html>"""


def _units(page):
    return {u["label"]: u["text"] for a in page["articles"] for u in a["paragraphs"]}


def test_every_kind_of_block_is_served_under_its_headings():
    page = parse(PAGE)
    assert problems(PAGE, page) == []
    assert _units(page) == {
        "Opening text (unnumbered paragraph 1)": "A summary.",
        "1. What we found (unnumbered paragraph 1)": "We saw that:\n• one link, kept\n– nested\n• two",
        "1. What we found > Good (unnumbered paragraph 1)": "In the tab.",
        # what follows a tab group is not inside its last tab
        "1. What we found (continued) (unnumbered paragraph 1)": "After the tab, before a heading.",
        # the page gives a sub-chapter and a heading in its text the same tag; the text's heading is below it
        "1. What we found > 1.1. After the tab > Good practice (table 1)": "Term | Meaning\nFirm | could: 1. first 2. second",
        "1. What we found > 1.1. After the tab > Good practice (chart data 2)": "Figure 1: Widgets\nYear | Lost\n2024 | 3\n2025 | 4.5",
        "2. Next steps (unnumbered paragraph 1)": "Write to us."}


@pytest.mark.parametrize("damage", ["drop", "word", "order", "heading"])
def test_the_check_catches_lost_changed_and_misplaced_text(damage):
    page = copy.deepcopy(parse(PAGE))
    chapter = next(a for a in page["articles"] if a["title"] == "What we found")
    if damage == "drop":
        chapter["paragraphs"].clear()
    elif damage == "word":
        chapter["paragraphs"][0]["text"] = chapter["paragraphs"][0]["text"].replace(", kept", "")
    elif damage == "order":
        page["articles"].reverse()
    else:
        chapter["title"] = "What we did"
    assert problems(PAGE, page)


@pytest.mark.parametrize("new", ['<div class="quiz component"><p>x</p></div>', "<video>x</video>"])
def test_markup_it_has_not_met_stops_the_page(new):
    with pytest.raises(UnknownMarkup):
        parse(PAGE.replace("<p>Write to us.</p>", new))


def test_an_error_page_is_refused_and_the_text_hash_ignores_scripts():
    with pytest.raises(UnknownMarkup):
        parse("<html><h1>Just a moment...</h1></html>")
    assert text_sha256(parse(PAGE)) == text_sha256(parse(PAGE.replace("<p>Write", "<script>1</script><p>Write")))


def test_a_page_resolves_by_slug_reference_and_address():
    for doc in DOCUMENTS.values():
        assert resolve(doc.slug) is resolve(doc.reference.upper()) is resolve(doc.url) is doc


def test_a_page_that_fails_the_check_never_replaces_the_served_copy(tmp_path, monkeypatch):
    from sources.fca_web import ingest as module

    slug = next(iter(DOCUMENTS))
    monkeypatch.setattr(module, "SOURCE_DIR", tmp_path / "source")
    monkeypatch.setattr(module, "OUTPUT_DIR", tmp_path / "out")
    source = tmp_path / "source" / "fca_web" / f"{slug}.html"
    source.parent.mkdir(parents=True)
    source.write_text(PAGE, encoding="utf-8")
    assert module.ingest(slug)["status"] == "ok"
    served = tmp_path / "out" / "guidance" / "fca_web" / f"{slug}.json"
    good = served.read_bytes()
    monkeypatch.setattr(module, "problems", lambda html, data: ["a word is missing"])
    result = module.ingest(slug)
    assert result["status"] == "incomplete" and result["kept_existing"] is True
    assert served.read_bytes() == good and (served.parent / "_failed" / served.name).exists()
