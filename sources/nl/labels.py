"""Dutch citation labels. Pure; shared by the walker and the reference resolver
so a label a caller types is byte-identical to the one the parser emits.

`fold()` is the other half: the form in which a label the parser emitted and the same
citation as a person types it (case, `tweede lid` / `lid 2`, `onderdeel b` / `onder b`, quoted
or bare terms, missing commas) compare equal. The gateway adapter resolves a typed pinpoint by
folding it and looking it up among the folded labels of the cached document, so every label the
parser serves can be typed back (`check_nl_document` fails a document whose folded labels collide)."""

import re
import unicodedata

_ORDINALS = (
    "eerste", "tweede", "derde", "vierde", "vijfde", "zesde", "zevende", "achtste",
    "negende", "tiende", "elfde", "twaalfde", "dertiende", "veertiende", "vijftiende",
    "zestiende", "zeventiende", "achttiende", "negentiende", "twintigste",
)
ORDINAL_WORDS = {w: i for i, w in enumerate(_ORDINALS, 1)}
DASHES = {"–", "-", "—", "•", "·", "−"}


def article_label(number):
    return f"artikel {number}"


def lid_label(article, number):
    """'artikel 3:17a, tweede lid'. Numbered leden are cited as ordinal words; a
    lid numbered other than 1..20 ("1a", 21) is cited 'lid 1a', as BWB prints it."""
    if number.isdigit() and 1 <= int(number) <= len(_ORDINALS):
        return f"{article}, {_ORDINALS[int(number) - 1]} lid"
    return f"{article}, lid {number}"


def ordinal(n):
    """'tweede' for 2 (to twentieth); beyond that the bare number."""
    return _ORDINALS[n - 1] if 1 <= n <= len(_ORDINALS) else str(n)


def point_label(parent, key, depth, position):
    """A keyed list item. Dutch drafting cites letters as 'onderdeel b' of a lid and
    numbers ('1°', '2.') as 'onder 1°'; below the first level everything is 'onder'.
    Dash items have no key and are cited by their position among the dashes of
    their scope (the dashes are unnumbered in the source: this number is counted)."""
    if key in DASHES:
        return f"{parent}, gedachtestreepje {position}"
    numbered = key[:1].isdigit()
    return f"{parent}, {'onderdeel' if depth == 0 and not numbered else 'onder'} {key}"


def alinea_label(parent, n):
    """An unnumbered paragraph of text, cited by its place: 'artikel 1, tweede alinea'.
    The number is counted, not printed."""
    return f"{parent}, {ordinal(n)} alinea" if n <= len(_ORDINALS) else f"{parent}, alinea {n}"


def definition_label(parent, term):
    """A definition, cited by the defined term as Dutch drafting does ('onder het begrip X',
    in lists of definitions 'onder "X"'): 'artikel 1:1, onder "aanbieden"'."""
    return f'{parent}, onder "{term}"'


def table_label(parent, number):
    """'artikel 7, tabel 1': the number is the caption's own ('Tabel 1.') when it prints
    one, else the table's position among the tables of its scope."""
    return f"{parent}, tabel {number}"


def unmarked_label(parent, position):
    """A list item the source prints no marker for (BWB `ongemarkeerd` list) and that is not
    a definition. Cited by its position, said so in the label itself."""
    return f"{parent}, ongemarkeerd onderdeel (positie {position})"


def twin_label(article, status, date):
    """The second article of the same printed number (a repealed one and its re-inserted
    successor): told apart by the date from the toestand, never by a counter."""
    phrase = {"vervallen": "vervallen per", "nog_niet_in_werking": "in werking per"}.get(status, "geldend vanaf")
    return f"{article} ({phrase} {date})" if date else f"{article} ({phrase.split()[0]})"


def repeated_label(label, n):
    """The n-th (n >= 2) sibling that the source itself numbers with the same marker
    (Wft 4:8 prints a lid 7 twice, Wft 1:1 an onderdeel s twice): kept, never merged or
    dropped, and told apart in the label."""
    return f"{label} (herhaald nummer, {n}e)"


def definition_term(label):
    """The defined term of a label that ends in `onder "term"`, else None."""
    found = re.search(r'onder "([^"]+)"$', label)
    return found.group(1) if found else None


_QUOTES = '"\u201c\u201d\u201e\u201f\u00ab\u00bb'
_ORD_PHRASE = re.compile(r"\b(" + "|".join(sorted(ORDINAL_WORDS, key=len, reverse=True)) + r")\s+(lid|alinea)\b")
_KEYWORDS = re.compile(
    r"(?<!,)\s+(?=(?:lid \d|onder\b|onderdeel\b|alinea \d|gedachtestreepje\b|tabel\b|ongemarkeerd\b|\(herhaald\b|\(vervallen per\b|\(in werking per\b))"
)


def fold(text):
    """Canonical comparison form of a citation or label (see the module docstring). Pure and idempotent."""
    t = unicodedata.normalize("NFKC", text or "").casefold()
    t = t.replace("\u2019", "'").replace("\u2018", "'")
    t = " ".join(t.split())
    # quoted terms are opaque: protect them while the structure words are normalised
    quoted = []

    def stash(match):
        quoted.append(match.group(1).strip())
        return f"\x00{len(quoted) - 1}\x00"

    t = re.sub(f"[{_QUOTES}]([^{_QUOTES}]*)[{_QUOTES}]", stash, t)
    t = re.sub(r"^art(?:ikel|\.)?\s*(?=\d)", "artikel ", t)
    t = _ORD_PHRASE.sub(lambda m: f"{m.group(2)} {ORDINAL_WORDS[m.group(1)]}", t)
    t = re.sub(r"\bonderde(?:el|len)\b", "onder", t)
    t = _KEYWORDS.sub(", ", t)
    t = re.sub(r"\s*,\s*", ", ", t).strip(" ,.")
    t = re.sub(r"^deel (?=\S+$)", "titeldeel ", t)
    for i, term in enumerate(quoted):
        t = t.replace(f"\x00{i}\x00", term)
    return t
