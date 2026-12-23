"""Cross-check a parsed Canadian document against Justice Canada's own HTML rendering.

The XML (laws-lois-xml) and the website's full-text page
(https://laws-lois.justice.gc.ca/eng/acts/B-1.01/FullText.html, .../regulations/SOR-2002-184/FullText.html)
come from different publishing pipelines for the same consolidation, so a section whose word sequence
agrees in both is evidence that neither our walker nor the XML export dropped, added or reordered words.

STATUS: laws-lois.justice.gc.ca answers scripted clients with a Cloudflare managed challenge ("Security
Check", HTTP 403; retried after 60s, still refused; the project's EUR-Lex approach of solving a bot
challenge in a headless browser was deliberately NOT applied to a site that has not invited it). `fetch_html`
therefore raises `HtmlBlocked` and nothing has been verified against a live page yet. A page saved from a
normal browser (File > Save as, "HTML only") can be placed with `place_html`, and `html_sections` is written
for the site's `id="s-<section number>"` anchors but has NOT been run against a real page: the first run on
a real file must be read, not trusted (the report lists sections only on one side, which is how an anchor
mismatch shows up). Cached pages live under source_documents/ca/ and are never committed.

Usage:  .venv/bin/python -m sources.ca.verify_html [--fetch] [document_id ...]
"""

import hashlib
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from common.atomic import write_bytes_atomic, write_json_atomic
from sources.ca.fetch import CA_SOURCE_DIR, FetchFailed
from sources.ca.resolve import document_id_for_stem, stem

BASE = "https://laws-lois.justice.gc.ca"
_WORD = re.compile(r"\w+")
_ANCHOR = re.compile(r"^s-([\w.]+)$")  # "s-257_to_264" is the repealed range "257 to 264"


class HtmlBlocked(FetchFailed):
    """The site served a bot challenge (or any non-document page) instead of the full text."""


def full_text_url(document_id, kind):
    folder = "acts" if kind == "act" else "regulations"
    return f"{BASE}/eng/{folder}/{stem(document_id)}/FullText.html"


def html_path(document_id):
    return CA_SOURCE_DIR / f"{stem(document_id)}.fulltext.html"


def meta_path(document_id):
    return CA_SOURCE_DIR / f"{stem(document_id)}.fulltext.meta.json"


def _looks_like_document(payload: bytes) -> bool:
    head = payload[:200_000].decode("utf-8", "replace")
    challenged = "_cf_chl_opt" in head or "challenge-platform" in head or "Security Check" in head
    return not challenged and 'id="s-' in head


def _record(document_id, url, payload, how):
    write_bytes_atomic(html_path(document_id), payload)
    write_json_atomic(
        meta_path(document_id),
        {"url": url, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "how": how,
         "sha256": hashlib.sha256(payload).hexdigest()},
    )
    return html_path(document_id)


def fetch_html(document_id, kind, force=False):
    path = html_path(document_id)
    if path.exists() and meta_path(document_id).exists() and not force:
        return path
    url = full_text_url(document_id, kind)
    request = urllib.request.Request(url, headers={"User-Agent": "lex-parser/0.2"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
    except urllib.error.HTTPError as error:
        body = error.read() if hasattr(error, "read") else b""
        why = "a bot challenge" if b"_cf_chl_opt" in body else f"HTTP {error.code}"
        raise HtmlBlocked(f"{url} refused scripted access ({why}); save the page from a browser and use place_html") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{url} could not be reached: {error.reason}") from error
    if not _looks_like_document(payload):
        raise HtmlBlocked(f"{url} did not return the full-text page")
    return _record(document_id, url, payload, "fetched")


def fetch_html_browser(documents, force=False):
    """Fetch the full-text pages in a visible Chrome (common/headed_fetch.py), one at a time, cached.
    `documents` is [(document_id, kind)]. Returns {document_id: path}; a page a person must click through
    on first load is waited for."""
    from common.headed_fetch import HeadedBrowser, StillBlocked

    todo = [(d, k) for d, k in documents if force or not (html_path(d).exists() and meta_path(d).exists())]
    if todo:
        with HeadedBrowser("laws-lois") as browser:
            for document_id, kind in todo:
                url = full_text_url(document_id, kind)
                try:
                    html = browser.get(url, lambda h: _looks_like_document(h.encode("utf-8")))
                except StillBlocked as error:  # nobody clicked the check: report it, carry on with the next page
                    print(f"BLOCKED  {document_id}: {error}")
                    continue
                _record(document_id, url, html.encode("utf-8"), "fetched in a visible Chrome")
    return {d: html_path(d) for d, _k in documents}


def place_html(document_id, kind, source_file):
    """Cache a page the user saved from a browser (the page's own URL is recorded)."""
    payload = Path(source_file).read_bytes()
    if not _looks_like_document(payload):
        raise HtmlBlocked(f"{source_file} is not the Justice Laws full-text page")
    shutil.copyfile(source_file, html_path(document_id))
    return _record(document_id, full_text_url(document_id, kind), payload, "placed by hand")


def words(*texts):
    return tuple(w for t in texts if t for w in _WORD.findall(t.lower()))


_BLOCKS = ("p", "li", "dt", "dd", "div", "ul", "dl", "td", "th", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6",
           "section", "header", "caption")


def html_sections(html: str, known: set) -> dict:
    """{section number: word sequence} read from the page's `#docCont`.

    The real markup (Bank Act, PCMLTFA): a section starts at `<a class="sectionLabel" id="s-<number>">` (inside
    `<p class="Section">`, or `<ul class="Section"><li class="Subsection">` when the first subsection carries a
    "Definition of ..." heading); its marginal note is the `<p class="MarginalNote...">` just BEFORE that
    element, so it is attached forward; the section runs to the next section anchor or any heading
    (`id="h-..."`: Part, Subheading, Schedule). The "Marginal note:" label is a hidden span (`wb-invisible`).
    Text inside one block element is joined as the browser shows it (`a<span>bona fide</span>` reads
    "abona fide"); block boundaries are word breaks."""
    from bs4 import NavigableString, Tag

    soup = _soup(html)
    root = soup.find(id="docCont") or soup
    pieces, current, forward = {}, None, {}
    for node in root.descendants:
        if isinstance(node, Tag):
            classes = node.get("class") or []
            if any(c.startswith("MarginalNote") for c in classes):
                nxt = node.find_next_sibling()
                anchor = nxt.find("a", class_="sectionLabel") if nxt is not None and "Section" in (nxt.get("class") or []) else None
                if anchor is not None and _ANCHOR.match(anchor.get("id") or ""):
                    forward[id(node)] = _ANCHOR.match(anchor["id"]).group(1).replace("_", " ")
            ident = node.get("id") or ""
            found = _ANCHOR.match(ident) if node.name == "a" else None
            number = found.group(1).replace("_", " ") if found else None
            if found and number in known:
                current = number
                pieces.setdefault(current, [])
            elif ident.startswith("h-") or found:  # a heading, or a section the parse does not carry as one
                current = None
        elif isinstance(node, NavigableString):
            if node.parent.name in ("script", "style") or node.find_parent(class_="wb-invisible"):
                continue
            term = node.find_parent("dt")
            if term is not None and "Definition" in (term.parent.get("class") or []):
                continue  # the page prints each defined term twice (heading + body)
            if node.strip().lower() == "previous version" and node.parent.name == "a":  # link beside a note
                continue
            note = node.find_parent(class_=lambda c: c and c.startswith("MarginalNote"))
            target = forward.get(id(note)) if note is not None else None
            target = target if target in known else current
            if target is not None:
                block = node.find_parent(_BLOCKS)
                pieces.setdefault(target, []).append((id(block), str(node)))
    sections = {}
    for number, parts in pieces.items():
        text, last = [], None
        for block, string in parts:
            if last is not None and block != last:
                text.append(" ")
            text.append(string)
            last = block
        sections[number] = tuple(_WORD.findall("".join(text).lower()))
    return sections


def _soup(html):
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def served_words(article) -> tuple:
    """The article's words as the page prints them: marginal note, number, body in order, historical notes."""
    out = [article.get("title"), article.get("number")]

    def walk(node):
        # the page prints a subsection's marginal note before its number
        out.extend([node.get("title"), node.get("number") or node.get("key"), node.get("text")])
        between = {}
        for item in node.get("interstitial", []):  # printed between two items: served there, not after the list
            between.setdefault(item["after"], []).append(item["text"])
        for sub in node.get("points", []) + node.get("sub_points", []):
            walk(sub)
            out.extend(between.get(sub["id"], []))
        out.append(node.get("trailing_text"))

    for paragraph in article["paragraphs"]:
        walk(paragraph)
    out.append(article.get("trailing_text"))
    for node in [article] + article["paragraphs"]:
        out.extend(a.get("note") for a in node.get("amendments", []))
    return words(*out)


def compare(data, html) -> dict:
    """Per-section comparison. `mismatches` is a list of (section, first differing word index, served, html, kind);
    kind is "reordered" (same words, different order) or "different"."""
    known = {a["number"] for a in data["articles"]}
    page = html_sections(html, known)
    mismatches, compared = [], 0
    for article in data["articles"]:
        want = page.get(article["number"])
        if want is None:
            continue
        compared += 1
        got = served_words(article)
        if got != want:
            at = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
            kind = "reordered" if sorted(got) == sorted(want) else "different"
            mismatches.append((article["label"], at, " ".join(got[max(0, at - 3):at + 5]),
                               " ".join(want[max(0, at - 3):at + 5]), kind))
    return {
        "compared": compared,
        "mismatches": mismatches,
        "not_in_html": [a["label"] for a in data["articles"] if a["number"] not in page],
    }


def dates(data, html) -> dict:
    """The XML's own consolidation dates and what the page says ("Act current to 2026-11-29 and last amended on
    2026-10-16"; a regulation's line reads "Regulations current to ...")."""
    text = " ".join(_soup(html).get_text(" ").split())
    found = re.findall(r"(?:Act|Regulations?) current to (\d{4}-\d{2}-\d{2})(?: and last amended on (\d{4}-\d{2}-\d{2}))?", text)
    found = [{"current_to": a, "last_amended": b or None} for a, b in found[:1]]
    meta = data["document"]
    return {"xml_current_date": meta.get("current_date"), "xml_last_amended": meta.get("last_amended"),
            "html_dates": found}


def main(argv):
    from sources.ca.export import to_json

    fetch = "--fetch" in argv
    browser = "--browser" in argv
    wanted = [a for a in argv if not a.startswith("--")]
    code = 0
    if browser:
        found = [(document_id_for_stem(x.stem), x) for x in sorted(CA_SOURCE_DIR.glob("*.xml"))]
        fetch_html_browser([(d, to_json(x)["document"]["type"]) for d, x in found if not wanted or d in wanted], force="--force" in argv)
    for xml in sorted(CA_SOURCE_DIR.glob("*.xml")):
        document_id = document_id_for_stem(xml.stem)
        if wanted and document_id not in wanted:
            continue
        data = to_json(xml)
        try:
            path = fetch_html(document_id, data["document"]["type"]) if fetch else html_path(document_id)
        except FetchFailed as error:
            print(f"BLOCKED  {document_id}: {error}")
            code = 2
            continue
        if not path.exists():
            print(f"NO HTML  {document_id}: nothing cached at {path.name}")
            code = 2
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        report = compare(data, html)
        print(f"{document_id}: {report['compared']} sections compared, {len(report['mismatches'])} mismatches, "
              f"{len(report['not_in_html'])} not found in the page; {dates(data, html)}")
        for label, at, got, want, kind in report["mismatches"]:
            print(f"   [{kind}] {label} @word {at}: served {got!r} / html {want!r}")
        code = code or int(bool(report["mismatches"]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
