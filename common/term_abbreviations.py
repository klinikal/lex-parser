"""Short and long forms of defined terms (`term_abbreviations.json`), read once, never copied.

Each group lists forms that are one term (`electronic money`, `e-money`; `EMI`, `electronic money institution`).
`canonical` folds a term and writes every form of a group as the group's first (long) form, so two terms are the same
term exactly when their canonical strings are equal. lex-hub reads the same file.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).with_name("term_abbreviations.json")
_WORD = re.compile(r"[^\W_]+")


def words(text):
    """The words of a term, case folded: hyphens, spaces and punctuation are only separators."""
    return _WORD.findall(str(text).casefold())


def plain(text):
    """A term as one string of folded letters and digits: `E-Money`, `e money` and `emoney` are one."""
    return "".join(words(text))


@lru_cache(maxsize=None)
def groups():
    """[[form, ...]] in the data file, long form first."""
    return json.loads(PATH.read_text(encoding="utf-8"))["groups"]


@lru_cache(maxsize=None)
def _forms():
    """[(letters of a form, words of its group's long form)], longest form first so `e-money institution` goes before `e-money`."""
    out = [(plain(form), tuple(words(group[0])), len(words(form))) for group in groups() for form in group]
    return sorted(out, key=lambda item: -item[2])


@lru_cache(maxsize=65536)
def canonical(text):
    """`plain` after each whole form of a group is replaced by the group's long form. A form is read however its
    words are joined (`e-money`, `e money`, `emoney`)."""
    found, out, at = words(text), [], 0
    while at < len(found):
        for letters, long, size in _forms():
            for take in range(min(len(found) - at, size + 1), 0, -1):
                if "".join(found[at:at + take]) == letters:
                    out.extend(long)
                    at += take
                    break
            else:
                continue
            break
        else:
            out.append(found[at])
            at += 1
    return "".join(out)


def spellings():
    """[(form, canonical)] for every form: the strings a typo is looked for against."""
    return [(form, canonical(form)) for group in groups() for form in group]
