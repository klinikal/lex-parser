"""Which defined terms a `define` lookup means when the term as typed is not held.

An exact term always wins and never reaches this module. Otherwise the asked term is read, in order, as the same
words with other hyphens, spaces or case (`emoney` for `e-money`); as the short or long form of the term held
(`EMI` for `electronic money institution`, from `common/term_abbreviations.json`); then with a small typo, by the
rules `search` uses (`gateway/forgiving.allowed`: nothing under five letters, one edit up to seven, two beyond, the
first letter right). Each match says which reading found it. More than one distinct term at the winning reading is
a list of candidates, never a pick; nothing found carries the nearest held terms.
"""

from common import term_abbreviations as abbreviations
from gateway import forgiving

NEAREST = 5  # nearest held terms named when nothing matches


def _first(keys, wanted):
    """The keys at the smallest edit distance from `wanted` within the typo allowance, as {key: distance}."""
    limit = forgiving.allowed(wanted)
    best, out = limit + 1, {}
    if not limit:
        return out
    for key, canon in keys.items():
        if canon[:1] != wanted[:1] or abs(len(canon) - len(wanted)) > limit:
            continue
        distance = forgiving._distance(wanted, canon, limit)
        if distance <= limit and distance <= best:
            if distance < best:
                best, out = distance, {}
            out[key] = distance
    return out


def match(asked, held):
    """[(held key, reason, detail)] for the held terms `asked` means, [] if none; reason is "variant", "short_long_form" or "typo".

    `held` is every held term, folded to lower case. One result term may stand for several keys that are one term."""
    keys = {key: abbreviations.canonical(key) for key in dict.fromkeys(held)}
    plain, canon = abbreviations.plain(asked), abbreviations.canonical(asked)
    if not plain:
        return []
    found = [(k, "variant", "same words; hyphen, space and case do not matter") for k in keys if abbreviations.plain(k) == plain]
    found += [(k, "short_long_form", f"{asked!r} and {k!r} are two forms of one term (common/term_abbreviations.json)")
              for k, c in keys.items() if c == canon and abbreviations.plain(k) != plain]
    if found:
        return found
    near = _first(keys, canon)
    for form, form_canon in abbreviations.spellings():  # a typo in a short or long form: emonye -> e-money = electronic money
        if abbreviations.plain(form) != plain and forgiving._distance(plain, abbreviations.plain(form), forgiving.allowed(plain)) <= forgiving.allowed(plain):
            for k, c in keys.items():
                if c == form_canon:
                    near.setdefault(k, 1)
    return [(k, "typo", f"{asked!r} read as {k!r}: {d} edit(s)") for k, d in sorted(near.items(), key=lambda x: (x[1], x[0]))]


def nearest(asked, held):
    """Up to NEAREST held terms the caller may have meant: terms that contain the asked words or sit a few edits away."""
    canon = abbreviations.canonical(asked)
    if not canon:
        return []
    scored = {}
    for key in dict.fromkeys(held):
        other = abbreviations.canonical(key)
        if len(canon) >= 3 and (canon in other or (len(other) >= 3 and other in canon)):
            scored[key] = (0, len(other))
        elif (d := forgiving._distance(canon, other, 3)) <= 3:
            scored[key] = (d, len(other))
    return sorted(scored, key=lambda k: (scored[k], k))[:NEAREST]
