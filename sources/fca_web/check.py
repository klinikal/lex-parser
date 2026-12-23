"""Is every word on the page in the output, once and in order? A second reading by the standard library's tokenizer,
which shares no code with parse.py's tree: only the names of what counts as page furniture."""

import re
from html.parser import HTMLParser

from bs4 import BeautifulSoup

from sources.fca_web.parse import FURNITURE, FURNITURE_TAGS, chapters_listed, clean

VOID = {"br", "img", "hr", "input", "meta", "link", "use", "source", "wbr", "path", "col"}


class _Words(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.open, self.skip_at, self.inside, self.out = [], None, False, []
        self.lists = []  # one counter per open list; None for bullets

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        names = set((attrs.get("class") or "").split())
        if tag == "article" and "content-main" in names:
            self.inside, self.open = True, []
        if not self.inside or tag in VOID:
            return
        self.open.append(tag)
        if self.skip_at is None and (tag in FURNITURE_TAGS or names & FURNITURE):
            self.skip_at = len(self.open)
        if tag in ("ul", "ol"):
            self.lists.append(int(attrs.get("start") or 1) if tag == "ol" and "type" not in attrs else None)
        elif tag == "li" and self.lists and self.lists[-1] is not None and self.skip_at is None:
            self.out.append(f"{self.lists[-1]}.")  # the browser draws an ordered list's numbers: they are not in the markup
            self.lists[-1] += 1

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if not self.inside or tag in VOID or tag not in self.open:
            return
        while (closed := self.open.pop()) != tag:
            if closed in ("ul", "ol") and self.lists:
                self.lists.pop()
        if tag in ("ul", "ol") and self.lists:
            self.lists.pop()
        if self.skip_at is not None and len(self.open) < self.skip_at:
            self.skip_at = None
        if tag == "article":
            self.inside = False

    def handle_data(self, data):
        if self.inside and self.skip_at is None:
            self.out.append(data)


def _letters(text: str) -> str:
    return re.sub(r"[\s​﻿­•–|]+", "", text)


def problems(html: str, parsed: dict) -> list[str]:
    found = []
    reader = _Words()
    reader.feed(html)
    page = _letters("".join(reader.out))
    pieces = []
    for article in parsed["articles"]:
        pieces.append((article["number"], article["title"]))
        for unit in article["paragraphs"]:
            if "(chart data " not in unit["label"]:  # drawn by script: its text is not in the page's markup
                pieces.append(("", unit["text"]))
    at = 0
    for number, text in pieces:
        if number:
            if not page.startswith(number, at):
                found.append(f"heading number {number!r} is not next on the page")
                break
            at += len(number) + (page[at + len(number):at + len(number) + 1] == ".")
        for line in text.split("\n"):
            want = _letters(line)
            if not page.startswith(want, at):
                found.append(f"served {line[:70]!r} but the page goes on {page[at:at + 60]!r}")
                return found
            at += len(want)
    if not found and at != len(page):
        found.append(f"{len(page) - at} characters at the end of the page are not served: {page[at:at + 80]!r}")
    soup = BeautifulSoup(html, "html.parser")
    listed = chapters_listed(soup)
    if listed:
        ours = [a["title"] for a in parsed["articles"] if a["type"] == "chapter"]
        if ours != listed:
            found.append(f"chapters differ from the page's own list: {[x for x in listed if x not in ours]} / "
                         f"{[x for x in ours if x not in listed]}")
    links = [clean(a.get_text()) for a in soup.select("article .sidebar-jumplinks__link")]
    heads = parsed["extraction"]["headings"]
    plain = lambda s: re.sub(r"^\d+(\.\d+)*\.?\s+", "", s)  # noqa: E731
    missing = [x for x in links if plain(x) not in {plain(h) for h in heads}]
    if missing:
        found.append(f"in the page's 'On this page' menu but not a heading served: {missing}")
    ids = [u["id"] for a in parsed["articles"] for u in a["paragraphs"]]
    labels = [u["label"] for a in parsed["articles"] for u in a["paragraphs"]]
    if len(ids) != len(set(ids)) or len(labels) != len(set(labels)):
        found.append("two units share an id or a label")
    return found
