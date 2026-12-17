"""Independent check of a guidance document against its PDF, read by poppler.

The fidelity gate in common/invariants.py compares the served units with the
body that pypdf extracted, so a defect in pypdf's extraction (a dropped line,
a word cut in two by kerning, a footnote left in the text) is on BOTH sides
and invisible to it. This script reads the same pages with poppler's
`pdftotext`, a different text engine, takes out only what the extraction
DECLARES it removed, and prints every place the two word streams still
disagree. Read the whole output. An empty report is "the two engines agree
word for word"; anything else is a lead to classify, not a verdict.

Declared exclusions removed from the poppler side before comparing:
  * the running header and the page-number token after it
  * footnote blocks (matched against the text the extraction recorded; a
    footnote that does not match poppler's is reported, not skipped)
  * every printed heading that is not an article (chapter and title headings)
  * footnote markers inside the text: one per footnote, in order. A difference
    is accepted as a marker only if it is exactly the next footnote's number.
Paragraph and point markers are compared without their trailing "." / ")".

    .venv/bin/python scripts/diff_guidance_vs_poppler.py eba-gl-2019-02   # or esma35-43-3448

Needs `pdftotext` (poppler). A development aid: not part of the pipeline or CI.
`--write-sequence PATH` / `--relayout PATH` write the committed poppler sequence, one poppler line per file line (the
line structure is what common/landing.py reads; `--relayout` re-lays an existing file without changing a token).
`--write-vocab PATH` writes poppler's word list for the committed, pure-python vocabulary test
(common/tests/test_guidance_documents.py), which is what CI runs instead.
"""

import argparse
from collections import Counter
from collections.abc import Iterable
import difflib
import json
from html import unescape as html_unescape
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.landing import poppler_lines
from common.moved_numbers import WINDOW, unpaired
from common.narrative import split
from common.narrative_pdf import extract_body
from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.eba.documents import DOCUMENTS as EBA_DOCUMENTS
from sources.eba.documents import resolve as resolve_eba
from sources.esma.documents import DOCUMENTS as ESMA_DOCUMENTS
from sources.esma.documents import resolve as resolve_esma


def resolve(slug):
    """The registered document and its issuer directory name."""
    if slug in ESMA_DOCUMENTS:
        return resolve_esma(slug), "esma"
    return resolve_eba(slug), "eba"

# ESMA's tagged-Word PDF has footnotes that poppler's plain mode threads into
# the middle of the paragraph above; layout mode keeps them at the page foot.
POPPLER_MODE: list[str] = []

_MARKER = re.compile(r"^[A-Za-z0-9]{1,4}(?:\.[0-9]{1,3})?[.)]$")


def canon(text: str) -> str:
    return re.sub(r"\s+", "", text)


def norm(tok: str) -> str:
    """Marker tokens lose their "." / ")" and a parenthesised one its "(" ("(a)" is "a": a document that prints some of
    its lists "a." and others "(a)" is read by one marker rule here, which cannot tell them apart); every token loses its hyphens. The
    latter is a declared blind spot of this check: plain-mode poppler drops
    the hyphen of a word wrapped at one ("sub-" / "contractors" -> "sub"
    "contractors"), so hyphens cannot be compared against it."""
    if re.fullmatch(r"\([A-Za-z0-9]{1,4}\)", tok):
        tok = tok[1:-1]
    tok = tok[:-1] if _MARKER.match(tok) else tok
    return tok.replace("-", "")


def served_words(data: dict, scheme=None, point_kinds=None) -> list[str]:
    parts: list[str] = []

    bullets = scheme is not None and any(r.sequence == "bullet" for r in scheme.points)
    # a point whose marker is printed in parentheses, "(i)", is served by its key alone
    parens = {r.sequence for r in (scheme.points if scheme is not None else ()) if r.pattern.startswith("\\(")}

    # a scheme can print "(a)" in one list and "a)" in another: the rule that read each point says which
    bracketed = {r.kind for r in (scheme.points if scheme is not None else ()) if r.pattern.startswith("\\(")}

    def walk(node):
        key = node.get("key") or ""
        if bullets and key.isdigit():
            key = "•"
        elif point_kinds and node.get("id") in point_kinds:
            if point_kinds[node["id"]] in bracketed and key:
                key = f"({key})"
        elif parens and key:
            key = f"({key})"
        parts.append(key)
        parts.append(node.get("text") or "")
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)
        parts.append(node.get("trailing_text") or "")

    for art in data["articles"]:
        for p in art["paragraphs"]:
            parts.append(p.get("number") or "")
            walk(p)
    # a table row is served as its cells joined by " | ": the separator is ours
    return [w for w in " ".join(parts).split() if w != "|"]


def remove_block(words: list[str], target: str, start: int = 0) -> tuple[list[str], bool]:
    """Remove the first run of words at/after `start` whose canon equals `target`."""
    target = canon(target)
    for i in range(start, len(words)):
        acc = ""
        for j in range(i, len(words)):
            acc += canon(words[j])
            if acc == target:
                return words[:i] + words[j + 1:], True
            if not target.startswith(acc):
                break
    return words, False


def remove_text_then_number(words: list[str], number: int, text: str) -> tuple[list[str], bool]:
    """A footnote whose number poppler prints apart from its text ("12 13 In
    accordance ..."): remove the text, then the lone number token just before."""
    target = canon(text)
    for i in range(len(words)):
        acc = ""
        for j in range(i, len(words)):
            acc += canon(words[j])
            if acc == target:
                before = max(0, i - 6)
                for k in range(i - 1, before - 1, -1):
                    if words[k] == str(number):
                        return words[:k] + words[k + 1:i] + words[j + 1:], True
                return words, False
            if not target.startswith(acc):
                break
    return words, False

def remove_heading(words: list[str], heading: str, fn_numbers: set[int], start: int = 0, where: list | None = None, guard: bool = False) -> tuple[list[str], bool, int | None]:
    """Remove a printed heading from poppler's words. A heading can end in a
    footnote marker glued to its last word ("Composition of committees20");
    that number is returned so the footnote accounting can credit it.

    `guard` (the text-layout EBA documents, whose headings are followed by running prose) refuses a match
    that is really a sentence: one that follows a paragraph marker, or runs on into lowercase text."""
    target = heading.split()
    fallback = None
    for i in range(start, len(words)):
        # a sentence that happens to start with the heading's words ("1.20. Individual risk
        # assessments should ...") is not the heading: a heading never directly follows a marker
        if guard and i and re.fullmatch(r"\d+\.\d+\.", words[i - 1]) and (
                i < 2 or words[i - 2] not in ("Section", "Sections", "paragraph", "paragraphs", "Guideline", "Guidelines", "to", "and")):
            continue
        j, marker = i, None
        for k, t in enumerate(target):
            if j >= len(words):
                break
            w = words[j]
            if w == t or (guard and w.replace("-", "") == t.replace("-", "")):
                j += 1
            elif k == len(target) - 1 and w.startswith(t) and w[len(t):].isdigit() and int(w[len(t):]) in fn_numbers:
                marker = int(w[len(t):])
                j += 1
            else:
                break
        else:
            if guard and j < len(words) and words[j][:1].islower() and len(words[j]) > 2:
                continue  # "Risk factors that may ...": a sentence, not the heading
            # A short heading ("Opinion", "Background") is also an ordinary word: take the occurrence
            # that is followed by a numbered paragraph, not the one in running text.
            # (failing that, the first occurrence is taken.)
            if len(target) <= 2 and not (j < len(words) and re.fullmatch(r"\d+\.?", words[j])):
                if fallback is None:
                    fallback = (i, j, marker)
                continue
            if where is not None:
                where.append(i)
            return words[:i] + words[j:], True, marker
    if fallback is not None:
        i, j, marker = fallback
        if where is not None:
            where.append(i)
        return words[:i] + words[j:], True, marker
    return words, False, None


def remove_heading_bag(words: list[str], heading: str, slack: int = 24, anchored: bool = True, start: int = 0, where: list | None = None) -> tuple[list[str], bool]:
    """A heading poppler reads with its words out of order (a justified heading with wide gaps,
    followed by an italic line): take one of each heading word out of the first window that
    contains them all, leaving the rest of the window in place."""
    from collections import Counter
    flat = lambda w: w.replace("-", "")  # poppler's plain mode drops hyphens (a declared blind spot)
    head_words = merge_wrapped_hyphens(attach_punctuation(heading.split()))
    target = Counter(flat(w) for w in head_words)
    size = sum(target.values()) + slack
    first = flat(head_words[0])
    for i in range(start, len(words)):
        if anchored and flat(words[i]) != first:  # the window starts at the heading's own first word
            continue
        window = Counter(flat(w) for w in words[i:i + size])
        if all(window[w] >= n for w, n in target.items()):
            need = Counter(target)
            keep = []
            for w in words[i:i + size]:
                if need[flat(w)] > 0:
                    need[flat(w)] -= 1
                else:
                    keep.append(w)
            if where is not None:
                where.append(i)
            return words[:i] + keep + words[i + size:], True
    return words, False


def remove_block_loose(words: list[str], key: str, target: str) -> tuple[list[str], bool]:
    """For a block poppler prints in a different order or hyphenation (a URL
    wrapped over lines): find its first words, then remove words until as many
    characters, ignoring hyphens, as the extraction recorded are gone."""
    want = len(canon(target).replace("-", ""))
    first = canon(key)[:14]
    for i in range(len(words)):
        if canon("".join(words[i:i + 8])).startswith(first):
            acc = 0
            for j in range(i, len(words)):
                acc += len(canon(words[j]).replace("-", ""))
                if acc >= want:
                    return words[:i] + words[j + 1:], acc - want
            break
    return words, None


def merge_wrapped_hyphens(words: list[str], capitals: bool = False) -> list[str]:
    """A word wrapped at its hyphen is two tokens at poppler ("non-" "advised")
    and one in the served text. Applied to both sides, so a suspended hyphen
    ("short-" "and") merges on both. `capitals`: also before a capital ("non-" "MiCA"), for the schemes
    that join such a wrap (`wrapped_hyphen_rules`); a lone "-" belongs to the word before it."""
    out: list[str] = []
    for w in words:
        if capitals and out and w == "-":
            out[-1] += w
        elif out and len(out[-1]) > 1 and out[-1].endswith("-") and (w[:1].islower() or (capitals and w[:1].isupper())):
            out[-1] += w
        else:
            out.append(w)
    return out


def attach_punctuation(words: list[str]) -> list[str]:
    """A token that is only punctuation ("," or ";" printed after a footnote
    number), or that starts with a hyphen, belongs to the word before it."""
    out: list[str] = []
    for w in words:
        if out and out[-1] == "(":
            out[-1] += w  # the document prints "( in case"; the served text closes the gap after a bracket
        elif out and (re.fullmatch(r"[,.;:)]+", w) or (len(w) > 1 and w.startswith("-"))):
            out[-1] += w  # also a spaced hyphen: "non -compliant" is "non-compliant"
        else:
            out.append(w)
    return out


def take_unboxed_markers(words: list[str], numbers, lone_numbers=()) -> tuple[list[str], list[int]]:
    """For each footnote number poppler did not box on its own, take it off the word it is boxed
    together with ("instruments8", "Directive19," -> "instruments", "Directive,"). Only a LETTER
    before the digits counts, or a lone number after a word ("2015/236621" is left alone: it could be 2366+21 or 23662+1). Only the
    first such word per number; returns (words, the numbers taken). `lone_numbers`: the numbers a layout
    declares as footnote markers set on a HEADING (`heading_footnote_markers`), boxed too large to be
    markers: only these may be taken as a lone number after a word."""
    words, taken = list(words), []
    for n in numbers:
        glued = re.compile(rf"^(.*[^\W\d_’”)])({n})([.,;:)”’]*)$")
        at = next((i for i, w in enumerate(words) if glued.match(w)), None)
        if at is None:
            if n not in lone_numbers:
                continue
            # a number set too large to be boxed as a marker (10.5pt on a 14pt heading) stands alone
            # after its word: take it out, once, if it follows a word that is not itself a number
            lone = next((i for i, w in enumerate(words) if i and w == str(n) and not words[i - 1].isdigit()), None)
            if lone is not None:
                del words[lone]
                taken.append(n)
            continue
        m = glued.match(words[at])
        words[at] = m.group(1) + m.group(3)
        taken.append(n)
    return words, taken


def line_structured(seq: list[str], raw_lines: Iterable[tuple[list[str], bool]], gaps: bool = False, markers=()) -> list[str]:
    """The cleaned sequence set out one POPPLER LINE per file line, so common/landing.py can tell where a
    printed line begins. Each cleaned token is aligned to poppler's own tokens (difflib, on letters and digits
    only); a cleaned token that begins a poppler line begins a line here. Tokens merged or split by the cleaning
    (a word wrapped at its hyphen, a punctuation mark attached) take the line position of the first raw token
    they cover. With `gaps`, a line poppler printed after a blank line (a visual block break) is written after
    an empty line too: only for the -layout reading (ESMA), whose blank lines are paragraph gaps; the plain
    reading (EBA) breaks blocks for tables and columns as well. The token sequence itself is unchanged:
    readers split on whitespace."""
    def key(t: str) -> str:
        t = {"●": "•", "◦": "•", "▪": "•"}.get(t, t)
        return re.sub(r"[\W_]+", "", t.lower()) or t

    raw = [(key(t), j == 0, j == 0 and gap) for line, gap in raw_lines for j, t in enumerate(line)]
    # Detached list glyphs can precede an entire page of list items in the cleaned
    # sequence. Align the text alone and preserve every glyph in its original order.
    positions = [i for i, t in enumerate(seq) if t not in markers]
    a = [key(seq[i]) for i in positions]
    starts = [(False, False)] * len(seq)
    sm = difflib.SequenceMatcher(None, a, [k for k, _, _ in raw], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for d in range(i2 - i1):
                starts[positions[i1 + d]] = raw[j1 + d][1:]
        elif op == "replace" and j2 > j1:
            # A removed footnote can precede a split word ("3 Web- based").
            # Keep the first word's real line position, not the footnote's.
            start = next((j for j in range(j1, j2 - 1)
                          if raw[j][0] + raw[j + 1][0] == a[i1]), j1)
            starts[positions[i1]] = raw[start][1:]
    out: list[list[str]] = []
    for tok, (first, gap) in zip(seq, starts):
        if first or not out:
            if gaps and gap and out:
                out.append([])
            out.append([])
        out[-1].append(tok)
    return [" ".join(line) for line in out]


def positional_poppler(doc, pdf, body, narrative):
    """poppler's words for a layout whose footnotes are read by position, with
    the declared exclusions removed by poppler's OWN word boxes, not by the
    extraction's text: the page number, the footnote block at the foot of each
    page, and every footnote marker in the body. Returns (words, problems).

    A word's height is poppler's measure of its type size. The body size is the
    commonest height, the footnote size the commonest one below it, and a marker
    is a number set smaller than the footnote text: the same definition the
    extraction uses, applied to a different engine's boxes. What it removes is
    then checked against what the extraction recorded: the markers must be the
    footnote numbers in order, and the footer words must be the footnote texts."""
    lay = doc.layout
    raw = subprocess.run(["pdftotext", "-bbox", "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    word = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
    pages = [[(float(m[2]), float(m[4]), float(m[4]) - float(m[2]), html_unescape(m[5])) for m in word.finditer(chunk)]
             for chunk in raw.split("</page>")[:-1]]
    heights: dict[float, int] = {}
    for words in pages:
        for _, _, h, t in words:
            heights[round(h, 1)] = heights.get(round(h, 1), 0) + len(t)
    # words are boxed by their font's size, so a size is one height to a tenth
    body_h = max(heights, key=lambda h: (heights[h], h))
    below = {h: n for h, n in heights.items() if h < body_h * 0.9}
    foot_h = max(below, key=lambda h: (below[h], h))
    problems, out, markers_seen, footer_words = 0, [], [], []
    furniture_line_words = furniture_pages = 0
    glued_markers: list[int] = []
    marker_cut = foot_h * 0.95
    for pno, words in zip(range(lay.first_page, lay.last_page + 1), pages):
        printed = str(pno + lay.page_number_offset)
        # the lowest line of the page is the tagged furniture: the page number, possibly
        # preceded by a running line (an address); it must carry the printed number once
        foot_y = max(ymin for ymin, _, _, _ in words)
        line_words = [i for i, (ymin, _, _, _) in enumerate(words) if ymin >= foot_y - 3]
        if [words[i][3] for i in line_words].count(printed) != 1:
            print(f"page {pno}: poppler's lowest line does not carry the page number {printed!r} exactly once")
            problems += 1
        else:
            furniture_line_words += len(line_words) - 1
            furniture_pages += len(line_words) > 1
            words = [w for i, w in enumerate(words) if i not in set(line_words)]
        # footnote block: everything below the last line of LETTERS set larger than the
        # footnote text (body text, or a table set between the two sizes). A bullet glyph
        # in a footnote is a symbol-font word, not letters.
        # (the bottom of that line, not its top: a footnote marker set on the last line has a
        # smaller box that starts lower than the line's own words do)
        last_line = max(ymax for ymin, ymax, h, t in words if h > foot_h * 1.05 and any(c.isalpha() for c in t))
        # A table set in the footnotes' own size would be read as footer by that rule. The page's
        # first footnote number, boxed small, says where the footer really starts (unless the
        # page opens with the tail of the previous page's last footnote, which sits above it).
        here = sorted(m for m, pg, _ in body.positional_markers if pg == pno and m not in lay.unprinted_footnotes)
        if here and pno not in body.carried_on:
            small = [ymin for ymin, ymax, h, t in words if t.rstrip(".,;:)") == str(here[0]) and h < marker_cut]
            if small:
                # The footer starts at that number, whatever the lines above it look like: a footnote
                # can hold words set at the body's own size (a quoted citation), which the size rule
                # alone would read as body text, and a table set at the footnote size is read as
                # footer by it.
                last_line = max(small) - 2
        page_out, seen_here = [], []
        for ymin, ymax, h, t in words:
            if ymin > last_line - 2:
                footer_words.append(t)
            elif t.rstrip(".,;:)").isdigit() and h < marker_cut:
                seen_here.append(int(t.rstrip(".,;:)")))
                if t.rstrip(".,;:)") != t and page_out:
                    page_out[-1] += t[len(t.rstrip(".,;:)")):]  # "10." is marker 10 and the sentence's full stop
            elif t == ")" and page_out:
                page_out[-1] += t
            else:
                page_out.append(t)
        # a marker poppler boxes together with the word before it ("instruments8") is one word:
        # take the digits off that word. Only for a number the extraction found on this page.
        missing = sorted({m for m, pg, _ in body.positional_markers if pg == pno} - set(seen_here))
        page_out, taken = take_unboxed_markers(page_out, missing, lay.heading_footnote_markers)
        seen_here += taken
        glued_markers += taken
        markers_seen += seen_here
        out += page_out
    want = [n for n, _, _ in body.positional_markers]
    if sorted(markers_seen) != sorted(want):
        problems += 1
        print(f"poppler's small body numbers {sorted(markers_seen)} are not the extraction's footnote markers {sorted(want)}")
    from collections import Counter
    # Footnote text is not served, so a kerning split in it never reaches a reader; what
    # matters is that nothing was added or lost: characters, order and spacing ignored.
    ours = Counter(canon(" ".join(f"{k} {t}" for k, t in sorted(body.footnotes.items()) if k not in lay.unprinted_footnotes)))
    theirs = Counter(canon(" ".join(footer_words)))
    if ours != theirs:
        problems += 1
        print(f"footnote text differs from poppler's footer in characters: only ours {dict(ours - theirs)}, "
              f"only poppler's {dict(theirs - ours)}")
    if glued_markers:
        print(f"markers poppler boxes together with the word before them (taken off it): {sorted(glued_markers)}")
    # furniture lines the lowest-line rule did not take (a date and a reference at the head of a cover
    # page): each recorded line is taken out of poppler's words once, where it is found
    top_removed = 0
    for text_line in body.furniture_text:
        words_line = text_line.split()
        at = next((i for i in range(len(out) - len(words_line) + 1)
                   if [w.replace("-", "") for w in out[i:i + len(words_line)]] == [w.replace("-", "") for w in words_line]), None)
        if at is not None:
            del out[at:at + len(words_line)]
            top_removed += 1
    if top_removed + furniture_pages != len(body.furniture_text):
        problems += 1
        print(f"furniture: the extraction recorded {len(body.furniture_text)} lines, poppler's words give "
              f"{top_removed} at the top and {furniture_pages} at the foot")
    print(f"poppler (word boxes): body height {body_h}, footnote height {foot_h}; "
          f"{len(markers_seen)} body markers and footer words removed ({len(footer_words)} words), {len(pages)} page numbers")
    return out, problems


def cleaned_poppler(doc, pdf, body, narrative):
    """poppler's words for the body pages with ONLY the declared exclusions
    taken out: running header, page number, footnote blocks, printed headings.
    Returns (words, problems)."""
    lay = doc.layout
    if lay.positional_footnotes:
        pop_wo, problems = positional_poppler(doc, pdf, body, narrative)
        # a bullet is a bullet whichever glyph the PDF sets it in (● or •)
        pop_wo = ["•" if w in ("●", "◦", "▪") else w for w in pop_wo]
        pop_wo = merge_wrapped_hyphens(attach_punctuation(pop_wo))  # as the served words are read
        # declared column-heading rows of a table are not served; take each out of poppler's words once
        for header in doc.layout.table_headers:
            cells = header.split(" | ")
            words = [w for c in cells for w in c.split()]
            at = next((i for i in range(len(pop_wo) - len(words) + 1) if pop_wo[i:i + len(words)] == words), None)
            if at is None:
                problems += 1
                print(f"declared table header {header!r} not found in poppler's words")
            else:
                pop_wo = pop_wo[:at] + pop_wo[at + len(words):]
        return _drop_headings(pop_wo, problems, body, narrative, doc.layout.poppler_bagged_headings,
                          guard=not doc.layout.positional_footnotes)
    raw = subprocess.run(
        ["pdftotext", *POPPLER_MODE, "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    problems = 0

    # 1. running header at the top of each page, page number at the bottom
    # the layout's own regexes, as pypdf matches them. A header printed on several lines is one run of
    # words to poppler, which also joins a word hyphenated at a line end ("RE-" "STRICTIVE" -> "RESTRICTIVE")
    pats = list(lay.header_patterns)
    if getattr(lay, "header_lines_per_page", 1) > 1:
        per = lay.header_lines_per_page
        pats = [r"\s*".join(re.sub(r"-$", "-?", p) for p in pats[i:i + per]) for i in range(0, len(pats), per)]
    header_words = [re.compile(h) for h in pats]
    pop_wo: list[str] = []
    removed_h = removed_n = 0
    expect = None  # the printed page number: the PDF page index or one less, then +1 per page
    pages = raw.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    for pno, text in zip(range(lay.first_page, lay.last_page + 1), pages):
        flat = " ".join(text.split())
        for hw in header_words:
            m = hw.match(flat)
            if m:
                flat = flat[m.end():].lstrip()
                removed_h += 1
        ws = flat.split()
        if ws and ws[-1].isdigit() and (int(ws[-1]) == expect or (expect is None and int(ws[-1]) in (pno, pno - 1))):
            expect = int(ws[-1]) + 1
            ws = ws[:-1]
            removed_n += 1
        pop_wo.extend(ws)
    n_pages = lay.last_page - lay.first_page + 1
    print(f"poppler: {removed_h} headers and {removed_n} page numbers removed over {n_pages} pages")
    if (header_words and removed_h != n_pages * len(header_words)) or removed_n != n_pages:
        problems += 1

    # 2. footnote blocks
    for k in sorted(body.footnotes):
        tail = getattr(body, "footnote_tails", {}).get(k)
        full = body.footnotes[k]
        if tail:  # a footnote that runs over onto the next page: poppler prints its two parts apart
            full = full[: -len(tail)].rstrip()
            pop_wo, _ = remove_block_loose(pop_wo, tail, tail)
        text = f"{k} {full}"
        pop_wo, ok = remove_block(pop_wo, text)
        if not ok:
            pop_wo, ok = remove_text_then_number(pop_wo, k, body.footnotes[k])
        if not ok:
            pop_wo, over = remove_block_loose(pop_wo, text, text)
            print(f"footnote {k}: removed by length only (poppler wraps its URL differently); "
                  f"{'NOT FOUND' if over is None else f'{over} characters over'}")
            problems += 1 if over is None or over > 3 else 0

    return _drop_headings(pop_wo, problems, body, narrative, doc.layout.poppler_bagged_headings,
                          guard=not doc.layout.positional_footnotes)


def _drop_headings(pop_wo, problems, body, narrative, declared=(), guard=False):
    # 3. every printed heading. The served article headings are compared
    # separately by the gate (they are the tail of a printed heading), so both
    # sides drop them here and the comparison is about running text.
    heading_markers: set[int] = set()
    bagged: list[str] = []
    # The cover title: poppler reads its lines in a different order from the page, so each line is
    # taken out wherever its words are found together (a few words apart at most).
    for line in narrative.title_lines:
        pop_wo, ok = remove_heading_bag(pop_wo, line, slack=2, anchored=False)
        if not ok:
            problems += 1
            print(f"TITLE LINE not found in poppler: {line!r}")
    cursor = 0  # headings come in document order: each is looked for after the one before
    for h in list(narrative.headings):
        at: list[int] = []
        pop_wo, ok, marker = remove_heading(pop_wo, h, set(body.footnotes), cursor, at, guard)
        if not ok and cursor:
            # poppler may print a heading ahead of the one before it (two columns): look again from the start
            pop_wo, ok, marker = remove_heading(pop_wo, h, set(body.footnotes), 0, at, guard)
        if marker is not None:
            heading_markers.add(marker)
        if not ok:
            # a declared heading may be split by a table set between its number and its title
            pop_wo, ok = remove_heading_bag(pop_wo, h, slack=60 if h in declared else 24, start=cursor, where=at)
            if ok:
                bagged.append(h)
                print(f"heading read by poppler out of order, taken out as a bag of words: {h[:70]!r}")
        if not ok:
            problems += 1
            print(f"PRINTED HEADING not found in poppler: {h!r}")
        elif at:
            cursor = at[-1]

    # A bag of words ignores the order of a heading's words, so it is a declared exception, not
    # a fallback: exactly the headings the layout names may use it.
    if sorted(bagged) != sorted(declared):
        problems += 1
        print(f"headings taken out as a bag of words {sorted(bagged)} are not the layout's "
              f"poppler_bagged_headings {sorted(declared)}")
    return pop_wo, problems, heading_markers


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--context", type=int, default=5)
    ap.add_argument("--write-sequence", metavar="PATH", help="write poppler's cleaned token sequence (declared "
                    "exclusions removed) for the committed ordered test, then exit")
    ap.add_argument("--relayout", metavar="PATH", help="rewrite an existing poppler sequence file with one poppler "
                    "line per file line (the tokens are not changed), the shape common/landing.py reads")
    ap.add_argument("--write-vocab", metavar="PATH", help="write poppler's word list (letters/digits, lower-case, "
                    "unique) for the committed vocabulary test, then exit")
    args = ap.parse_args()
    doc, issuer = resolve(args.slug)
    if issuer == "esma" and "-layout" not in POPPLER_MODE:
        POPPLER_MODE.append("-layout")
    pdf = SOURCE_DIR / issuer / f"{doc.slug}.pdf"
    if args.relayout:
        path = Path(args.relayout)
        tokens = path.read_text(encoding="utf-8").split()
        lay = doc.layout
        raw = subprocess.run(["pdftotext", *POPPLER_MODE, "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
                             capture_output=True, text=True, check=True).stdout
        lines = line_structured(tokens, poppler_lines(raw, lay.block_markers), gaps=bool(POPPLER_MODE), markers=lay.block_markers)
        assert " ".join(lines).split() == tokens
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{path.name}: {len(tokens)} tokens on {len(lines)} lines")
        return 0
    data = json.loads((OUTPUT_DIR / "guidance" / issuer / f"{doc.slug}.json").read_text())
    body = extract_body(pdf, doc.layout)
    narrative = split(body, doc.scheme)
    lay = doc.layout
    if args.write_vocab:
        text = subprocess.run(
            ["pdftotext", *POPPLER_MODE, "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
            capture_output=True, text=True, check=True).stdout
        words = sorted({w.lower() for w in re.findall(r"[^\W\d_]+|\d+", text)})
        Path(args.write_vocab).write_text("\n".join(words) + "\n", encoding="utf-8")
        print(f"wrote {len(words)} words to {args.write_vocab}")
        return 0
    if args.write_sequence:
        pop_wo, problems, heading_markers = cleaned_poppler(doc, pdf, body, narrative)
        if doc.layout.positional_footnotes:
            pop_wo = merge_wrapped_hyphens(attach_punctuation(pop_wo), doc.scheme.wrapped_hyphen_rules)
        seq = attach_punctuation(pop_wo)
        raw = subprocess.run(["pdftotext", *POPPLER_MODE, "-f", str(lay.first_page), "-l", str(lay.last_page), str(pdf), "-"],
                             capture_output=True, text=True, check=True).stdout
        lines = line_structured(seq, poppler_lines(raw, doc.layout.block_markers), gaps=bool(POPPLER_MODE), markers=doc.layout.block_markers)
        Path(args.write_sequence).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {len(seq)} tokens to {args.write_sequence}; {problems} extraction problems; "
              f"footnotes that sit on headings (not in the sequence): {sorted(heading_markers)}")
        return 0
    return compare(doc, issuer, pdf, data, args.context, body, narrative)


def compare(doc, issuer, pdf, data, context: int = 5, body=None, narrative=None) -> int:
    """The whole poppler comparison, printed; returns 1 if anything is unexplained, else 0.
    Callable (scripts/ingest_guidance.py runs it with stdout captured) as well as the command line."""
    # POPPLER_MODE is module state read by helpers: set it for THIS document and put it back, so one process can
    # compare an ESMA document (-layout) and then an EBA one (plain) without the first leaking into the second
    saved = list(POPPLER_MODE)
    POPPLER_MODE[:] = ["-layout"] if issuer == "esma" else []
    try:
        return _compare(doc, issuer, pdf, data, context, body, narrative)
    finally:
        POPPLER_MODE[:] = saved


def _compare(doc, issuer, pdf, data, context, body, narrative) -> int:
    body = body or extract_body(pdf, doc.layout)
    narrative = narrative or split(body, doc.scheme)
    lay = doc.layout
    pop_wo, problems, heading_markers = cleaned_poppler(doc, pdf, body, narrative)
    if doc.layout.positional_footnotes:
        pop_wo = merge_wrapped_hyphens(attach_punctuation(pop_wo), doc.scheme.wrapped_hyphen_rules)
    if not doc.layout.positional_footnotes:
        # EBA-style (text) layouts: the comparison is the committed test's own (common/ordered.py
        # with the fixture's declared classes), so "0 unexplained" here and a green
        # the shared committed-sequence test mean the same thing.
        from common.ordered import served_tokens, unexplained
        from sources.eba.poppler_cases import CASES

        case = CASES.get(doc.slug, {})
        found = unexplained(
            attach_punctuation(pop_wo), served_tokens(data), set(body.footnotes), case.get("tables", ()),
            tuple(case.get("artefacts", ())) + tuple(case.get("live_artefacts", ())),
            tuple(case.get("on_headings", ())) or tuple(heading_markers), None,
            case.get("compounds", ()))
        for line in found:
            print(line)
        print(f"\nSUMMARY: {len(found)} unexplained differences; {problems} places poppler's own text could not be "
              f"cleaned away (their leftovers are the declared artefacts below); declared: "
              f"{len(case.get('artefacts', ()))} artefacts, {len(case.get('tables', ()))} table blocks, "
              f"compounds {sorted(case.get('compounds', ()))}")
        return 1 if found else 0
    served = served_words(data, doc.scheme, narrative.point_kinds)
    if doc.layout.positional_footnotes:
        served = merge_wrapped_hyphens(served, doc.scheme.wrapped_hyphen_rules)
    # a token that is only hyphens (a dash bullet set apart from its line by poppler) is nothing once hyphens are
    # dropped: its place on the line is not a word's
    # a bullet printed as a letter ("o") that poppler places on the line above or below: its place is not compared
    glyphs = set(doc.layout.glyph_bullets)
    a = [n for n in (norm(t) for t in pop_wo if t not in glyphs) if n]
    b = [n for n in (norm(t) for t in served if t not in glyphs) if n]
    # declared table blocks poppler reads in another order (the document's `poppler_table_blocks`, the same list its
    # committed test uses): each is cut out of both sides and compared as a bag of the same words
    for first, last, *_ in getattr(doc, "poppler_table_blocks", ()):
        f, l = [norm(w) for w in first.split()], [norm(w) for w in last.split()]
        spans = []
        for side in (a, b):
            i = next((k for k in range(len(side) - len(f) + 1) if side[k:k + len(f)] == f), -1)
            j = next((k for k in range(max(i, 0), len(side) - len(l) + 1) if side[k:k + len(l)] == l), -1) if i >= 0 else -1
            spans.append((i, j + len(l)) if i >= 0 and j >= 0 else None)
        if None in spans:
            problems += 1
            print(f"declared table block {first!r}..{last!r} not found on both sides")
            continue
        (ai, aj), (bi, bj) = spans
        if Counter(a[ai:aj]) != Counter(b[bi:bj]):
            problems += 1
            print(f"table block {first!r}..{last!r}: not the same words in any order")
        a[ai:aj] = ["\0table"]
        b[bi:bj] = ["\0table"]
    # words of served table rows: poppler reads a wrapped term cell before or after
    # the definition beside it, so a difference made only of these words is a reading order
    table_vocab = {norm(w) for art in data["articles"] for p in art["paragraphs"]
                   if re.fullmatch(r"s.*\.r\d+", p["id"]) for w in p["text"].split() if w != "|"}
    table_order = 0
    moved_out: list = []
    moved_in: list = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    positional = doc.layout.positional_footnotes  # markers already taken out by poppler's own boxes
    next_fn = min(body.footnotes) if body.footnotes and not positional else None
    accepted = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        pa, sb = a[i1:i2], b[j1:j2]
        runs_ok = doc.layout.moved_number_runs  # several paragraph numbers in a row read in another place
        if positional and ((op == "delete" and pa and all(t.isdigit() for t in pa) and not sb and (runs_ok or len(pa) == 1))
                           or (op == "insert" and sb and all(t.isdigit() for t in sb) and not pa and (runs_ok or len(sb) == 1))):
            # poppler reads a paragraph number before or after a bullet list it sits beside: the
            # same number must turn up on the other side (settled below)
            for tok in (pa or sb):
                (moved_out if op == "delete" else moved_in).append((i1, tok))
            continue
        if table_vocab and set(pa) | set(sb) <= table_vocab:
            table_order += 1
            continue
        if next_fn is not None:
            n = str(next_fn)
            if op == "delete" and pa == [n]:
                next_fn += 1
                accepted += 1
                continue
            cp, cs = canon("".join(pa)), canon("".join(sb))
            if any(cp[:k] + cp[k + len(n):] == cs for k in range(len(cp)) if cp.startswith(n, k)):
                next_fn += 1
                accepted += 1
                continue
        problems += 1
        c = context
        print(f"[{op}] poppler: ...{' '.join(a[max(0, i1 - c):i1])} <<{' '.join(pa)}>> {' '.join(a[i2:i2 + c])}")
        print(f"        served : ...{' '.join(b[max(0, j1 - c):j1])} <<{' '.join(sb)}>> {' '.join(b[j2:j2 + c])}")
    if not positional:
        print(f"\nfootnote markers accepted in the text: {accepted} of {len(body.footnotes)}")
    if moved_out or moved_in:
        window = doc.layout.moved_number_window
        unmatched = unpaired(moved_out, moved_in, window)
        if unmatched:
            problems += 1
            print(f"paragraph numbers poppler reads in a different place with no partner within "
                  f"{window} words: {unmatched}")
        else:
            print(f"paragraph numbers poppler reads in a different place (same number nearby): "
                  f"{sorted(n for _, n in moved_out)}")
    if table_vocab:
        print(f"table reading order: {table_order} ordered differences made only of table-row words "
              f"(the order-free counts below must still be exact)")
    # Order-free check: the same words, whatever order a table is read in.
    only_p = Counter(a) - Counter(b)
    only_s = Counter(b) - Counter(a)
    unused = set() if positional else set(body.footnotes) - heading_markers
    for tok in list(only_p):
        for n in sorted(unused):
            ns = str(n)
            if only_p[tok] <= 0:
                break
            if tok == ns:
                only_p[tok] -= 1
                unused.discard(n)
                continue
            for k in range(len(tok)):
                if not tok.startswith(ns, k):
                    continue
                rest = tok[:k] + tok[k + len(ns):]
                # the marker may also sit before a spaced "." the served text has attached
                hit = next((rest + c for c in ("",) + tuple(x for x in ",.;:" if only_p[x] > 0)
                            if only_s[rest + c] > 0), None)
                if hit:
                    only_p[tok] -= 1
                    only_s[hit] -= 1
                    if hit != rest:
                        only_p[hit[len(rest):]] -= 1
                    unused.discard(n)
                    break
    # a footnote marker printed "2015/2366 21 ," leaves poppler's "2015/2366"
    # and "," apart where the served text has "2015/2366,"
    for tok in list(only_s):
        if tok[-1:] in ",.;:" and only_s[tok] > 0 and only_p[tok[:-1]] > 0 and only_p[tok[-1]] > 0:
            only_s[tok] -= 1
            only_p[tok[:-1]] -= 1
            only_p[tok[-1]] -= 1
    only_p = +only_p
    only_s = +only_s
    print(f"\nWORD COUNTS, order ignored, footnote markers matched out: "
          f"{len(body.footnotes) - len(unused)} of {len(body.footnotes)} footnote numbers accounted for "
          f"({len(heading_markers)} of them sit on a heading)")
    print(f"  footnote numbers NOT accounted for: {sorted(unused)}")
    print(f"  {sum(only_p.values())} only in poppler: {dict(only_p)}")
    print(f"  {sum(only_s.values())} only in served : {dict(only_s)}")
    problems += sum(only_p.values()) + sum(only_s.values()) + len(unused)
    print(f"\nSUMMARY: {problems} unexplained (see the ordered section for table reading order)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
