"""Cross-check a parsed Dutch document against wetten.overheid.nl's own rendering.

The BWB toestand XML and the website's page come from different pipelines for the same consolidation, so an
article whose word sequence agrees in both is evidence that neither our walker nor the export dropped, added
or reordered words. The page is `https://wetten.overheid.nl/<BWBR>/<geldigheid_start>`: the toestand that
`document.toestand` records (a bare today's date is an error page; the date must be one a toestand starts on).

The site did not challenge a visible Chrome (2026-12-19); it does refuse scripted fetches by policy, so the page
is read the same way as the Canadian one (common/headed_fetch.py: visible Chrome, one page, cached, never
committed). Cached pages live under source_documents/nl/ as `<BWBR>.fulltext.html` plus `.fulltext.meta.json`.

Usage:  .venv/bin/python -m sources.nl.verify_html [--browser] [--force] [BWBR ...]
"""

import hashlib
import json
import re
import sys
from datetime import datetime, timezone

from common.atomic import write_bytes_atomic, write_json_atomic
from sources.nl.fetch import NL_SOURCE_DIR

BASE = "https://wetten.overheid.nl"
_WORD = re.compile(r"\w+")
_BLOCKS = ("p", "li", "dt", "dd", "div", "ul", "ol", "dl", "td", "th", "tr", "table", "h1", "h2", "h3", "h4",
           "h5", "h6", "section", "header", "caption")


def page_url(data):
    t = data["document"]["toestand"]
    return f"{BASE}/{data['document']['bwbr']}/{t['geldigheid_start'] or t['valid_from']}"


def html_path(bwbr):
    return NL_SOURCE_DIR / f"{bwbr}.fulltext.html"


def meta_path(bwbr):
    return NL_SOURCE_DIR / f"{bwbr}.fulltext.meta.json"


def _looks_like_document(html: str) -> bool:
    return 'class="artikel"' in html and "Geldend van" in html


def fetch_html_browser(items, force=False):
    """`items` is [(bwbr, url)]. Visible Chrome, one page at a time, cached; returns {bwbr: path}."""
    from common.headed_fetch import HeadedBrowser

    todo = [(b, u) for b, u in items if force or not (html_path(b).exists() and meta_path(b).exists())]
    if todo:
        with HeadedBrowser("wetten") as browser:
            for bwbr, url in todo:
                html = browser.get(url, _looks_like_document)
                payload = html.encode("utf-8")
                write_bytes_atomic(html_path(bwbr), payload)
                write_json_atomic(
                    meta_path(bwbr),
                    {"url": url, "how": "fetched in a visible Chrome", "sha256": hashlib.sha256(payload).hexdigest(),
                     "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return {b: html_path(b) for b, _u in items}


def words(*texts):
    return tuple(w for t in texts if t for w in _WORD.findall(t.lower()))


def _soup(html):
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def _text(node):
    """Text of a node as the browser shows it: inline elements join, block boundaries are word breaks."""
    from bs4 import NavigableString

    parts, last = [], None
    for string in node.descendants:
        if not isinstance(string, NavigableString) or string.parent.name in ("script", "style"):
            continue
        if string.find_parent(class_="visually-hidden") is not None:
            continue
        block = string.find_parent(_BLOCKS)
        if last is not None and block is not last:
            parts.append(" ")
        parts.append(str(string))
        last = block
    return "".join(parts)


# Words the PAGE adds around the XML's text (a rendering difference, counted in `report["normalised"]`):
_REPEAL = re.compile(r"\[Vervallen per \d\d-\d\d-\d{4}\]")  # date comes from the article's metadata
_PAGE_ADDS = {
    "editorial label": (re.compile(r"\[Red: "), "["),  # <redactie> is shown as "[Red: ...]"
    "heading abbreviation": (re.compile(r"^\s*Art\. "), "Artikel "),  # "Art. 2:124b" for "Artikel 2:124b"
}
WITHHELD = "dit onderdeel is nog niet in werking getreden"  # what the page prints for a not-yet-in-force article


def html_articles(html: str, notes=None) -> dict:
    """{article number: [word sequence, ...]} for each `div.artikel[id]` (the outer container; the page nests an
    inner header div of the same class); a number that repeats keeps its page order. Chrome is not text: the
    action list (permalink, compare, print) and the status notices the page prints under the heading
    ("[Toekomstige wijziging(en) voorzien met ingang van ...]", "[Treedt in werking per ...]", "[Tekst zonder
    datum inwerkingtreding ...]", "[Vervalt op ...]"; derived from amendment metadata, not from the text).
    "[Vervallen per <date>]" is the repealed article's own text with a date added. `notes` counts what was
    removed or normalised."""
    out = {}

    def note(name, n=1):
        if notes is not None and n:
            notes[name] = notes.get(name, 0) + n

    for art in _soup(html).find_all("div", class_="artikel"):
        if not art.get("id"):
            continue
        for chrome in art.find_all("ul", attrs={"role": "list"}):
            chrome.extract()
        header = art.find("div", class_="article__header--law")
        for para in (header.find_all("p") if header else []):
            if _REPEAL.search(para.get_text()):
                note("repeal date")
                para.string = "[Vervallen]"
            else:
                note("status notice under the heading")
                para.extract()
        # "Hoofdstuk6_Artikel43" -> "43"; a repeated number is "38n_1", "38n_2" on the page (a heading may read "Art. 2:124b")
        number = re.sub(r"_\d+$", "", re.sub(r"^.*?Artikel", "", art["id"]))
        text = _text(art)
        for name, (pattern, replacement) in _PAGE_ADDS.items():
            text, n = pattern.subn(replacement, text)
            note(name, n)
        out.setdefault(number, []).append(words(text))
    return out


def served_words(article) -> tuple:
    out = [f"Artikel {article['number'].rstrip('*')}", article.get("title")]

    def walk(node):
        out.extend([node.get("number") or node.get("key"), node.get("title"), node.get("text")])
        for sub in node.get("points", []) + node.get("sub_points", []):
            walk(sub)
        out.append(node.get("trailing_text"))

    for paragraph in article["paragraphs"]:
        walk(paragraph)
    out.append(article.get("trailing_text"))
    return words(*out)


def pending_labels(xml_path):
    """Lower-cased labels of the articles the toestand marks `status="nogniet"` (not yet in force)."""
    import xml.etree.ElementTree as ET

    return {(el.get("label") or "").lower() for el in ET.parse(xml_path).getroot().iter("artikel")
            if el.get("status") == "nogniet"}


def compare(data, html, pending=frozenset()) -> dict:
    """Per-article comparison. `mismatches`: (label, first differing word, served, html, kind). Articles that
    share a number are matched in document order (a trailing `*` on our number marks a repeat). A
    not-yet-in-force article (`pending`) that the page withholds (a placeholder, or no body at all) is counted
    in `withheld`, not as a mismatch: that is a documented difference, not an error."""
    normalised = {}
    page = html_articles(html, normalised)
    taken = {}
    mismatches, compared, missing, withheld = [], 0, [], []
    for article in data["articles"]:
        key = article["number"].rstrip("*")
        n = taken.get(key, 0)
        candidates = page.get(key, [])
        if n >= len(candidates):
            (withheld if article["label"].lower().rstrip("*") in pending or article["label"].lower() in pending else missing).append(article["label"])
            continue
        taken[key] = n + 1
        want = candidates[n]
        got = served_words(article)
        if got == want:
            compared += 1
        elif WITHHELD in " ".join(want) and article["label"].lower() in pending:
            withheld.append(article["label"])
        else:
            compared += 1
            at = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
            kind = "reordered" if sorted(got) == sorted(want) else "different"
            mismatches.append((article["label"], at, " ".join(got[max(0, at - 3):at + 5]),
                               " ".join(want[max(0, at - 3):at + 5]), kind))
    extra = [number for number, found in page.items() for _ in found[taken.get(number, 0):]]
    return {"compared": compared, "mismatches": mismatches, "not_in_html": missing, "only_in_html": extra,
            "withheld": withheld, "normalised": normalised}


def dates(data, html) -> dict:
    text = " ".join(_soup(html).get_text(" ").split())
    return {"xml_toestand": data["document"]["toestand"]["geldigheid_start"],
            "html_says": re.findall(r"Geldend van [\d-]+ t/m [\w-]+", text)[:1]}


def main(argv):
    from sources.nl import export

    wanted = [a for a in argv if not a.startswith("--")]
    datas = {}
    for xml in sorted(NL_SOURCE_DIR.glob("BWBR*.xml")):
        if wanted and xml.stem not in wanted:
            continue
        datas[xml.stem] = export.to_json(xml)
    if "--browser" in argv:
        fetch_html_browser([(b, page_url(d)) for b, d in datas.items()], force="--force" in argv)
    code = 0
    for bwbr, data in datas.items():
        if not html_path(bwbr).exists():
            print(f"NO HTML  {bwbr}: nothing cached at {html_path(bwbr).name}")
            code = 2
            continue
        html = html_path(bwbr).read_text(encoding="utf-8", errors="replace")
        report = compare(data, html, pending_labels(NL_SOURCE_DIR / f"{bwbr}.xml"))
        print(f"{bwbr}: {report['compared']} articles compared, {len(report['mismatches'])} mismatches, "
              f"{len(report['not_in_html'])} not in the page, {len(report['only_in_html'])} only in the page, {len(report['withheld'])} not-yet-in-force articles the page withholds; normalised {report['normalised']}; {dates(data, html)}")
        for label, at, got, want, kind in report["mismatches"]:
            print(f"   [{kind}] {label} @word {at}: served {got!r} / html {want!r}")
        code = code or int(bool(report["mismatches"]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
