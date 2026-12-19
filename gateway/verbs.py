"""The gateway verbs. One request shape, one response envelope.

Every public function returns a gateway.schema.response envelope and never
raises. A caller integrates this once; adding a back-end source changes
nothing here except gateway/registry.py's dict.

See docs/specs/prd-v2-gateway.md.
"""

import os
import re
import sqlite3
import threading

from gateway import registry
from gateway import schema
from gateway.schema import response

# Above this many matched provisions, get() refuses rather than returning a
# quiet partial answer. MiCA alone is ~1,250 provisions / ~1.5MB of JSON —
# enough to swamp the context window of the agent that asked for it.
DEFAULT_PROVISION_LIMIT = 200


def _resolve(ref, source):
    """(adapter, document_id, provision_label), or an error envelope.

    Callers check the return with isinstance(result, dict) — an envelope
    means resolution failed and should be returned to the caller as-is.
    """
    if source is not None:
        adapter = registry.adapter_for(source)
        if adapter is None:
            known = ", ".join(sorted(registry.ADAPTERS))
            return response("error", error=f"unknown source {source!r} (known: {known})")
        resolved = adapter.resolve(ref)
        if resolved is None:
            return response(
                "not_found", source=source, error=f"{ref!r} is not a valid {source} reference"
            )
        document_id, provision_label = resolved
        return adapter, document_id, provision_label

    detected = registry.detect(ref)
    if detected is None:
        known = ", ".join(sorted(registry.ADAPTERS))
        return response("not_found", error=f"no source recognised {ref!r} (tried: {known})")
    return detected


def _select(units, provision_label, provision):
    """Narrow `units` to a single named provision.

    Returns (units, wanted) where `wanted` is None if no provision was
    named at all — a document-wide result. An explicit `provision=`
    argument wins over whatever the reference itself resolved to, and
    matches either the citation id ("006.001") or the printed label
    ("Article 6(1)"), because a caller reasonably holds one or the other.
    """
    wanted = provision if provision is not None else provision_label
    if wanted is None:
        return units, None
    selected = [
        u for u in units
        if u["id"] == wanted or u["label"] == wanted or wanted in u.get("ancestor_refs", ())
    ]
    # Guidance paragraphs own their points; selecting a parent includes its
    # descendants, but selecting a point never admits a sibling paragraph.
    if selected and selected[0]["source"] == "guidance":
        prefixes = tuple(u["id"] + "." for u in selected)
        selected = [u for u in units if u in selected or u["id"].startswith(prefixes)]
    return selected, wanted


def get(ref, source=None, granularity="provision", limit=None, offset=0, provision=None):
    """Cache-only read. Never fetches — a miss returns the ingest call to make.

    Oversized results are gated, not truncated: with no explicit `limit`, a
    document with more than DEFAULT_PROVISION_LIMIT provisions returns
    `too_large` and nothing else, with the total and the override in `hint`.
    `limit=0` returns everything; `limit=N`/`offset=M` pages. Returning the
    first 200 of 1,247 unasked would be an answer that looks complete and
    isn't — the exact failure this codebase is built to refuse.
    """
    resolved = _resolve(ref, source)
    if isinstance(resolved, dict):
        return resolved
    adapter, document_id, provision_label = resolved

    try:
        units = adapter.provisions(document_id)
    except Exception as error:
        return response(
            "error",
            source=adapter.NAME,
            error=f"could not read {document_id!r}: {type(error).__name__}: {error}",
        )
    if units is None:
        return response(
            "not_cached",
            source=adapter.NAME,
            error=f"{document_id!r} is not in the local cache",
            hint=f"call ingest with ref={ref!r}",
        )

    units, wanted = _select(units, provision_label, provision)
    if wanted is not None and not units:
        return response(
            "not_found",
            source=adapter.NAME,
            error=f"no provision {wanted!r} in {document_id!r}",
        )

    total = len(units)
    if limit is None and total > DEFAULT_PROVISION_LIMIT:
        return response(
            "too_large",
            source=adapter.NAME,
            result={"total": total, "default_limit": DEFAULT_PROVISION_LIMIT},
            error=f"{total} provisions exceeds the {DEFAULT_PROVISION_LIMIT} default",
            hint=(
                f"re-run with limit=0 for all {total}, or page with "
                f"limit={DEFAULT_PROVISION_LIMIT} and offset=0"
            ),
        )
    if limit is not None:
        units = units[offset:] if limit == 0 else units[offset : offset + limit]

    tree = adapter.document(document_id) if granularity == "document" else None
    result = {"total": total, "returned": len(units)}
    # An adapter may say what a reader must know before treating the text as current.
    notices = getattr(adapter, "warnings", None)
    found = list(notices(document_id)) if notices is not None else []
    # ...and about the units it is returning (a repealed article, a number the source prints twice)
    describe = getattr(adapter, "describe_units", None)
    if describe is not None:
        extra = dict(describe(document_id, units))
        found += extra.pop("warnings", [])
        result.update(extra)
    if found:
        result["warnings"] = found
    return response(
        "ok",
        source=adapter.NAME,
        provisions=units,
        document=tree,
        result=result,
    )


def list_sources():
    """Which sources exist, which verbs each answers, how much is cached."""
    sources = {}
    for name, adapter in registry.ADAPTERS.items():
        try:
            document_count = len(adapter.documents())
        except Exception as error:
            document_count = None
            sources[name] = {
                "verbs": sorted(adapter.CAPABILITIES),
                "documents": None,
                "error": f"{type(error).__name__}: {error}",
            }
            continue
        sources[name] = {
            "verbs": sorted(adapter.CAPABILITIES),
            "jurisdiction": schema.JURISDICTIONS.get(name, "per publisher (EU or UK)"),
            "documents": document_count,
        }
    return response("ok", result={"sources": sources})


def _status(found, skipped):
    """Status of a corpus-wide read: a clean `ok` only if nothing was skipped.

    Hits with unread documents are `partial` (the answer may be missing
    parts of the corpus); no hits with unread documents is `error` (absence
    cannot be established); no hits and nothing skipped is `not_found`.
    """
    if found:
        return "partial" if skipped else "ok"
    return "error" if skipped else "not_found"


def _incomplete_error(verb, found, skipped):
    if not skipped:
        return None
    return f"{verb} incomplete: {len(skipped)} document(s)/source(s) could not be read (see result.skipped)"


def _iter_all_provisions(source, skipped):
    """Every provision from every cached document across every source.

    This is the thing common/query.py could not do: it indexes only
    top-level output/*.json, silently missing output/secondary/ (37
    instruments), output/uk/ (3) and all of FCA — so it answered from
    four documents out of more than forty with no indication anything
    was left out.
    """
    for name, adapter in registry.ADAPTERS.items():
        if source is not None and name != source:
            continue
        try:
            document_ids = adapter.documents()
        except Exception as error:
            skipped.append({"source": name, "document_id": None,
                            "error": f"{type(error).__name__}: {error}"})
            continue
        for document_id in document_ids:
            try:
                units = adapter.provisions(document_id)
            except Exception as error:
                skipped.append({"source": name, "document_id": document_id,
                                "error": f"{type(error).__name__}: {error}"})
                continue
            if units:
                yield from units


# The search index for one `source` filter, kept between calls while nothing it was built from
# has changed: (signature, index). See _index().
_INDEX_CACHE = {}
_DEFINED_TERM = re.compile(r'onder "([^"]+)"$')
_GUIDANCE_KEYS = ("issuer", "doc_type", "legal_weight", "lifecycle_status", "responses_close", "title", "references")


def _prefixed_sources():
    return {name for name, adapter in registry.ADAPTERS.items() if getattr(adapter, "SEARCH_PREFIX", False)}
_INDEX_CACHE_MAX = 2
_INDEX_LOCK = threading.Lock()


def _corpus_signature():
    """What every registered source would be read from right now, or None if that cannot be known.

    Each adapter's `cache_files()` lists the files its documents() and provisions() read; the
    signature is every such path with its size and modification time, plus the adapter's own
    read functions (so a replaced reader is a different corpus). It covers ALL sources even for
    a filtered search, because one source's units can depend on another's cache (guidance
    resolves the acts it cites). An adapter without `cache_files`, or a file that vanishes while
    being listed, gives None, and then nothing is reused.
    """
    parts = []
    for name, adapter in registry.ADAPTERS.items():
        files = getattr(adapter, "cache_files", None)
        if files is None:
            return None
        try:
            stats = []
            for path in files():
                stat = os.stat(path)
                stats.append((str(path), stat.st_size, stat.st_mtime_ns))
        except Exception:
            return None
        parts.append((name, adapter.documents, adapter.provisions, tuple(sorted(stats))))
    return tuple(parts)


def _build_index(source):
    skipped = []
    units = list(_iter_all_provisions(source, skipped))
    connection = sqlite3.connect(":memory:", check_same_thread=False)  # used under _INDEX_LOCK
    connection.execute(
        """
        CREATE VIRTUAL TABLE units USING fts5(
            source UNINDEXED,
            document_id UNINDEXED,
            citation_id UNINDEXED,
            label UNINDEXED,
            url UNINDEXED,
            text
        )
        """
    )
    connection.executemany(
        "INSERT INTO units (source, document_id, citation_id, label, url, text) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(u["source"], u["document_id"], u["id"], u["label"], u["url"], u["text"]) for u in units],
    )
    # Only what a search reads afterwards is kept, never the units themselves: the index already
    # holds their text once, and a kept index is held for the life of the process.
    prefixed = _prefixed_sources()
    defined, extra = {}, {}
    for position, unit in enumerate(units):
        if unit["source"] in prefixed:
            found = _DEFINED_TERM.search(unit["label"])
            if found:
                excerpt = unit["text"][:120]
                defined.setdefault(found.group(1).casefold(), []).append(
                    (position, (unit["source"], unit["document_id"], unit["id"], unit["label"], unit["url"], excerpt, excerpt))
                )
        if unit["source"] == "guidance":
            extra[(unit["source"], unit["document_id"], unit["id"])] = {key: unit[key] for key in _GUIDANCE_KEYS}
    index = {
        "connection": connection,
        "provisions": len(units),
        "documents": len({(u["source"], u["document_id"]) for u in units}),
        "defined": defined,
        "extra": extra,
    }
    return index, skipped


def _index(source):
    """(index, skipped) for a search over `source`. Call with _INDEX_LOCK held.

    Building it reads every cached document, so it is kept and reused, but only while the corpus
    signature is exactly what it was when the index was built: a regenerated, added or removed
    output file changes the signature and the index is rebuilt, so a search still never answers
    from a stale index. An index is kept only if every document was read and no file changed
    while it was being built. LEX_SEARCH_NO_CACHE=1 rebuilds on every call.
    """
    signature = None if os.environ.get("LEX_SEARCH_NO_CACHE") else _corpus_signature()
    kept = _INDEX_CACHE.get(source)
    if signature is not None and kept is not None and kept[0] == signature:
        return kept[1], []
    _INDEX_CACHE.pop(source, None)
    index, skipped = _build_index(source)
    if signature is not None and not skipped and _corpus_signature() == signature:
        if len(_INDEX_CACHE) >= _INDEX_CACHE_MAX:
            _INDEX_CACHE.clear()
        _INDEX_CACHE[source] = (signature, index)
    return index, skipped




def _dutch_search(index, queries, rows, limit):
    """Search adapted for a source whose words are compounds (adapter attribute SEARCH_PREFIX, Dutch): units whose
    label is the definition of a term the query names come first, and words that begin with a one-word query
    (`crypto` -> `cryptoactiva`, `cryptoactivadienstverlener`) fill what the exact match left. Other sources are untouched."""
    prefixed = _prefixed_sources()
    if not prefixed:
        return rows
    connection = index["connection"]
    seen = set()
    out = []

    def add(row):
        key = row[:3]
        if key not in seen:
            seen.add(key)
            out.append(row)

    wanted = {q.strip().casefold() for q in queries}
    for _position, row in sorted(entry for term in wanted for entry in index["defined"].get(term, ())):
        add(row)  # in corpus order, whichever query named the term
    for row in rows:
        add(row)
    words = [q for q in queries if re.fullmatch(r"\w+", q.strip())]
    if words and len(out) < limit:
        marks = ",".join("?" * len(prefixed))
        expr = " OR ".join(f'"{w.strip()}"*' for w in words)
        for row in connection.execute(
            "SELECT source, document_id, citation_id, label, url, "
            "snippet(units, 5, '', '', '...', 12), snippet(units, 5, '**', '**', '...', 12) "
            f"FROM units WHERE units MATCH ? AND source IN ({marks}) ORDER BY rank LIMIT ?",
            (expr, *sorted(prefixed), limit),
        ):
            add(row)
    return out[:limit]


def search(queries, source=None, limit=20):
    """Full-text search across every cached source at once.

    `queries` is a list: query expansion is the caller's job (an agent
    expanding "safeguarding" into "safeguarding", "custody",
    "segregation of client funds"), not this tool's. They are ORed.

    The FTS5 index lives in memory and is never written to disk. It is
    reused between calls only while every output file it was built from
    is unchanged (see _index), so a search can never serve a stale
    answer against a regenerated output file.
    """
    if not queries:
        return response("error", error="search needs at least one query string")
    if source is not None and registry.adapter_for(source) is None:
        known = ", ".join(sorted(registry.ADAPTERS))
        return response("error", error=f"unknown source {source!r} (known: {known})")

    with _INDEX_LOCK:
        return _search_locked(queries, source, limit)


def _search_locked(queries, source, limit):
    index, skipped = _index(source)
    connection = index["connection"]

    # FTS5's own quoting rule: a literal " inside a quoted phrase must be
    # doubled. Without this, a query containing one is malformed syntax
    # and raises rather than simply not matching.
    match_expr = " OR ".join(f'"{q.replace(chr(34), chr(34) * 2)}"' for q in queries)
    try:
        rows = connection.execute(
            "SELECT source, document_id, citation_id, label, url, "
            "snippet(units, 5, '', '', '...', 12), "
            "snippet(units, 5, '**', '**', '...', 12) "
            "FROM units WHERE units MATCH ? ORDER BY rank LIMIT ?",
            (match_expr, limit),
        ).fetchall()
    except sqlite3.Error as error:
        # a query FTS5 cannot parse (a NUL character) is a bad request, not a crash
        return response("error", source=source, error=f"search could not run {queries!r}: {error}")

    rows = _dutch_search(index, queries, rows, limit)
    hits = [
        {
            "source": row[0],
            "document_id": row[1],
            "id": row[2],
            "label": row[3],
            "url": row[4],
            "text": row[5],
            "snippet": row[6],
        }
        for row in rows
    ]
    for hit in hits:
        hit.update(index["extra"].get((hit["source"], hit["document_id"], hit["id"]), {}))
    return response(
        _status(bool(hits), skipped),
        source=source,
        provisions=hits,
        result={"documents_indexed": index["documents"], "provisions_indexed": index["provisions"],
                "skipped": skipped},
        error=_incomplete_error("search", bool(hits), skipped),
    )


def define(term, source=None):
    """Exact glossary lookup — canonical term or any alias. Not fuzzy.

    A source that has no glossary reports `unsupported`, not `error`:
    FCA's Glossary endpoint isn't built, and that is a capability it
    lacks rather than a failure.
    """
    if source is not None:
        adapter = registry.adapter_for(source)
        if adapter is None:
            known = ", ".join(sorted(registry.ADAPTERS))
            return response("error", error=f"unknown source {source!r} (known: {known})")
        adapters = [adapter]
    else:
        adapters = list(registry.ADAPTERS.values())

    usable = [a for a in adapters if "define" in a.CAPABILITIES]
    if not usable:
        return response("unsupported", source=source)

    wanted = term.lower()
    found = []
    skipped = []
    for adapter in usable:
        try:
            document_ids = adapter.documents()
        except Exception as error:
            skipped.append({"source": adapter.NAME, "document_id": None,
                            "error": f"{type(error).__name__}: {error}"})
            continue
        for document_id in document_ids:
            try:
                entries = adapter.definitions(document_id)
            except Exception as error:
                skipped.append({"source": adapter.NAME, "document_id": document_id,
                                "error": f"{type(error).__name__}: {error}"})
                continue
            for entry in entries:
                aliases = [a.lower() for a in entry.get("aliases", [])]
                if entry["term"].lower() == wanted or wanted in aliases:
                    found.append({"source": adapter.NAME, "document_id": document_id, **entry})

    # An entry that only points elsewhere ("has the meaning given by section 766C": `kind` "signpost", set by
    # sources/au) goes after the real definitions; every other entry keeps its order (the sort is stable).
    found.sort(key=lambda entry: entry.get("kind") == "signpost")
    return response(
        _status(bool(found), skipped),
        source=source,
        result={"definitions": found, "skipped": skipped},
        error=_incomplete_error("definition lookup", bool(found), skipped),
    )


def validate(citation, quote=None, source=None, provision=None):
    """Does this citation exist, and is this quote genuine?

    Three outcomes must stay distinct:
      exists False        -- checked, genuinely absent
      quote_found False   -- exists, but the quote isn't in it
      status "error"      -- COULD NOT CHECK

    The third is not the first. Reporting exists:False for a read failure
    is the bug sources/fca/lookup.py was corrected for; the same mistake
    one layer up would be just as misleading.
    """
    if quote is not None and not quote.strip():
        return response("error", source=source, error="quote must contain non-whitespace text")
    resolved = _resolve(citation, source)
    if isinstance(resolved, dict):
        return resolved
    adapter, document_id, provision_label = resolved

    try:
        units = adapter.provisions(document_id)
    except Exception as error:
        return response(
            "error",
            source=adapter.NAME,
            error=f"could not check {citation!r}: {type(error).__name__}: {error}",
        )

    if units is None:
        return response(
            "not_cached",
            source=adapter.NAME,
            error=f"{document_id!r} is not in the local cache",
            hint=f"call ingest with ref={citation!r}",
        )

    units, wanted = _select(units, provision_label, provision)

    # An FCA citation resolves to one provision on its own; an EU/UK
    # reference names a whole document unless the caller adds
    # provision=. Without this distinction a quote was checked against
    # every provision in the document, so text lifted from Article 90
    # would "verify" a citation to Article 3 — precisely the
    # hallucination this verb exists to catch. The check still runs, but
    # the caller is told which question was actually answered.
    scope = "provision" if wanted is not None else "document"

    if not units:
        return response(
            "ok",
            source=adapter.NAME,
            result={"exists": False, "quote_found": None, "scope": scope},
        )

    quote_found = None
    if quote is not None:
        normalized_quote = " ".join(quote.split())
        match = next((u for u in units if normalized_quote in " ".join(u["text"].split())), None)
        quote_found = match is not None
        if quote_found:
            units = [match]

    result = {"exists": True, "quote_found": quote_found, "scope": scope}
    # An adapter may say whether what exists is law in force (a repealed article still "exists" as a stub).
    describe = getattr(adapter, "describe_units", None)
    if describe is not None:
        result.update(describe(document_id, units))
    return response(
        "ok",
        source=adapter.NAME,
        provisions=units[:1],
        result=result,
    )


# Underlying entry points return three different status vocabularies.
# "incomplete" maps to ok on purpose: sources.uk writes the JSON regardless
# so an agent can inspect what was produced, and the invariant problems
# travel in `error` rather than being hidden.
_INGEST_STATUS = {
    "ok": "ok",
    "incomplete": "ok",
    "blocked": "blocked",
    "not_found": "not_found",
}


def ingest(ref, source=None, force=False):
    """Fetch, parse and cache. The ONLY verb with side effects.

    Touches the network, may drive a browser, may take tens of seconds,
    and writes new files under output/. Deliberately separate from get()
    so a consumer never gets a surprise fetch behind what looked like a
    read.
    """
    resolved = _resolve(ref, source)
    if isinstance(resolved, dict):
        return resolved
    adapter, _document_id, _provision_label = resolved

    if "ingest" not in adapter.CAPABILITIES:
        return response("unsupported", source=adapter.NAME)

    try:
        result = adapter.ingest(ref, force=force)
    except Exception as error:
        return response(
            "error",
            source=adapter.NAME,
            error=f"{type(error).__name__}: {error}",
        )

    # EBA refuses to write a failed invariant check; unlike UK, there is no
    # incomplete document available to inspect, so it cannot be reported ok.
    if adapter.NAME == "guidance" and result.get("status") == "incomplete":
        status = "error"
    else:
        status = _INGEST_STATUS.get(result.get("status"), "error")
    return response(
        status,
        source=adapter.NAME,
        result=result,
        error=result.get("error"),
    )
