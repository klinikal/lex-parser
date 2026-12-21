"""Common names for the instruments the gateway holds (`instrument_aliases.json`), read once, never copied.

The data file is the one place a name is kept; the gateway reads it to resolve a name, and lex-hub reads the same file.
A name may belong to more than one document (`DPA 2018` is a UK and an Irish Act): the gateway then refuses to pick.
"""

import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).with_name("instrument_aliases.json")


def fold(name):
    """A name folded for comparison: case, runs of spaces, a leading "The" and a final "." ignored; nothing else."""
    words = " ".join(str(name).split()).casefold().rstrip(".")
    return words[4:] if words.startswith("the ") else words


@lru_cache(maxsize=None)
def documents():
    """Every entry of the data file: {"source", "document_id", "aliases"}."""
    return json.loads(PATH.read_text(encoding="utf-8"))["documents"]


def holders(name):
    """[(source, document_id)] that carry `name` in the data file, held or not (the gateway keeps the cached ones)."""
    key = fold(name)
    return [(d["source"], d["document_id"]) for d in documents() if any(fold(a) == key for a in d["aliases"])]

