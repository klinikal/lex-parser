"""What `search` does when the words as typed find nothing: typo correction and a ranked looser match.

Both read the vocabulary of the FTS5 table a search already uses (an `fts5vocab` view of it, made and dropped inside
one call), so the index path and the JSON path, which hold the same table, see the same words and answer alike. Nothing
here is stored: no schema, no index change.

`plan` is the one entry point. It is handed the queries of a search that found nothing and returns the match
expression of each looser leg, the corrections it made and the words that occur nowhere.
"""

import re

from gateway import common_words

CROWDED = 0.10        # a word in more than this share of the provisions says nothing (but is kept if no other word is left)
CROWDED_FLOOR = 200   # ...and in a small corpus a word is crowded only past this many provisions
MAX_TERMS = 6         # the rarest words that rank a looser match: 6 words make 15 pairs
MIN_TYPO_LENGTH = 5   # shorter words are never corrected: one edit changes the word
MIN_HELD = 2          # a word is a correction only if it is in this many provisions (a one-off is a stray, not a word)
# Question and function words of English, Swedish and Dutch that the looser legs (corrected, any_words) never rank on or
# correct. Apart from gateway/common_words.py on purpose: that list decides what `search` refuses to run at all.
QUESTION_WORDS = frozenset(common_words.fold(w) for w in """
        what whats which who whom whose when where why how does do did is are was were be been being can could should would will  shall must may might has have had about on at by from into onto over under than then there these those this that it its  as if not no any all some such compare swedish english dutch between among under per whether while also but so how many much
    vad vilka vilken vilket vem nar var varfor hur gor gora far fa ska skall kan kunde bor har hade ar var om pa av fran till  med mot under over enligt finns fraga kap kapitlet och eller att som en ett det den de dem sig hos inte  wat welke wie wanneer waar waarom hoe doet zijn is was kan moet mag heeft hebben over op van voor met door bij naar uit  het een de en of dat die dit niet er als""".split())
_QUOTED = re.compile(r'["\u201c]([^"\u201d]+)["\u201d]')
_WORD = re.compile(r"[^\W_]+")


def _tokens(text):
    return [common_words.fold(w) for w in _WORD.findall(str(text))]


def quoted_phrase(query):
    """The words inside the first double-quoted run of two or more words in `query`, or None: `exact phrase: "x y" in law`."""
    for found in _QUOTED.findall(query):
        if len(_tokens(found)) > 1:
            return found.strip()
    return None


def _phrase(words):
    return '"' + " ".join(w.replace('"', '""') for w in words) + '"'


def _distance(a, b, limit):
    """Edit distance of two words (a swap of neighbours counts one), or limit + 1 once it must exceed `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    older, before = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            row[j] = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                row[j] = min(row[j], older[j - 2] + 1)
        if min(row) > limit:
            return limit + 1
        older, before = before, row
    return before[-1]


def allowed(word):
    """How many edits a word may be from the word it is corrected to: none for a short word, one up to seven
    letters, two beyond (a number is never corrected)."""
    if len(word) < MIN_TYPO_LENGTH or any(c.isdigit() for c in word):
        return 0
    return 1 if len(word) < 8 else 2


_KEPT = {}  # (id(connection), table) -> (connection, total_changes, [(term, provisions)]); a few, the newest kept
_KEPT_MAX = 4


class Vocabulary:
    """The words of one FTS5 table, with the number of provisions each is in. Use as a context manager.

    The word list is read once per table and kept while the connection has made no change to it (a search that
    corrects spelling then costs a lookup, not a scan of the vocabulary)."""

    def __init__(self, connection, table):
        self.connection, self.table = connection, table

    def __enter__(self):
        self.view = "temp.vocab_" + re.sub(r"\W", "_", self.table)
        self.connection.execute(f"DROP TABLE IF EXISTS {self.view}")
        self.connection.execute(f"CREATE VIRTUAL TABLE {self.view} USING fts5vocab(main, {self.table}, 'row')")
        return self

    def __exit__(self, *_):
        self.connection.execute(f"DROP TABLE IF EXISTS {self.view}")

    def counts(self, words):
        """{word: provisions it is in} for the words that occur at all."""
        words = list(words)
        if not words:
            return {}
        marks = ",".join("?" * len(words))
        return dict(self.connection.execute(f"SELECT term, doc FROM {self.view} WHERE term IN ({marks})", words))

    def terms(self):
        key = (id(self.connection), self.table)
        kept = _KEPT.get(key)
        if kept is None or kept[0] is not self.connection or kept[1] != self.connection.total_changes:
            if len(_KEPT) >= _KEPT_MAX:
                _KEPT.pop(next(iter(_KEPT)))
            kept = _KEPT[key] = (self.connection, self.connection.total_changes,
                                 self.connection.execute(f"SELECT term, doc FROM {self.view}").fetchall())
        return kept[2]

    def size(self):
        """About how many provisions the table holds: the most any one word is in."""
        return max((doc for _term, doc in self.terms()), default=0)

    def nearest(self, word):
        """(the held word closest to `word`, provisions it is in), or None. Ties go to the commoner word. The first
        letter must agree: a typo rarely spoils it, and a word of another language sits one edit away from many."""
        limit = allowed(word)
        if not limit:
            return None
        best = None
        for term, doc in self.terms():
            if term[0] != word[0] or doc < MIN_HELD or abs(len(term) - len(word)) > limit:
                continue
            if (d := _distance(word, term, limit)) <= limit and (best is None or (d, -doc) < best[:2]):
                best = (d, -doc, term, doc)
        return None if best is None else (best[2], best[3])


def plan(connection, table, queries, common=common_words.COMMON):
    """What the looser legs would run, for `queries` that found nothing as typed.

    Returns {"terms": every word looked up, "unmatched": words held nowhere (after correction), "corrections":
    [{"from", "to"}], "corrected": a match expression (all the words, corrected) or None if nothing was corrected,
    "loose": a match expression (see `loose`) or None, "loose_terms": the words it ranks on}. A word is crowded (said nothing) when it is in
    more than CROWDED of the provisions of the table."""
    with Vocabulary(connection, table) as vocabulary:
        corrections, unmatched, terms, corrected_parts, loose_parts, loose_terms = [], [], [], [], [], []
        crowded = max(CROWDED_FLOOR, CROWDED * vocabulary.size())
        for query in queries:
            phrases = [p for p in (_tokens(m) for m in _QUOTED.findall(query)) if len(p) > 1]
            # what was quoted is what was asked for: with a quoted phrase the words around it ("exact phrase:") are not searched
            words = [w for w in dict.fromkeys(_tokens(" ".join(" ".join(p) for p in phrases) if phrases else query)) if w not in common]
            words = [w for w in words if not w.isdigit() and len(w) > 1 and w not in QUESTION_WORDS]
            held = vocabulary.counts(words)
            kept, changed = {}, False  # word as used -> provisions it is in
            for word in words:
                terms.append(word)
                if word in held:
                    kept[word] = held[word]
                    continue
                near = vocabulary.nearest(word)
                if near is not None:
                    corrections.append({"from": word, "to": near[0]})
                    changed = True
                    kept[near[0]] = near[1]
                else:
                    unmatched.append(word)
            if changed:
                corrected_parts.append(_phrase(list(kept)) if len(kept) == 1 else "(" + " AND ".join(_phrase([w]) for w in kept) + ")")
            useful = [w for w in kept if kept[w] <= crowded] or list(kept)
            useful = sorted(useful, key=lambda w: (kept[w], w))[:MAX_TERMS]
            loose_terms.extend(useful)
            loose_parts.extend(_phrase(p) for p in phrases)
            # at least two of the words must be in one provision: one word alone is not an answer to a question
            loose_parts.extend(f"({_phrase([a])} AND {_phrase([b])})" for i, a in enumerate(useful) for b in useful[i + 1:])
        return {"terms": list(dict.fromkeys(terms)), "unmatched": list(dict.fromkeys(unmatched)),
                "corrections": [dict(t) for t in {tuple(c.items()): c for c in corrections}.values()],
                "corrected": " OR ".join(corrected_parts) or None, "loose": " OR ".join(loose_parts) or None,
                "loose_terms": list(dict.fromkeys(loose_terms))}
