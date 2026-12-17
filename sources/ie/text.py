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
