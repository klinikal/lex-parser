"""Which inline <Text> elements actually DEFINE a term.

Justice Canada marks every use of a defined term in running text with <DefinedTermEn>, so a <Text> that
merely refers to one ("... of the definition foreign bank in section 2") carries the element too. An
inline glossary site is a Text in which a term is followed by the verb that defines it ("X means",
"X includes", "X has the same meaning as", "X of a body corporate is a person who"), and is not preceded by
"definition"/"defining" (a cross-reference to somebody else's definition).

Shared by the parser (sources.ca.laws) and the invariant (sources.ca.invariants.check_ca_document), so the
glossary and the count of sites it is reconciled against use one rule. Not a claim that Parliament's
drafting is parsed: a drafting form this rule does not know is left OUT of the glossary (the text is still
served), never invented into it.
"""

import re

_GAP = re.compile(r"^\s*(?:,\s*(?:and|or)?|and|or)\s*$", re.I)
_REFERS = re.compile(r"\b(?:definitions?|defining)\s*$", re.I)
_BARE_VERB_BLOCKERS = {"that", "which", "who", "where", "if", "when"}


def _flatten(text_element):
    """(text, [(start, end, term)]) of the element's text, inline markup concatenated as in the source."""
    out, spans = [], []
    size = 0

    def add(piece):
        nonlocal size
        out.append(piece)
        size += len(piece)

    def walk(node):
        if node.text:
            add(node.text)
        for child in node:
            if child.tag == "DefinedTermEn":
                start = size
                add("".join(child.itertext()))
                spans.append((start, size, " ".join("".join(child.itertext()).split())))
            else:
                walk(child)
            if child.tail:
                add(child.tail)

    walk(text_element)
    return "".join(out), spans


def _defines(after):
    """True when the text following a term (or run of terms) is a defining predicate."""
    window = re.split(r"[;:]", after, maxsplit=1)[0]
    words = window.split()[:16]
    for i, raw in enumerate(words):
        word = raw.strip(",.()“”").lower()
        if word in ("means", "mean", "includes", "include"):
            return True
        if word in ("has", "have") and [w.strip(",.").lower() for w in words[i + 1:i + 3]] in (
                ["the", "meaning"], ["the", "meanings"], ["the", "same"]):
            return True
        if word in ("is", "are") and i <= 6 and not _BARE_VERB_BLOCKERS & {w.strip(",.").lower() for w in words[:i]}:
            return True
    return False


def inline_terms(text_element):
    """The terms this <Text> defines inline, in order; [] when it only uses or cites defined terms."""
    text, spans = _flatten(text_element)
    if not spans:
        return []
    groups, group = [], [spans[0]]
    for span in spans[1:]:
        if _GAP.match(text[group[-1][1]:span[0]]):
            group.append(span)
        else:
            groups.append(group)
            group = [span]
    groups.append(group)
    terms = []
    for group in groups:
        if _REFERS.search(text[:group[0][0]]):
            continue
        if _defines(text[group[-1][1]:]):
            terms += [t for _s, _e, t in group if t and t not in terms]
    return terms


_LEFTOVER = re.compile(r"[\W_]+|\b(?:or|ou|et)\b", re.I)


def is_repealed_text(text_element):
    """True for a <Text> that is only a "[Repealed, ...]" stub: alone, or after the term(s) it used to
    define (`<DefinedTermEn>x</DefinedTermEn><Repealed>[Repealed, ...]</Repealed>`), or before a French
    gloss. Any other prose in the Text makes it live text."""
    if text_element.find("Repealed") is None:
        return False
    leftover = [text_element.text or ""]
    for child in text_element:
        if child.tag not in ("Repealed", "DefinedTermEn", "DefinedTermFr"):
            return False
        leftover.append(child.tail or "")
    return not _LEFTOVER.sub("", "".join(leftover)).strip()
