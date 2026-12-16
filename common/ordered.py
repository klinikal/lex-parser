"""Ordered comparison of served text against a second engine's token sequence.

The reference (`*.poppler-sequence.txt`, written by
scripts/diff_guidance_vs_poppler.py --write-sequence) is poppler's reading of
the guideline's body pages with ONLY the declared exclusions removed: running
header, page number, footnote blocks, printed headings. The served tokens are
aligned to it with difflib, in order, and every difference must fall in one
of these declared classes, or it is returned as unexplained:

  marker      a paragraph/point marker's trailing "." / ")" (norm)
  hyphen      poppler's plain mode drops the hyphen of a word wrapped at one,
              so hyphens are removed from both sides before comparing (norm).
              This is the one blind spot: "sub-contractors" vs "subcontractors"
              cannot be told apart, and it is declared, not hidden.
  footnote    a footnote number glued to a word, or standing alone, in the
              reference; the numbers are the document's own, used once each, in order
  table       a block poppler reads column by column: the same tokens in a
              different order (anchored by the first and last words of the block)
  bullet      a bullet glyph ("▪"), removed from both sides
  amendment   the publisher's own "A1" / "O" marks in a consolidation (removed from the text, counted)
  artefact    an exact (reference tokens -> served tokens) pair, listed per
              fixture after a person read it, where poppler itself mis-splits
              or mis-spaces ("documente d" for "documented")

A word cut in two ("account able") or glued ("can not") is none of these.
"""

import difflib
import re
from collections import Counter

from common.moved_numbers import WINDOW, unpaired

_MARKER = re.compile(r"^[A-Za-z0-9]{1,4}(?:\.[0-9]{1,3})?[.)]$")  # "a)", "14.", "1.12." (scoped)
_GLUED = re.compile(r"^(\d{1,3}(?:\.\d{1,3})?)\.([A-Z][\w:,;’()-]*)$")  # "10.Competent", "10.10.The": no space


_PAREN_MARKER = re.compile(r"^\(([A-Za-z0-9]{1,4})\)$")  # "(i)": a list marker printed in brackets
_AMEND_MARK = re.compile(r"^\uf0da(?:A\d+|O)$")  # the consolidation's own "A1" / "O" marks (a declared exclusion)


def _expand(tokens):
    for t in tokens:
        m = _GLUED.match(t)
        if m:
            yield m.group(1) + "."
            yield m.group(2)
        else:
            yield t


def norm(tok: str) -> str:
    m = _PAREN_MARKER.match(tok)
    tok = m.group(1) if m else (tok[:-1] if _MARKER.match(tok) else tok)
    return tok.replace("-", "")


def _drawn_key_ids(data: dict) -> set[str]:
    """Ids of the points whose letter the extractor restored (their marker is drawn, so the second engine
    has no token for it): the first n points of each declared drawn list's paragraph."""
    lists = (data.get("extraction", {}).get("drawn_markers") or {}).get("lists") or []
    ids: set[str] = set()
    for anchor, n in lists:
        number = anchor.rstrip(".")
        for art in data["articles"]:
            for p in art["paragraphs"]:
                if p.get("number") == number:
                    ids.update(q["id"] for q in (p.get("points") or [])[:n])
    return ids


def served_tokens(data: dict) -> list[str]:
    parts: list[str] = []
    drawn = _drawn_key_ids(data)

    def walk(node):
        # a bullet prints no key: its served key is its position, the reference has the glyph
        key = "▪" if re.search(r" bullet \d+$", node.get("label") or "") else node.get("key") or ""
        parts.append("" if node.get("id") in drawn else key)
        parts.append(node.get("text") or "")
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)
        parts.append(node.get("trailing_text") or "")

    for art in data["articles"]:
        for p in art["paragraphs"]:
            parts.append(p.get("number") or "")
            walk(p)
    out = " ".join(parts).split()
    # standalone punctuation belongs to the word before, as in the reference
    merged: list[str] = []
    for t in out:
        if merged and re.fullmatch(r"[,.;:)]+", t):
            merged[-1] += t
        else:
            merged.append(t)
    return merged


def _find(tokens: list[str], needle: list[str], start: int = 0) -> int:
    n = len(needle)
    for i in range(start, len(tokens) - n + 1):
        if tokens[i:i + n] == needle:
            return i
    return -1


def unexplained(reference, served, footnotes, tables=(), artefacts=(), on_headings=(), ops_out=None, compounds=(),
                moved_numbers=False, moved_window=WINDOW, moved_runs=False):
    """Return the differences no declared class explains, as readable strings.

    `tables`: (first words, last words[, has_footnotes=True]) of each block read in another order.
    `artefacts`: ((reference tokens), (served tokens)[, footnote number]) pairs.
    `compounds`: the hyphenated words poppler may print spaced or joined ("risk-sensitive"); a hyphen
    difference in any other word is unexplained.
    `on_headings`: footnote numbers printed on a heading (headings are not in the sequence).
    `moved_runs`: the moved numbers may be several in a row ("19 20"); off, only one at a time.
    `moved_numbers`: a lone paragraph number missing in one place is explained only if the same
    number is extra within common.moved_numbers.WINDOW words of it (the reference prints it beside
    a bullet list); one with no such partner is returned.
    """
    compounds_ok = {c.lower() for c in compounds}
    # bullet glyphs are not compared: poppler prints them in a column apart from their items (the items,
    # and their count, are checked by the gate and the bullet tests)
    ref_raw = list(_expand(t for t in reference if not _AMEND_MARK.match(t) and t != "▪"))
    srv_raw = list(_expand(t for t in served if t != "▪"))
    # a token that is only hyphens is nothing once hyphens are dropped (a dash bullet's place is not a word's)
    ref = [n for n in (norm(t) for t in ref_raw) if n]
    srv = [n for n in (norm(t) for t in srv_raw) if n]
    problems: list[str] = []
    in_table: set[int] = set(on_headings)  # footnote numbers inside a table block or on a heading

    # table blocks: cut out of both sides, compare as bags
    for first, last, *flags in tables:
        has_footnotes = flags[0] if flags else True
        f, l = [norm(w) for w in first.split()], [norm(w) for w in last.split()]
        spans = []
        for side in (ref, srv):
            i = _find(side, f)
            j = _find(side, l, max(i, 0)) if i >= 0 else -1
            if i < 0 or j < 0:
                problems.append(f"table block {first!r}..{last!r} not found on both sides")
                break
            spans.append((i, j + len(l)))
        else:
            (ri, rj), (si, sj) = spans
            block, used = _without_footnotes(ref[ri:rj], footnotes) if has_footnotes else (ref[ri:rj], set())
            in_table |= used
            ref[ri:rj] = block
            rj = ri + len(block)
            if Counter(ref[ri:rj]) != Counter(srv[si:sj]):
                problems.append(f"table block {first!r}..{last!r}: same words expected in any order: "
                                f"{dict(Counter(ref[ri:rj]) - Counter(srv[si:sj]))} / "
                                f"{dict(Counter(srv[si:sj]) - Counter(ref[ri:rj]))}")
            ref = ref[:ri] + ["\0table"] + ref[rj:]
            srv = srv[:si] + ["\0table"] + srv[sj:]

    allowed = {(tuple(norm(t) for t in a), tuple(norm(t) for t in b)): (rest[0] if rest else None)
               for a, b, *rest in artefacts}
    # a positive number on an artefact is the footnote MARKER it replaces (left out of the in-order
    # sequence: poppler orders such markers differently); a negative one is footnote -n's TEXT block
    # that poppler prints mid-paragraph. Either way each must be matched, once, somewhere.
    claimed = {abs(n) for n in allowed.values() if n is not None}
    in_table |= {n for n in allowed.values() if n is not None and n > 0}  # their marker is in the artefact
    seen_claimed: set[int] = set()
    used_artefacts: set = set()
    next_fn = min(footnotes) if footnotes else None
    moved_missing: list = []
    moved_extra: list = []
    sm = difflib.SequenceMatcher(None, ref, srv, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        pa, sb = ref[i1:i2], srv[j1:j2]
        hyphenated = [re.sub(r"[^\w-]+$", "", t).lower() for t in srv_raw[j1:j2] if "-" in t]
        if pa and sb and "".join(pa) == "".join(sb) and hyphenated and len(pa) != len(sb) \
                and all(h in compounds_ok for h in hyphenated):
            continue  # poppler spaced or dropped the hyphen of a DECLARED compound the PDF prints with one
        if (tuple(pa), tuple(sb)) in allowed:
            used_artefacts.add((tuple(pa), tuple(sb)))
            number = allowed[(tuple(pa), tuple(sb))]
            if number is not None:
                seen_claimed.add(abs(number))
            continue
        while next_fn in in_table:
            next_fn += 1
        if next_fn is not None and next_fn in footnotes and sb_matches_without(pa, sb, str(next_fn)):
            next_fn += 1
            continue
        if moved_numbers and ((op == "delete" and pa and all(t.isdigit() for t in pa) and not sb and (moved_runs or len(pa) == 1))
                              or (op == "insert" and sb and all(t.isdigit() for t in sb) and not pa and (moved_runs or len(sb) == 1))):
            for tok in (pa or sb):
                (moved_missing if op == "delete" else moved_extra).append((i1, tok))
            continue
        if ops_out is not None:
            ops_out.append((tuple(pa), tuple(sb)))
        problems.append(f"{op}: reference ...{' '.join(ref[max(0, i1 - 4):i1])} <<{' '.join(pa)}>> "
                        f"{' '.join(ref[i2:i2 + 3])} | served <<{' '.join(sb)}>>")
    for kind, pos, number in unpaired(moved_missing, moved_extra, moved_window):
        problems.append(f"paragraph number {number} is {kind} at reference word {pos} and does not reappear "
                        f"within {moved_window} words on the other side")
    for n in sorted(claimed - seen_claimed):
        problems.append(f"artefact for footnote {n} never matched")
    # a declared artefact that explains nothing is dead weight that would hide a future difference of the
    # same shape: remove it
    for key in allowed:
        if key not in used_artefacts and not (allowed[key] is not None):
            problems.append(f"declared artefact {key[0]} -> {key[1]} explained no difference: remove it")
    while next_fn in in_table:
        next_fn += 1
    if footnotes and next_fn <= max(footnotes):
        problems.append(f"footnote numbers {next_fn}.. not found in the reference text")
    return problems


def _bare(tokens: list[str]) -> list[str]:
    """Tokens with sentence punctuation removed and empty ones dropped."""
    return [t for t in (re.sub(r"[,.;:)]", "", t) for t in tokens) if t]


def sb_matches_without(pa: list[str], sb: list[str], n: str) -> bool:
    """As _matches_without, or equal once punctuation placement is ignored:
    poppler may print a full stop before or after a footnote number, which is
    punctuation, not a word boundary."""
    return _matches_without(pa, sb, n) or _bare(_strip_number(pa, n)) == _bare(sb) and bool(_strip_number(pa, n))


def _strip_number(pa: list[str], n: str) -> list[str]:
    """pa with footnote number n taken out: a token of its own first, else one
    glued to the END of a word (before any punctuation); [] if n is not there."""
    for k, tok in enumerate(pa):
        if re.fullmatch(rf"{n}[,.;:)]*", tok):
            return pa[:k] + pa[k + 1:]
    for k, tok in enumerate(pa):
        m = re.fullmatch(rf"(.+?){n}([,.;:)]*)", tok)
        if m:
            return pa[:k] + [m.group(1) + m.group(2)] + pa[k + 1:]
    return []


def _matches_without(pa: list[str], sb: list[str], n: str) -> bool:
    """Do the reference tokens equal the served ones once footnote number `n`
    is taken out, token boundaries intact? The number either is a token of its
    own (its trailing punctuation then belongs to the word before it) or sits
    glued inside one."""
    for k, tok in enumerate(pa):
        m = re.fullmatch(rf"{n}([,.;:)]*)", tok)
        if m:
            rest = pa[:k] + pa[k + 1:]
            if m.group(1):
                if not k:
                    continue
                rest[k - 1] = rest[k - 1] + m.group(1)
            if rest == sb:
                return True
        for at in (i for i in range(len(tok)) if tok.startswith(n, i)):
            if pa[:k] + [tok[:at] + tok[at + len(n):]] + pa[k + 1:] == sb:
                return True
            # "2015/2366 21," : glued after a spaced number, then punctuation
        if k + 1 < len(pa) and re.fullmatch(rf"{n}([,.;:)]*)", pa[k + 1]):
            tail = re.fullmatch(rf"{n}([,.;:)]*)", pa[k + 1]).group(1)
            if pa[:k] + [tok + tail] + pa[k + 2:] == sb:
                return True
    return False


def _without_footnotes(tokens: list[str], footnotes) -> tuple[list[str], set[int]]:
    """Take the footnote numbers out of a table block's tokens (glued to a word
    or alone), in order, and say which were used. The first number found may be
    any of the document's; each later one must be the next."""
    cand = sorted(footnotes)
    out: list[str] = []
    used: set[int] = set()
    idx = 0
    for tok in tokens:
        for ci in ([idx] if used else range(len(cand))):
            if ci >= len(cand):
                break
            num = str(cand[ci])
            m = re.fullmatch(rf"(.+?){num}([,.;:)]*)|{num}([,.;:)]*)", tok)
            if m:
                if m.group(1):
                    out.append(m.group(1) + m.group(2))
                elif out:
                    out[-1] += m.group(3) or ""
                used.add(cand[ci])
                idx = ci + 1
                break
        else:
            out.append(tok)
    return out, used
