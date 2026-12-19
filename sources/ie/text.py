"""Text helpers shared by the Irish walkers: whitespace, quotes, tokens."""

import re
import unicodedata

OPEN_QUOTE = "\u201c"
CLOSE_QUOTE = "\u201d"

_WS_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([;,.:?!)\]])")
_SPACE_AFTER_OPEN_RE = re.compile(r"([(\[])\s+")


def tidy(text: str) -> str:
    """Collapse whitespace and drop the stray spaces the sources' pretty-printing
    leaves around punctuation ("Part 2 ;" -> "Part 2;", "( S.I. No. 1 )" -> "(S.I. No. 1)").

    Presentation only: the integrity checks compare alphanumeric tokens, so this
    can neither hide nor create a missing word.
    """
    text = _WS_RE.sub(" ", text.replace("\xa0", " ")).strip()
    text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    return _SPACE_AFTER_OPEN_RE.sub(r"\1", text)


# eISB's enacted XML has lost the start of a cross-reference in places and left its ">" behind:
# "means the >Criminal Justice ... Act 2010", "(>S.I. No. 578 of 2019)". No law prints it.
STRAY_GT_RE = re.compile(r"(?:(?<=[\s(\[\u201c\u2018])|^)>(?=[^\s>])")


def strip_stray_gt(text: str) -> str:
    return STRAY_GT_RE.sub("", text)


ORDINAL_RE = re.compile(r"\b(\d+)(st|nd|rd|th)\b")


def ordinal_suffix(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def wrong_ordinals(text: str) -> list[str]:
    """Ordinals such as "25st" or "2th" in `text`."""
    return [m.group(0) for m in ORDINAL_RE.finditer(text) if m.group(2) != ordinal_suffix(int(m.group(1)))]


def tokens(text: str) -> list[str]:
    """Lower-cased alphanumeric words. Punctuation, quotes and spacing are not
    compared: the sources disagree on them (curly or straight quotes, "-" or
    an em dash) and none changes a word."""
    text = unicodedata.normalize("NFKC", text).lower()
    return re.findall(r"[^\W_]+", text)


def squash(text: str) -> str:
    """Alphanumerics only, lower-cased, no spaces: the form used to compare
    against PDF text, whose word breaks are not reliable."""
    return "".join(tokens(text))


def quote_depth(text: str) -> int:
    """Net open double quotes in `text` (curly only; the sources use curly)."""
    return text.count(OPEN_QUOTE) - text.count(CLOSE_QUOTE)
