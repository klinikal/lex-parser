"""Which cached documents a name (a common abbreviation or an exact title) belongs to.

A name is read from three places: the alias data file (`common/instrument_aliases.json`), the title a cached
document records, and the short titles Ireland resolves. Only cached documents count. The answer is every
holder, never a pick: the caller decides what several holders mean (the registry refuses to guess).
"""

import contextlib
import json
import re
import threading
from functools import lru_cache

from common import instrument_aliases
from gateway import schema

title_key = instrument_aliases.fold
_SFS_NUMBER = re.compile(r"\s*\(\d{4}:\d+\)")  # "Lag (2010:751) om betaltjänster" is "lag om betaltjänster" in speech


@lru_cache(maxsize=None)
def head_title(path, mtime_ns):
    """The `title` a cached file records, read from the head of the file; None if it has none."""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(8192)
    except OSError:
        return None
    found = re.search(r'"title":\s*("(?:[^"\\]|\\.)*")', head)
    return json.loads(found.group(1)) if found else None


def _adapters():
    from gateway import registry  # not at import: the registry imports the adapters, which import this module
    return registry.ADAPTERS


_frozen = threading.local()


@contextlib.contextmanager
def frozen():
    """Within one verb call, read the cached documents' titles once. Resolving a long question asks for the name
    table dozens of times (each a glob and a stat of every cached file); a call is one consistent view of the
    cache, so the table is built on first use and dropped when the outermost call ends. Re-entrant, per thread."""
    depth = getattr(_frozen, "depth", 0)
    if depth == 0:
        _frozen.memo = {}
    _frozen.depth = depth + 1
    try:
        yield
    finally:
        _frozen.depth -= 1
        if _frozen.depth == 0:
            _frozen.memo = None


def _memo(key, build):
    memo = getattr(_frozen, "memo", None) if getattr(_frozen, "depth", 0) else None
    if memo is None:
        return build()
    if key not in memo:
        memo[key] = build()
    return memo[key]


def _recorded_titles():
    """[(source, document_id, title)] over every cached current document that records a title."""
    return _memo("titles", _read_recorded_titles)


def _read_recorded_titles():
    out = []
    for name, adapter in _adapters().items():
        for document_id, path in getattr(adapter, "cache_paths", dict)().items():
            try:
                title = head_title(str(path), path.stat().st_mtime_ns)
            except OSError:
                continue
            if title and "@" not in document_id:
                out.append((name, document_id, title))
    return out


def titles():
    """{folded title: [(source, document_id)]} over every cached document of every source."""
    out = {}
    for name, document_id, title in _recorded_titles():
        out.setdefault(title_key(title), []).append((name, document_id))
    return out


def known_keys():
    """Every folded name `named` could answer for, and a few it cannot (a superset, to rule a phrase out cheaply):
    the aliases, the recorded titles with and without an SFS number, and Ireland's short titles."""
    return _memo("keys", _known_keys)


def _known_keys():
    keys = {title_key(a) for d in instrument_aliases.documents() for a in d["aliases"]}
    for _name, _document_id, title in _recorded_titles():
        keys.update((title_key(title), title_key(_SFS_NUMBER.sub("", title))))
    try:
        from sources.ie.resolve import ALIASES
    except ImportError:  # pragma: no cover
        ALIASES = {}
    return keys | set(ALIASES)


def title_of(source, document_id):
    """The title a cached document records, else None."""
    adapter = _adapters().get(source)
    path = getattr(adapter, "cache_paths", dict)().get(document_id)
    try:
        return head_title(str(path), path.stat().st_mtime_ns) if path is not None else None
    except OSError:
        return None


def named(ref):
    """[(source, document_id, from_alias)] of every cached document `ref` names: by an alias in the data file or by
    its title (the exact title, or a Swedish one without its SFS number). Empty when none."""
    key = title_key(ref)
    if not key:
        return []
    found = {}
    cached = {}

    def held(source, document_id):
        if source not in cached:
            adapter = _adapters().get(source)
            cached[source] = set(adapter.documents()) if adapter is not None else set()
        return document_id in cached[source]

    for source, document_id in instrument_aliases.holders(ref):
        if held(source, document_id):
            found[(source, document_id)] = True
    for source, document_id, title in _recorded_titles():
        if key in (title_key(title), title_key(_SFS_NUMBER.sub("", title)) if source == "se" else None):
            found.setdefault((source, document_id), False)
    try:
        from sources.ie.resolve import ALIASES
    except ImportError:  # pragma: no cover
        ALIASES = {}
    if key in ALIASES and held("ie", "/".join(ALIASES[key])):
        found.setdefault(("ie", "/".join(ALIASES[key])), False)
    return [(source, document_id, alias) for (source, document_id), alias in found.items()]


def year_of(source, document_id, title):
    """The four-digit year in an id, else in the title, else None."""
    for text in (document_id, title or ""):
        found = re.search(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", text)
        if found:
            return int(found.group(1))
    return None


def candidate(source, document_id):
    """One document as an `ambiguous` answer lists it."""
    title = title_of(source, document_id)
    return {"source": source, "document_id": document_id, "title": title, "jurisdiction": schema.JURISDICTIONS.get(source),
            "year": year_of(source, document_id, title)}
