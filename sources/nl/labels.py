"""Dutch citation labels. Pure; shared by the walker and the reference resolver
so a label a caller types is byte-identical to the one the parser emits."""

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


def point_label(parent, key, depth, position):
    """depth 0 = 'onderdeel b' of a lid, deeper = 'onder 1°' of an onderdeel.
    Unlettered items are cited by what they are: a dash item or a bare item."""
    if key in DASHES:
        return f"{parent}, gedachtestreepje {position}"
    if not key:
        return f"{parent}, alinea {position}"
    return f"{parent}, {'onderdeel' if depth == 0 else 'onder'} {key}"
