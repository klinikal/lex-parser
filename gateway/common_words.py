"""The ordinary words `search` will not run a query made only of.

A hand-kept list of English function words, meant to be read and extended: add a word here and nothing else changes.
Keep to function words (articles, prepositions, conjunctions); never a legal or financial word, and never a word whose
presence changes the meaning of a rule (not, shall, may, must, no, nor, any, all, only). There is one list, for every
language served, with no per-language lists: a Swedish or Dutch query is checked against it too, so a word that is
a real word in another language stays off it.

A query word is compared as the search index folds it (lower case, accents removed).
"""

import unicodedata

WORDS = ("the", "and", "of", "to", "a", "in", "or", "for", "is", "with")


def fold(word):
    """A word as the FTS tokenizer folds it for matching: lower case, accents (å, é) removed."""
    return "".join(c for c in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(c))


COMMON = frozenset(fold(word) for word in WORDS)
