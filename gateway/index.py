"""The persistent index every read verb answers from: one SQLite file, derived from `output/`.

The JSON files stay the record of each parse; this file is a cache of what the adapters
return from them and can be deleted at any time (it is rebuilt on the next call). The
indexer never parses a document itself: it calls `adapter.provisions()`, `warnings()` and
`definitions()`, so the adapters stay the only code that turns a document into units.

An adapter is indexed when it has `cache_paths()` ({document_id: path} for every id in
`documents()`); one without it (a test double, a future source) is read from its JSON as
before. `shared_files()` is optional: files every document of that source depends on.

Freshness: a document's rows are replaced when its file's size, modification time or identity (inode,
ctime) differs from what `documents` records, or when the code that produces its units changed (a hash of
the adapter, its `sources/<x>/` package and the `common/`/`gateway/` modules they import: see `_code_print`).
A document that failed to index keeps its stamp too, and is tried again only when one of those changes. That comparison (`sweep`) runs once when a process first reads,
after `ingest`, at the end of a regen script and on `gateway.cli reindex`. LEX_INDEX_CHECK=always
runs it before every call; =never skips the start-up run (an index with nothing yet is still
filled). LEX_INDEX=off reads the JSON on every call; LEX_INDEX_PATH moves the file.

Every function here that a verb calls returns None or a fallback marker rather than raising.
"""

import collections
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from common.paths import OUTPUT_DIR
from gateway import registry, schema
from gateway import scope as scoping

SCHEMA = 9  # 9: indexes on definitions and definition_keys (doc, pos); the stamp carries a code fingerprint, a file identity and is kept for failed documents. 5: units.data carries `_place` (heading and within; see schema.place). 6: index units_doc_unit. 7: guidance units carry `tags`; 8: FCA rules carry their section and chapter as ancestor_refs
BUSY_SECONDS = 5  # how long a read waits for another process's write before reading the JSON instead
RETRY_SECONDS = 30  # after a sweep could not take the write lock, how long a read serves the index as it is before trying again
DEFINED_TERM = re.compile(r'onder "([^"]+)"$')
LOCK = threading.RLock()

_SCHEMA_SQL = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value);
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL, document_id TEXT NOT NULL, source_ord INTEGER NOT NULL, seq INTEGER NOT NULL,
    jurisdiction TEXT, issuer TEXT, layer TEXT,
    path TEXT, size INTEGER, mtime_ns INTEGER, stamp TEXT,
    units INTEGER NOT NULL DEFAULT 0, warnings TEXT, facts TEXT,
    error TEXT, definitions_error TEXT, index_error TEXT,
    UNIQUE (source, document_id)
);
CREATE TABLE source_errors (source TEXT PRIMARY KEY, source_ord INTEGER NOT NULL, error TEXT NOT NULL);
CREATE TABLE units (
    id INTEGER PRIMARY KEY, doc INTEGER NOT NULL, pos INTEGER NOT NULL,
    unit_id, label, url, text, text_at INTEGER NOT NULL, data TEXT NOT NULL, term, rep INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX units_doc ON units (doc, pos);
CREATE INDEX units_doc_unit ON units (doc, unit_id);
CREATE INDEX units_term ON units (term) WHERE term IS NOT NULL;
CREATE INDEX units_rep ON units (id) WHERE rep = 1;
CREATE TABLE refs (doc INTEGER NOT NULL, ref NOT NULL, pos INTEGER NOT NULL);
CREATE INDEX refs_ref ON refs (doc, ref);
CREATE TABLE definitions (doc INTEGER NOT NULL, pos INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE definition_keys (doc INTEGER NOT NULL, pos INTEGER NOT NULL, key TEXT NOT NULL);
CREATE INDEX definitions_doc_pos ON definitions (doc, pos);
CREATE INDEX definition_keys_doc ON definition_keys (doc, pos);
CREATE INDEX definition_keys_key ON definition_keys (key);
CREATE VIRTUAL TABLE units_fts USING fts5(text, content='units', content_rowid='id');
"""

_connection = None
_connection_path = None
_swept = set()  # sources brought up to date by this process (LEX_INDEX_CHECK default)
_checked = {}  # source -> when this process last found it up to date
_retry_after = {}  # source -> time.monotonic() before which a read does not try to sweep it again (the write lock was held)
_code_prints = {}  # adapter file -> fingerprint of the code that produces its units, computed once per process
last_error = None


def path():
    override = os.environ.get("LEX_INDEX_PATH")
    return Path(override) if override else OUTPUT_DIR / ".index" / "lex.sqlite"


def enabled():
    return os.environ.get("LEX_INDEX", "").lower() != "off"


def indexed(adapter):
    return callable(getattr(adapter, "cache_paths", None))


def _open(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(target), timeout=BUSY_SECONDS, check_same_thread=False, isolation_level=None)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    connection.execute("PRAGMA cache_size=-16000")
    have = connection.execute("SELECT name FROM sqlite_master WHERE name='meta'").fetchone()
    if have and (connection.execute("SELECT value FROM meta WHERE key='schema'").fetchone() or (None,))[0] == str(SCHEMA):
        return connection
    if have:
        raise sqlite3.DatabaseError("index schema is another version")
    connection.execute("BEGIN IMMEDIATE")  # two processes starting together: one builds, the other waits
    try:
        if not connection.execute("SELECT name FROM sqlite_master WHERE name='meta'").fetchone():
            for statement in _SCHEMA_SQL.split(";\n"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute("INSERT INTO meta VALUES ('schema', ?)", (str(SCHEMA),))
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    return connection


def _remove(target):
    for suffix in ("", "-wal", "-shm"):
        try:
            Path(str(target) + suffix).unlink()
        except FileNotFoundError:
            pass


def connect():
    """The one open connection (use under LOCK), or None when the index cannot be used."""
    global _connection, _connection_path, last_error
    target = path()
    if _connection is not None and _connection_path == target and target.exists():
        return _connection
    _close()
    for attempt in (1, 2):
        try:
            _connection, _connection_path = _open(target), target
            _swept.clear()
            _checked.clear()
            _retry_after.clear()
            last_error = None
            return _connection
        except (sqlite3.Error, OSError) as error:
            _close()
            last_error = f"{type(error).__name__}: {error}"
            if attempt == 2 or "locked" in str(error):
                return None
            try:
                _remove(target)  # damaged or from another version: derived data, rebuild it
            except OSError:
                return None
    return None


def _close():
    global _connection, _connection_path
    if _connection is not None:
        try:
            _connection.close()
        except sqlite3.Error:
            pass
    _connection = _connection_path = None


def _stat(file):
    """(size, mtime_ns, identity) of a file; the identity (inode, ctime_ns) cannot be preserved by a copy, so a
    same-size rewrite that keeps the old mtime (cp -p, rsync -t) is still seen."""
    try:
        stat = os.stat(file)
        return stat.st_size, stat.st_mtime_ns, f"{stat.st_ino}:{stat.st_ctime_ns}"
    except OSError:
        return None, None, None


_REPO = Path(__file__).resolve().parent.parent
_IMPORT = re.compile(r"^\s*(?:from|import)\s+(common|gateway|sources)(?:\.(\w+))?(?:\s+import\s+([\w, ]+|\([^)]*\)))?", re.M)


def _code_files(adapter):
    """The files whose code or data decides what `adapter.provisions()` and friends return: the adapter module,
    the `sources/<x>/` packages it imports (and its own), and the `common/` and `gateway/` modules those import.
    Followed through import lines only; tests are not part of it."""
    start = getattr(adapter, "__file__", None)
    if not start:
        return []
    found, queue = set(), [Path(start)]
    own = _REPO / "sources" / str(getattr(adapter, "NAME", ""))
    if own.is_dir():
        queue += sorted(own.glob("*.py"))
    while queue:
        file = queue.pop()
        if file in found or not file.is_file():
            continue
        found.add(file)
        for top, name, names in _IMPORT.findall(file.read_text(encoding="utf-8", errors="replace")):
            if top == "sources" and name:
                queue += sorted((_REPO / "sources" / name).glob("*.py"))
            elif name:
                queue.append(_REPO / top / f"{name}.py")
            elif names:
                queue += [_REPO / top / f"{n.strip()}.py" for n in names.strip("()").replace("\n", " ").split(",") if n.strip()]
    queue = {_REPO / "gateway" / "schema.py", _REPO / "gateway" / "names.py"}
    found |= {f for f in queue if f.is_file()}
    return sorted(found | {j for f in found for j in f.parent.glob("*.json")})


def _code_print(adapter):
    """One hash of `_code_files`, so a parser or adapter change re-indexes the sources it touches (and only those)."""
    key = getattr(adapter, "__file__", None) or repr(adapter)
    if key not in _code_prints:
        digest = hashlib.sha1()
        for file in _code_files(adapter):
            name = file.relative_to(_REPO) if file.is_relative_to(_REPO) else file  # an adapter outside the repo: its full path
            digest.update(name.as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
        _code_prints[key] = digest.hexdigest()[:16]
    return _code_prints[key]


def _shared(adapter):
    """What every document of a source depends on besides its own file: the files it names, and which
    functions read it (a replaced reader is a different corpus, as the in-memory search always held).
    The code fingerprint makes a parser or adapter change re-index its source without a SCHEMA bump."""
    readers = [f"{getattr(fn, '__module__', '')}.{getattr(fn, '__qualname__', '')}" for fn in (
        getattr(adapter, name, None) for name in ("provisions", "warnings", "definitions", "document"))]
    files = getattr(adapter, "shared_files", None)
    named = [] if files is None else [(str(f), *_stat(f)) for f in sorted(files(), key=str)]
    return repr((readers, named, _code_print(adapter)))


def _layer(source, document_id):
    """The document's layer, or None if its adapter cannot classify it. Part of the stamp, so a changed mapping re-indexes."""
    try:
        return registry.layer_of(source, document_id)
    except ValueError:
        return None


def _error(error):
    return f"{type(error).__name__}: {error}"


def document_issuer(adapter, document_id):
    """Lower-case publisher of a guidance document (adapter hook `issuer_of`), None for any other source."""
    reader = getattr(adapter, "issuer_of", None)
    try:
        found = reader(document_id) if reader is not None else None
    except Exception:
        return None  # not stored: a search narrowed by issuer leaves the document out
    return found.casefold() if found else None


def _term(source, unit, prefixed):
    """Casefolded term a Dutch unit's label defines (`onder "bank"`), which search lists first."""
    if source in prefixed:
        found = DEFINED_TERM.search(unit.get("label") or "")
        if found:
            return found.group(1).casefold()
    return None


def _index_document(connection, adapter, source, document_id, doc_id, prefixed):
    """Replace the rows of one document with what the adapter returns for it now."""
    _clear(connection, doc_id)
    error = definitions_error = index_error = warnings = None
    units = []
    try:
        units = adapter.provisions(document_id) or []
    except Exception as failure:
        error = _error(failure)
    if error is None:
        notices = getattr(adapter, "warnings", None)
        try:
            warnings = json.dumps(list(notices(document_id)) if notices is not None else [], ensure_ascii=False)
        except Exception as failure:
            index_error = _error(failure)  # a read that raises is served from the JSON, as before
    ids = collections.Counter()
    try:
        ids = collections.Counter(unit["id"] for unit in units)
    except Exception as failure:  # a unit without an id: this document is not indexed, the sweep goes on
        index_error = _error(failure)
        units = []
    for pos, unit in enumerate(units):
        try:
            keys = list(unit)
            at = keys.index("text") if "text" in unit else -1
            data = json.dumps({k: v for k, v in unit.items() if k != "text"}, ensure_ascii=False)
            cursor = connection.execute(
                "INSERT INTO units (doc, pos, unit_id, label, url, text, text_at, data, term, rep) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (doc_id, pos, unit["id"], unit["label"], unit["url"], unit.get("text"), at, data,
                 _term(source, unit, prefixed), int(ids[unit["id"]] > 1)),  # rep: the id repeats in the document
            )
            for table in ("units_fts", f"fts_{source}"):
                connection.execute(f"INSERT INTO {table} (rowid, text) VALUES (?, ?)", (cursor.lastrowid, unit.get("text")))
            refs = {r for r in (unit["id"], unit["label"], *unit.get("ancestor_refs", ())) if r is not None}
            connection.executemany("INSERT INTO refs VALUES (?,?,?)", [(doc_id, r, pos) for r in refs])
        except Exception as failure:
            index_error = _error(failure)
            break
    facts = None
    reader = getattr(adapter, "facts", None)
    if reader is not None:
        try:
            facts = json.dumps(reader(document_id), ensure_ascii=False)
        except Exception as failure:
            index_error = index_error or _error(failure)  # facts missing would hide the document from resolve: serve it from the JSON
    if "define" in adapter.CAPABILITIES:
        try:
            for pos, entry in enumerate(adapter.definitions(document_id)):
                connection.execute("INSERT INTO definitions VALUES (?,?,?)", (doc_id, pos, json.dumps(entry, ensure_ascii=False)))
                keys = {entry["term"].lower(), *(a.lower() for a in entry.get("aliases", []))}
                connection.executemany("INSERT INTO definition_keys VALUES (?,?,?)", [(doc_id, pos, k) for k in keys])
        except Exception as failure:
            definitions_error = _error(failure)
    if index_error is not None:
        _clear(connection, doc_id)
    return len(units) if error is None and index_error is None else 0, warnings, facts, error, definitions_error, index_error


def _plan(connection, source_ord, source, adapter):
    """What bringing one source up to date means, read without writing: a dict of work, empty if none.

    `error` is the text of a failure to list the source at all; `drop` the documents no longer listed;
    `index` the (seq, document id, file, stamp, row) of every document new or changed; `order` the
    documents whose place in the listing moved.
    """
    work = {"error": None, "drop": [], "index": [], "order": []}
    has_table = connection.execute("SELECT 1 FROM sqlite_master WHERE name=?", (f"fts_{source}",)).fetchone() is not None
    try:
        ids = list(adapter.documents())
        paths = adapter.cache_paths()
    except Exception as failure:
        work["error"] = _error(failure)
        recorded = connection.execute("SELECT error FROM source_errors WHERE source=?", (source,)).fetchone()
        work["changed"] = not has_table or recorded is None or recorded[0] != work["error"] or bool(
            connection.execute("SELECT 1 FROM documents WHERE source=? LIMIT 1", (source,)).fetchone())
        return work
    shared = _shared(adapter)
    known = {row[0]: row[1:] for row in connection.execute(
        "SELECT document_id, id, stamp, seq, source_ord FROM documents WHERE source=?", (source,))}
    for seq, document_id in enumerate(ids):
        file = paths.get(document_id)
        size, mtime, identity = _stat(file) if file is not None else (None, None, None)
        stamp = f"{file}|{size}|{mtime}|{identity}|{shared}|{_layer(source, document_id)}"
        have = known.pop(document_id, None)
        if have is not None and have[1] == stamp:
            if (have[2], have[3]) != (seq, source_ord):
                work["order"].append((have[0], seq))
            continue
        work["index"].append((seq, document_id, file, size, mtime, stamp, have))
    work["drop"] = [have[0] for have in known.values()]
    work["ids"] = ids
    work["changed"] = bool(not has_table or work["drop"] or work["index"] or work["order"] or connection.execute(
        "SELECT 1 FROM source_errors WHERE source=?", (source,)).fetchone())
    return work


def _apply(connection, source_ord, source, adapter, work):
    """Write what `_plan` found (inside one transaction). Returns documents re-read or removed."""
    prefixed = {source} if getattr(adapter, "SEARCH_PREFIX", False) else set()
    connection.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS fts_{source} USING fts5(text, content='units', content_rowid='id')")
    connection.execute("DELETE FROM source_errors WHERE source=?", (source,))
    if work["error"] is not None:
        connection.execute("INSERT INTO source_errors VALUES (?,?,?)", (source, source_ord, work["error"]))
        for (doc_id,) in connection.execute("SELECT id FROM documents WHERE source=?", (source,)).fetchall():
            _drop(connection, doc_id)
        return 0
    for doc_id in work["drop"]:
        _drop(connection, doc_id)
    for doc_id, seq in work["order"]:
        connection.execute("UPDATE documents SET seq=?, source_ord=? WHERE id=?", (seq, source_ord, doc_id))
    for seq, document_id, file, size, mtime, stamp, have in work["index"]:
        if have is None:
            doc_id = connection.execute(
                "INSERT INTO documents (source, document_id, source_ord, seq) VALUES (?,?,?,?)",
                (source, document_id, source_ord, seq)).lastrowid
        else:
            doc_id = have[0]
        count, warnings, facts, error, definitions_error, index_error = _index_document(
            connection, adapter, source, document_id, doc_id, prefixed)
        try:
            layer = registry.layer_of(source, document_id)
        except ValueError as unclassified:
            layer, error = None, error or _error(unclassified)  # surfaces in result.skipped
        reader = getattr(adapter, "issuer_of", None)
        try:
            issuer = (reader(document_id) or "").casefold() or None if reader is not None else None
        except Exception as failure:  # not stored as an issuer: say so and serve the document from the JSON
            issuer, index_error = None, index_error or _error(failure)
            _clear(connection, doc_id)
            count = 0
        connection.execute(
            "UPDATE documents SET source_ord=?, seq=?, jurisdiction=?, issuer=?, layer=?, path=?, size=?, mtime_ns=?, stamp=?, "
            "units=?, warnings=?, facts=?, error=?, definitions_error=?, index_error=? WHERE id=?",
            (source_ord, seq, schema.jurisdiction_for({"source": source, "issuer": issuer}), issuer,
             layer, str(file), size, mtime,
             stamp, count, warnings, facts, error, definitions_error, index_error, doc_id))
    return len(work["drop"]) + len(work["index"])


def _clear(connection, doc_id):
    """Remove every row of one document except its `documents` row."""
    for (source,) in connection.execute("SELECT source FROM documents WHERE id=?", (doc_id,)).fetchall():
        for table in ("units_fts", f"fts_{source}"):
            connection.execute(f"INSERT INTO {table} ({table}, rowid, text) SELECT 'delete', id, text FROM units WHERE doc=?", (doc_id,))
    for table in ("units", "refs", "definitions", "definition_keys"):
        connection.execute(f"DELETE FROM {table} WHERE doc=?", (doc_id,))


def _drop(connection, doc_id):
    _clear(connection, doc_id)
    connection.execute("DELETE FROM documents WHERE id=?", (doc_id,))


def sweep(connection, names=None, failures=None):
    """Bring the index up to date for `names` (default every indexed source). Returns documents changed.

    A source that is already current is only read, never locked for writing, so a reader is not held up
    by a writer it does not need. Sources are swept independently: a source that fails (the write lock is
    held elsewhere, an adapter fault) is left un-swept and the rest go on. With a `failures` dict the
    errors are recorded there ({source: error}); without one the first is raised once all have been tried.
    """
    changed, errors = 0, {}
    for source_ord, (source, adapter) in enumerate(registry.ADAPTERS.items()):
        if (names is not None and source not in names) or not indexed(adapter):
            continue
        try:
            if _plan(connection, source_ord, source, adapter)["changed"]:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    work = _plan(connection, source_ord, source, adapter)  # another process may have done it meanwhile
                    changed += _apply(connection, source_ord, source, adapter, work)
                    connection.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (f"updated:{source}", _now()))
                    connection.execute("COMMIT")
                except BaseException:
                    connection.execute("ROLLBACK")
                    raise
        except Exception as failure:
            errors[source] = failure
            continue
        _swept.add(source)
        _retry_after.pop(source, None)
        _checked[source] = _now()
    if failures is not None:
        failures.update({source: _error(failure) for source, failure in errors.items()})
    elif errors:
        raise next(iter(errors.values()))
    return changed


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ready(names=None):
    """The connection to answer from, brought up to date as LEX_INDEX_CHECK says, or None (read the JSON).

    Call with LOCK held, and keep holding it while using the connection. A source that could not be swept
    that could not be swept (the write lock is held elsewhere, an adapter fault) is tried again after RETRY_SECONDS; until then the JSON is
    read at once, so a busy writer costs one wait, not one per call.
    """
    global last_error
    if not enabled():
        last_error = None
        return None
    connection = connect()
    if connection is None:
        return None
    wanted = {s for s, a in registry.ADAPTERS.items() if indexed(a)} if names is None else set(names)
    mode = os.environ.get("LEX_INDEX_CHECK", "start").lower()
    try:
        if mode == "always":
            need = wanted
        else:
            need = wanted - _swept
            if mode == "never":
                recorded = {k[len("updated:"):] for (k,) in connection.execute("SELECT key FROM meta WHERE key LIKE 'updated:%'")}
                need = need - recorded
        now = time.monotonic()
        waiting = {source for source in need if _retry_after.get(source, 0) > now}
        failures = {}
        if need - waiting:
            sweep(connection, need - waiting, failures)
        for source, message in failures.items():
            last_error = message
            _retry_after[source] = time.monotonic() + RETRY_SECONDS  # any failure: do not re-plan (stat every file) on each read
        if waiting:
            last_error = last_error or "index is being written by another process"
        if failures or waiting:
            return None  # stale rows are never served: the caller reads the JSON, without waiting on the lock again
        return connection
    except Exception as failure:  # an index or adapter fault must not take a verb down
        last_error = _error(failure)
        return None


class Refresh:
    """What `refresh` did. Truthy when every source asked for is up to date; otherwise `error` says why and
    `failed` names the sources that were not swept (the next read sweeps them again)."""

    def __init__(self, changed=0, failed=None, error=None):
        self.changed, self.failed, self.error = changed, failed or {}, error

    @property
    def ok(self):
        return self.error is None and not self.failed

    def __bool__(self):
        return self.ok

    def message(self):
        if self.error:
            return self.error
        return "; ".join(f"{source}: {why}" for source, why in self.failed.items()) or None

    def __repr__(self):
        return f"Refresh(changed={self.changed}, failed={self.failed}, error={self.error})"


def refresh(names=None):
    """Bring the index up to date now (after an ingest or a regen). Never raises; returns a `Refresh`.

    A failure (index off or unusable, the write lock held past BUSY_SECONDS, an adapter fault) is in the
    result, and the sources concerned are marked un-swept so the next read in this process tries again.
    """
    global last_error
    with LOCK:
        if not enabled():
            return Refresh()  # nothing to bring up to date
        connection = connect()
        if connection is None:
            _swept.difference_update(names if names is not None else set(registry.ADAPTERS))
            return Refresh(error=last_error or "index could not be opened")
        failures = {}
        try:
            changed = sweep(connection, names, failures)
        except Exception as failure:
            last_error = _error(failure)
            _swept.difference_update(names if names is not None else set(registry.ADAPTERS))
            return Refresh(error=last_error)
        if failures:
            last_error = "; ".join(failures.values())
            _swept.difference_update(failures)
            for source in failures:
                _retry_after.pop(source, None)  # the next read tries at once: an ingest has just written new files
        return Refresh(changed, failures)


def reindex(full=False):
    """`gateway.cli reindex`: a sweep, or with `full` a rebuild from nothing. Returns a summary dict."""
    global last_error
    started = time.perf_counter()
    with LOCK:
        if full:
            _close()
            _remove(path())
        connection = connect()
        if connection is None:
            return {"indexed": False, "error": last_error}
        try:
            changed = sweep(connection)
        except Exception as failure:
            last_error = _error(failure)
            return {"indexed": False, "error": last_error}
        return {"indexed": True, "path": str(path()), "documents_changed": changed,
                "seconds": round(time.perf_counter() - started, 3), **status(connection)}


def status(connection):
    documents, units = connection.execute("SELECT count(*), coalesce(sum(units), 0) FROM documents").fetchone()
    updated = [v for (v,) in connection.execute("SELECT value FROM meta WHERE key LIKE 'updated:%'")]
    return {"documents": documents, "units": units, "updated": max([*updated, *_checked.values()], default=None)}


def describe():
    """What `sources` reports about the index (never raises, never builds it)."""
    with LOCK:
        if not enabled():
            return {"enabled": False}
        target = path()
        if not target.exists():
            return {"enabled": True, "built": False}
        connection = connect()
        if connection is None:
            return {"enabled": True, "built": False, "error": last_error}
        try:
            return {"enabled": True, "built": True, **status(connection)}
        except sqlite3.Error as failure:
            return {"enabled": True, "built": False, "error": _error(failure)}


# ---------------------------------------------------------------- reading

def fts_table(sources):
    """The FTS table a search over `sources` reads.

    One source has its own table, so relevance is computed over that source alone (as it always
    was); no filter or several sources read the table that holds everything.
    """
    return f"fts_{sources[0]}" if sources and len(sources) == 1 else "units_fts"


DOCUMENT_COLUMNS = ("d.source", "d.document_id", "d.jurisdiction", "d.issuer", "d.layer")


def search_rows(connection, expression, sources, limit, only=None, scope=None):
    """(source, document_id, id, label, url, text snippet, marked snippet) rows, best first.

    Ties in relevance are broken by corpus order (registry, document, position), so a result does not
    depend on the order documents were indexed in. `only` narrows to those sources after matching; `scope`
    (gateway.scope) to the documents it holds, before the limit.
    """
    if only is not None and not only:
        return []  # narrowed to no source at all: an empty filter must never read as "every source"
    names = tuple(only if only is not None else sources or ())
    where = f" AND d.source IN ({','.join('?' * len(names))})" if names else ""
    extra, extra_params = scoping.sql(scope, DOCUMENT_COLUMNS) if scope else ("", [])
    table = fts_table(sources)
    # Asked of the FTS table alone first: joined to an empty `units` the planner never evaluates MATCH,
    # and a query FTS5 cannot parse would come back as "no hits" instead of the error it is.
    connection.execute(f"SELECT rowid FROM {table} WHERE {table} MATCH ? LIMIT 1", (expression,)).fetchone()
    return connection.execute(
        f"SELECT d.source, d.document_id, u.unit_id, u.label, u.url, snippet({table}, 0, '', '', '...', 12), "
        f"snippet({table}, 0, '**', '**', '...', 12) FROM {table} JOIN units u ON u.id = {table}.rowid "
        f"JOIN documents d ON d.id = u.doc WHERE {table} MATCH ?{where}{extra} "
        "ORDER BY rank, d.source_ord, d.seq, u.pos LIMIT ?",
        (expression, *names, *extra_params, limit),
    ).fetchall()


MATCH_CAP = 500_000  # the most matched provisions a search counts for result.facets; see verbs._facets


def matched_counts(connection, expression, sources, scope, terms, prefixed, prefix_expression, cap=None):
    """Per document, how many distinct provisions a search matches, however many it returns.

    [(source, document_id, jurisdiction, issuer, layer, count)] for exactly the set an unlimited search would
    return: the phrase matches, plus (for the `prefixed` sources, which search by prefix) the units defining
    one of `terms` and the prefix matches of `prefix_expression`. A repeated id in a document counts once
    (`units.rep` marks those ids, so only they need a de-duplicating pass). Counting stops at `cap` provisions
    (default MATCH_CAP); the caller reads a total of `cap` as capped:
    then the total is the cap, a lower bound and not a count, and the facets are dropped.
    """
    cap = MATCH_CAP if cap is None else cap
    extra, extra_params = scoping.sql(scope, DOCUMENT_COLUMNS) if scope else ("", [])
    table = fts_table(sources)
    names = tuple(sources or ())
    where = f" AND d.source IN ({','.join('?' * len(names))})" if names else ""

    def join_on(fts):
        return f"FROM {fts} JOIN units u ON u.id = {fts}.rowid JOIN documents d ON d.id = u.doc WHERE {fts} MATCH ?"

    join = join_on(table)
    narrow = join_on(fts_table(prefixed))  # the prefixed sources are few: their own table, not a match over everything
    marks = ",".join("?" * len(prefixed))
    # What a search lists, it lists once per (document, id). The sources searched by phrase alone are counted
    # straight off the match, apart from the rare repeated ids, which are de-duplicated; the prefixed ones
    # (a few Dutch documents) are a union of the phrase-or-prefix match and the defining units, de-duplicated.
    other = f" AND d.source NOT IN ({marks})" if prefixed else ""
    repeats = connection.execute("SELECT 1 FROM units WHERE rep = 1 LIMIT 1").fetchone() is not None
    parts = [(f"SELECT u.doc, u.unit_id {join}{' AND u.rep = 0' if repeats else ''}{where}{extra}{other}",
              [expression, *names, *extra_params, *prefixed])]
    if repeats:
        parts.append((f"SELECT DISTINCT u.doc, u.unit_id {join} AND u.rep = 1{where}{extra}{other}",
                      [expression, *names, *extra_params, *prefixed]))
    if prefixed:
        # phrase matches and prefix matches are one match of the two ORed
        either = f"{expression} OR {prefix_expression}" if prefix_expression else expression
        union = [(f"SELECT u.doc AS doc, u.unit_id AS uid {narrow} AND d.source IN ({marks}){extra}",
                  [either, *prefixed, *extra_params])]
        if terms:
            union.append((f"SELECT u.doc, u.unit_id FROM units u JOIN documents d ON d.id = u.doc "
                          f"WHERE u.term IN ({','.join('?' * len(terms))}) AND d.source IN ({marks}){extra}",
                          [*terms, *prefixed, *extra_params]))
        parts.append(("SELECT doc, uid FROM (" + " UNION ".join(sql for sql, _ in union) + ")",
                      [p for _, params in union for p in params]))
    return connection.execute(
        "SELECT d.source, d.document_id, d.jurisdiction, d.issuer, d.layer, count(*) "
        f"FROM ({' UNION ALL '.join(sql for sql, _ in parts)} LIMIT ?) m JOIN documents d ON d.id = m.doc GROUP BY m.doc",
        (*[p for _, params in parts for p in params], cap)).fetchall()


def defined_rows(connection, terms, sources, scope=None):
    """Units whose label defines one of `terms`, in corpus order, as search rows."""
    if not terms or not sources:
        return []
    extra, extra_params = scoping.sql(scope, DOCUMENT_COLUMNS) if scope else ("", [])
    return connection.execute(
        "SELECT d.source, d.document_id, u.unit_id, u.label, u.url, substr(u.text, 1, 120), substr(u.text, 1, 120) "
        f"FROM units u JOIN documents d ON d.id = u.doc WHERE u.term IN ({','.join('?' * len(terms))}) "
        f"AND d.source IN ({','.join('?' * len(sources))}){extra} ORDER BY d.source_ord, d.seq, u.pos",
        (*terms, *sources, *extra_params),
    ).fetchall()


def unit_extras(connection, hits, keys, optional=False, present_only=False):
    """Named fields per hit: `optional` supplies None for absent keys; `present_only` omits absent keys."""
    out = {}
    for source, document_id, unit_id in hits:
        row = connection.execute(
            "SELECT u.data FROM units u JOIN documents d ON d.id = u.doc "
            "WHERE d.source=? AND d.document_id=? AND u.unit_id=? ORDER BY u.id LIMIT 1",
            (source, document_id, unit_id)).fetchone()
        data = json.loads(row[0])
        out[(source, document_id, unit_id)] = {key: (data.get(key) if optional else data[key]) for key in keys
                                             if not present_only or key in data}
    return out


def places(connection, hits):
    """{(source, document_id, id): (heading, within)} for each (source, document_id, id) in `hits`; (None, []) for a
    unit placed nowhere. A repeated id is answered by its first unit, as `unit_extras` does. One read per document."""
    wanted = {}
    for source, document_id, unit_id in hits:
        wanted.setdefault((source, document_id), set()).add(unit_id)
    out = {}
    for (source, document_id), ids in wanted.items():
        found = {}
        doc = connection.execute("SELECT id FROM documents WHERE source=? AND document_id=?", (source, document_id)).fetchone()
        ids = sorted(ids)
        for at in range(0, len(ids), 500):
            chunk = ids[at:at + 500]
            rows = connection.execute(  # by units_doc_unit; sorted here, as ORDER BY pos would make the planner scan the document
                f"SELECT pos, unit_id, json_extract(data, '$._place') FROM units WHERE doc=? AND unit_id IN ({','.join('?' * len(chunk))})",
                (doc[0], *chunk)).fetchall()
            for _pos, unit_id, place in sorted(rows, key=lambda row: row[0]):
                found.setdefault(unit_id, place)
        for unit_id in ids:
            place = json.loads(found[unit_id]) if found.get(unit_id) else (None, [])
            out[(source, document_id, unit_id)] = tuple(place)
    return out


def counts(connection, sources, scope=None):
    """(documents with units, units) among `sources` (all when empty) and inside `scope`, as the search result reports them."""
    where = f" WHERE source IN ({','.join('?' * len(sources))})" if sources else " WHERE 1"
    extra, extra_params = scoping.sql(scope, ("source", "document_id", "jurisdiction", "issuer", "layer")) if scope else ("", [])
    row = connection.execute(
        f"SELECT coalesce(sum(units > 0), 0), coalesce(sum(units), 0) FROM documents{where}{extra}",
        (*(sources or ()), *extra_params)).fetchone()
    return row[0], row[1]


def skipped(connection, sources, definitions=False, scope=None):
    """Documents (and whole sources) that could not be read, in corpus order, as `result.skipped` lists them."""
    column = "definitions_error" if definitions else "error"
    marks = ",".join("?" * len(sources))
    extra, extra_params = scoping.sql(scope, ("source", "document_id", "jurisdiction", "issuer", "layer"), keep_unclassified=True) if scope else ("", [])
    rows = connection.execute(
        f"SELECT source_ord, -1, source, NULL, error FROM source_errors WHERE source IN ({marks}) UNION ALL "
        f"SELECT source_ord, seq, source, document_id, {column} FROM documents WHERE source IN ({marks}) "
        f"AND {column} IS NOT NULL{extra} ORDER BY 1, 2", (*sources, *sources, *extra_params)).fetchall()
    return [{"source": r[2], "document_id": r[3], "error": r[4]} for r in rows]


def unsound(connection, sources):
    """True if a document in `sources` could not be indexed (the JSON is read instead)."""
    marks = ",".join("?" * len(sources))
    return connection.execute(
        f"SELECT 1 FROM documents WHERE source IN ({marks}) AND index_error IS NOT NULL LIMIT 1", tuple(sources)).fetchone() is not None


def definition_rows(connection, key, sources, scope=None):
    marks = ",".join("?" * len(sources))
    extra, params = scoping.sql(scope, DOCUMENT_COLUMNS) if scope else ("", [])
    return connection.execute(
        "SELECT d.source, d.document_id, f.data FROM definition_keys k JOIN definitions f ON f.doc = k.doc AND f.pos = k.pos "
        f"JOIN documents d ON d.id = k.doc WHERE k.key = ? AND d.source IN ({marks}){extra} "
        "GROUP BY k.doc, k.pos ORDER BY d.source_ord, d.seq, k.pos", (key, *sources, *params)).fetchall()


def definition_terms(connection, sources, scope=None):
    """Every key (lower-cased term or alias) a definition is held under, among `sources` and inside `scope`."""
    extra, params = scoping.sql(scope, DOCUMENT_COLUMNS) if scope else ("", [])
    return [k for (k,) in connection.execute(
        "SELECT DISTINCT k.key FROM definition_keys k JOIN documents d ON d.id = k.doc "
        f"WHERE d.source IN ({','.join('?' * len(sources))}){extra}", (*sources, *params))]


class View:
    """One indexed document, read without opening its JSON. Hold LOCK while using it."""

    def __init__(self, connection, doc_id, count, warnings):
        self.connection, self.doc_id, self.count, self.warnings = connection, doc_id, count, warnings

    def select(self, wanted, source):
        """Positions of the units `wanted` names (all of them if None), in document order.

        The same rule as verbs._select: a citation id, a printed label or an ancestor reference
        matches; failing that, the one reference that differs only by case or a standard abbreviation.
        For guidance, naming a paragraph also brings in the points beneath it.
        """
        if wanted is None:
            return range(self.count)
        positions = [p for (p,) in self.connection.execute(
            "SELECT DISTINCT pos FROM refs WHERE doc=? AND ref=? ORDER BY pos", (self.doc_id, wanted))]
        if not positions and source not in schema.EXACT_LABEL_ONLY:
            ref = schema.folded_ref((r for (r,) in self.connection.execute(
                "SELECT DISTINCT ref FROM refs WHERE doc=?", (self.doc_id,))), wanted)
            if ref is not None:
                positions = [p for (p,) in self.connection.execute(
                    "SELECT DISTINCT pos FROM refs WHERE doc=? AND ref=? ORDER BY pos", (self.doc_id, ref))]
        if not positions and source == "guidance" and schema.paragraph_id(wanted):
            positions = [p for (p,) in self.connection.execute(
                "SELECT DISTINCT pos FROM refs WHERE doc=? AND ref=? ORDER BY pos", (self.doc_id, schema.paragraph_id(wanted)))]
        if positions and source == "guidance":
            chosen = set(positions)
            ids = self.connection.execute("SELECT pos, unit_id FROM units WHERE doc=? ORDER BY pos", (self.doc_id,)).fetchall()
            prefixes = tuple(unit_id + "." for pos, unit_id in ids if pos in chosen)
            positions = [pos for pos, unit_id in ids if pos in chosen or unit_id.startswith(prefixes)]
        return positions

    def load(self, positions):
        """The unit dicts at `positions`, exactly as the adapter returned them."""
        positions = list(positions)
        units = []
        for start in range(0, len(positions), 500):
            part = positions[start:start + 500]
            rows = {row[0]: row[1:] for row in self.connection.execute(
                f"SELECT pos, text, text_at, data FROM units WHERE doc=? AND pos IN ({','.join('?' * len(part))})",
                (self.doc_id, *part))}
            units += [_unit(*rows[pos]) for pos in part]
        return units

    def texts(self, positions):
        """(position, text) of each unit in `positions`, in order, without building the units."""
        if isinstance(positions, range) and positions.step == 1 and positions.start == 0 and len(positions) == self.count:
            yield from self.connection.execute("SELECT pos, text FROM units WHERE doc=? ORDER BY pos", (self.doc_id,))
            return
        positions = list(positions)
        for start in range(0, len(positions), 500):
            part = positions[start:start + 500]
            yield from self.connection.execute(
                f"SELECT pos, text FROM units WHERE doc=? AND pos IN ({','.join('?' * len(part))}) ORDER BY pos",
                (self.doc_id, *part))


def _unit(text, text_at, data):
    unit = json.loads(data)
    if text_at < 0:
        return unit
    items = list(unit.items())
    items.insert(text_at, ("text", text))
    return dict(items)


def view(adapter, document_id, connection):
    """The View of a document the index holds in full, or None (not cached, unreadable, not yet indexed)."""
    row = connection.execute(
        "SELECT id, units, warnings FROM documents WHERE source=? AND document_id=? "
        "AND error IS NULL AND index_error IS NULL AND definitions_error IS NULL",
        (adapter.NAME, document_id)).fetchone()
    if row is None or row[2] is None:
        return None
    return View(connection, row[0], row[1], json.loads(row[2]))


def document_facts(adapter, document_id, connection=None):
    """The facts the index holds for one document, or None when it holds none (index off, document not indexed
    or without facts). Pass `connection` when the caller already holds LOCK and has one."""
    if connection is None:
        with LOCK:
            connection = ready({adapter.NAME})
            return None if connection is None else document_facts(adapter, document_id, connection)
    try:
        row = connection.execute("SELECT facts FROM documents WHERE source=? AND document_id=? AND facts IS NOT NULL",
                                 (adapter.NAME, document_id)).fetchone()
    except sqlite3.Error as failure:
        fault(failure)
        return None
    return json.loads(row[0]) if row else None


def fault(error):
    """Remember why the index could not answer, and return the text for result.index."""
    global last_error
    last_error = _error(error)
    return last_error


def reason():
    return last_error


def facts(source):
    """{document_id: the small facts the source's adapter reads from each document} in corpus order, or None.

    Lets a `resolve` that would open every cached file (Australian titles and register ids) read one table.
    None means the index cannot say (off, damaged, not built): the caller reads the files.
    """
    with LOCK:
        connection = ready({source})
        if connection is None:
            return None
        try:
            return {document_id: json.loads(text) for document_id, text in connection.execute(
                "SELECT document_id, facts FROM documents WHERE source=? AND facts IS NOT NULL ORDER BY seq", (source,))}
        except sqlite3.Error as failure:
            fault(failure)
            return None
