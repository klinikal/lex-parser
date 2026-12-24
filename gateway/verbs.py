"""The gateway verbs. One request shape, one response envelope.

Every public function returns a gateway.schema.response envelope and never
raises. A caller integrates this once; adding a back-end source changes
nothing here except gateway/registry.py's dict.

See docs/specs/prd-v2-gateway.md.
"""

import collections
import functools
import inspect
import json
import logging
import os
import re
import sqlite3
import threading

from common import instrument_aliases
from common import term_abbreviations as abbreviations
from gateway import common_words
from gateway import defaults
from gateway import forgiving
from gateway import index
from gateway import names as names_module
from gateway import registry
from gateway import schema
from gateway import terms as terms_module
from gateway import scope as scoping
from gateway.schema import response

# Above this many matched provisions, get() refuses rather than returning a
# quiet partial answer. MiCA alone is ~1,250 provisions / ~1.5MB of JSON —
# enough to swamp the context window of the agent that asked for it.
DEFAULT_PROVISION_LIMIT = 200


class _ReadFault(Exception):
    """A cached document could not be read. Never an absence: the verb answers `error` with the cause."""

    def __init__(self, adapter, document_id, error):
        super().__init__(f"could not read {document_id!r}: {type(error).__name__}: {error}")
        self.source, self.document_id = adapter.NAME, document_id
        self.cause = f"{type(error).__name__}: {error}"


def _never_raises(verb=None, *, freeze_names=True):
    """Outermost guard on every public verb: whatever escapes becomes an `error` envelope naming the exception,
    logged with its traceback and recorded as an index fault. A read fault (`_ReadFault`) names the document that
    could not be read. The caller's `source` is echoed. `freeze_names=False` is for a verb that changes the cache
    (ingest), whose name table must not be held across the change."""
    if verb is None:
        return lambda v: _never_raises(v, freeze_names=freeze_names)
    signature = inspect.signature(verb)

    @functools.wraps(verb)
    def wrapped(*args, **kwargs):
        try:
            if not freeze_names:
                return verb(*args, **kwargs)
            with names_module.frozen():
                return verb(*args, **kwargs)
        except Exception as error:
            try:
                given = signature.bind_partial(*args, **kwargs).arguments.get("source")
            except TypeError:
                given = None
            index.fault(error)
            if isinstance(error, _ReadFault):
                return response("error", source=error.source, error=str(error))
            logging.getLogger(__name__).exception("%s raised", verb.__name__)
            return response("error", source=given, error=f"{type(error).__name__}: {error}")
    return wrapped


def _bad_text(name, value, source=None):
    """An error envelope when `value` is not a string, else None."""
    if isinstance(value, str):
        return None
    return response("error", source=source, error=f"{name} must be a string, not {type(value).__name__}")


def _bad_paging(limit, offset, source=None, limit_none=True):
    """An error envelope for a negative or non-integer `limit`/`offset`, else None. A negative one would slice
    from the end and return a partial answer that looks complete. `limit=None` means "the default" for `get` only."""
    for name, value in (("limit", limit), ("offset", offset)):
        if value is None and name == "limit" and limit_none:
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            return response("error", source=source, error=f"{name} must be an integer, not {type(value).__name__}")
        if value < 0:
            return response("error", source=source, error=f"{name} must be 0 or more, not {value}")
    return None


def _ambiguous(error):
    """The `ambiguous` envelope for a name that several cached documents carry: the candidates and how to choose one.

    Nothing is read and no provision is returned, so no answer can come from a document the caller did not choose."""
    candidates = error.candidates
    codes = [c["source"] for c in candidates]
    by_jurisdiction = len(set(codes)) == len(codes) and all(code in scoping.CODES for code in codes)
    for c in candidates:
        c["use"] = f'jurisdiction="{c["source"]}"' if by_jurisdiction else f'the id {c["document_id"]!r} in place of the name'
    choices = "; ".join(f"{c['use']} for {c['document_id']} ({c['jurisdiction']}, {c['title'] or 'untitled'})" for c in candidates)
    return response(
        "ambiguous", result={"candidates": candidates},
        error=f"{error.reference!r} names {len(candidates)} cached documents; none was chosen",
        hint=f"repeat the call with {choices}" + ("; source= works too" if by_jurisdiction else ""))


def _bare_collision(adapter, document_id, wanted):
    """The `ambiguous` envelope when a bare guidance paragraph number ("1") names the main-text paragraph
    and also a paragraph under a restarting heading ("annex-I.p1"), else None. Never a silent pick."""
    if adapter.NAME != "guidance" or not schema.paragraph_id(wanted):
        return None
    pid = schema.paragraph_id(wanted)
    view, _ = _view(adapter, document_id)
    if view is not None:
        ids = [u for (u,) in view.connection.execute("SELECT unit_id FROM units WHERE doc=?", (view.doc_id,))]
    else:
        ids = [u["id"] for u in adapter.provisions(document_id) or ()]
    found = [i for i in ids if i == pid or i.endswith("." + pid)]
    if len(found) < 2:
        return None
    return response(
        "ambiguous", source=adapter.NAME, result={"candidates": found},
        error=f"{wanted!r} names {len(found)} paragraphs of {document_id!r}: {', '.join(found)}",
        hint=f"say which: provision=\"{found[0]}\" for the main text, or the full id of an Annex or chapter paragraph")


def _resolve(ref, source, jurisdictions=None, sources=None):
    """(adapter, document_id, provision_label), or an error envelope.

    Callers check the return with isinstance(result, dict) — an envelope
    means resolution failed and should be returned to the caller as-is. A name several cached documents carry
    ("Data Protection Act 2018") is the `ambiguous` envelope unless `source`, `sources` or `jurisdictions` (full names)
    leave exactly one.
    """
    try:
        return _resolve_one(ref, source, jurisdictions, sources)
    except registry.AmbiguousReference as error:
        return _ambiguous(error)


def _resolve_one(ref, source, jurisdictions, sources):
    if source is not None:
        adapter = registry.adapter_for(source)
        if adapter is None:
            known = ", ".join(sorted(registry.ADAPTERS))
            return response("error", error=f"unknown source {source!r} (known: {known})")
        named = registry.resolve_named(ref, {source}, jurisdictions)
        if named is not None:
            return named
        resolved = registry.resolve_in(adapter, ref)
        if resolved is None:
            return response(
                "not_found", source=source, error=f"{ref!r} is not a valid {source} reference"
            )
        document_id, provision_label = resolved
        return adapter, document_id, provision_label

    detected = registry.detect(ref, sources, jurisdictions)
    if detected is None:
        known = ", ".join(sorted(registry.ADAPTERS))
        return response("not_found", error=f"no source recognised {ref!r} (tried: {known})")
    return detected


def _spell(adapter, provision):
    """An explicit provision= in the adapter's own spelling rules, as for a reference (a no-op for most sources)."""
    if provision is not None and hasattr(adapter, "normalise_provision"):
        return adapter.normalise_provision(provision)
    return provision


_BARE_NUMBER = re.compile(r"\d+[A-Za-z]{0,3}$")


def _bare_number(adapter, document_id, provision):
    """(provision, None), or (None, an `ambiguous` envelope), for an explicit `provision=` that is a bare number ("73ZA", "3").

    A number that already selects something is left as it is. Otherwise it is read as the instrument's own provision
    kind, the words in the adapter's BARE_KINDS ("article", "regulation", "section"; a schedule is never read from a
    bare number): the one kind the document holds with that number. Two kinds holding it is `ambiguous`, never a pick;
    none leaves the number as typed, so the answer is not_found as before."""
    kinds = getattr(adapter, "BARE_KINDS", ())
    if not kinds or not isinstance(provision, str) or not _BARE_NUMBER.match(provision.strip()):
        return provision, None
    number = provision.strip()
    if _cited_units(adapter, document_id, number):
        return provision, None
    found = [f"{kind} {number}" for kind in kinds if _cited_units(adapter, document_id, f"{kind} {number}")]
    if len(found) == 1:
        return found[0], None
    if not found:
        return provision, None
    return None, response(
        "ambiguous", source=adapter.NAME, result={"candidates": found},
        error=f"{number!r} names {len(found)} provisions of {document_id!r}: {', '.join(found)}",
        hint=f"say which: provision=\"{found[0]}\"")


def _select(units, provision_label, provision, adapter_name=None):
    """Narrow `units` to a single named provision.

    Returns (units, wanted) where `wanted` is None if no provision was
    named at all — a document-wide result. An explicit `provision=`
    argument wins over whatever the reference itself resolved to, and
    matches either the citation id ("006.001") or the printed label
    ("Article 6(1)"), because a caller reasonably holds one or the other.
    Only when nothing matches, a reference differing by case or a standard abbreviation
    ("art. 6" for "Article 6") is taken, if it is the only one.
    """
    wanted = provision if provision is not None else provision_label
    if wanted is None:
        return units, None
    selected = [
        u for u in units
        if u["id"] == wanted or u["label"] == wanted or wanted in u.get("ancestor_refs", ())
    ]
    if not selected and adapter_name not in schema.EXACT_LABEL_ONLY:
        ref = schema.folded_ref((r for u in units for r in (u["id"], u["label"], *u.get("ancestor_refs", ()))), wanted)
        selected = [u for u in units if ref is not None and ref in (u["id"], u["label"], *u.get("ancestor_refs", ()))]
    if not selected and adapter_name == "guidance" and schema.paragraph_id(wanted):
        selected = [u for u in units if u["id"] == schema.paragraph_id(wanted)]
    # Guidance paragraphs own their points; selecting a parent includes its
    # descendants, but selecting a point never admits a sibling paragraph.
    if selected and selected[0]["source"] == "guidance":
        prefixes = tuple(u["id"] + "." for u in selected)
        selected = [u for u in units if u in selected or u["id"].startswith(prefixes)]
    return selected, wanted


def _carry_licence(verb):
    """Add to result.warnings, once, each licence notice that the guidance provisions in the answer require.

    Applied to the finished envelope, so the index and JSON paths cannot differ and an answer without
    such a provision is returned untouched."""
    @functools.wraps(verb)
    def wrapped(*args, **kwargs):
        envelope = verb(*args, **kwargs)
        issuers = {str(p["issuer"]).lower() for p in envelope.get("provisions") or () if p.get("source") == "guidance" and p.get("issuer")}
        notice = getattr(registry.ADAPTERS.get("guidance"), "licence_notice", None)
        notices = [n for n in (notice(i) for i in sorted(issuers)) if n] if notice else []
        if notices:
            result = envelope.setdefault("result", {})
            if isinstance(result, dict):
                result["warnings"] = [*result.get("warnings", []), *(n for n in notices if n not in result.get("warnings", []))]
        return envelope
    return wrapped


def _note_former_id(verb):
    """Guidance references need two notes the resolver cannot carry. A document cited by an id it no longer has gets a
    `hint` naming it (also on an ok answer); a paper number known to be not held (FG17/6) gets result.reason
    "not_held" and a hint naming the paper it is not and the id of the one it may be mistaken for. Looked for in the
    reference of get/validate and in `document` of search/define."""
    @functools.wraps(verb)
    def wrapped(*args, **kwargs):
        envelope = verb(*args, **kwargs)
        adapter = registry.ADAPTERS.get("guidance")
        former, unheld = getattr(adapter, "former_id_note", None), getattr(adapter, "unheld_note", None)
        if former is None or not isinstance(envelope, dict):
            return envelope
        bound = dict(inspect.signature(verb).bind_partial(*args, **kwargs).arguments)
        bound.update(bound.pop("kwargs", {}))
        refs = [bound.get("ref") or bound.get("citation")] if verb.__name__ in ("get", "validate") else \
            list(scoping.as_list(bound.get("document")) or ())
        if verb.__name__ == "search":
            refs += [q for q in scoping.as_list(bound.get("queries")) or () if isinstance(q, str) and unheld and unheld(q)]
        notes = []
        for ref in refs:
            if not isinstance(ref, str):
                continue
            if (text := former(ref)) and text not in notes:
                notes.append(text)
            if envelope.get("status") != "ok" and unheld and (text := unheld(ref)):
                notes = [text]  # the answer is only this: the paper is not held; any other hint would mislead
                envelope["hint"] = None
                if isinstance(envelope.get("result"), dict):
                    envelope["result"]["reason"] = "not_held"
                elif envelope.get("result") is None:
                    envelope["result"] = {"reason": "not_held"}
        if notes:
            envelope["hint"] = " ".join([h for h in [envelope.get("hint")] if h] + notes)
        return envelope
    return wrapped


def _ingest_ref(adapter, ref):
    """The reference to name in a "call ingest" hint: the current id, never a former one."""
    current = getattr(adapter, "current_ref", None)
    return current(ref) if current else ref


def _warn_fca_suffix(verb):
    """Keep the requested type for warnings while lookups use the bare FCA citation."""
    @functools.wraps(verb)
    def wrapped(*args, **kwargs):
        envelope = verb(*args, **kwargs)
        result = envelope.get("result")
        adapter = registry.ADAPTERS.get("fca")
        warn = getattr(adapter, "citation_warnings", None)
        units = [u for u in envelope.get("provisions") or [] if u.get("source") == "fca"]
        if not warn or not isinstance(result, dict) or not units:
            return envelope
        if verb.__name__ == "search":
            if result.get("answered_by") != "citation":
                return envelope
            refs = kwargs.get("queries", args[0] if args else [])
            refs = [refs] if isinstance(refs, str) else refs
        else:
            position = 5 if verb.__name__ == "get" else 3
            ref = kwargs.get("provision", args[position] if len(args) > position else None)
            if ref is None:
                ref = kwargs.get("ref" if verb.__name__ == "get" else "citation", args[0] if args else "")
            refs = [ref]
        warnings = [w for ref in refs if isinstance(ref, str) for w in warn(ref, units)]
        if warnings:
            result["warnings"] = list(dict.fromkeys([*result.get("warnings", []), *warnings]))
        return envelope
    return wrapped


def _target(ref, source, provision, jurisdictions):
    """What `get` and `validate` both settle before reading: (adapter, document_id, provision_label, provision),
    or the envelope that refuses (unresolved, ambiguous, a bare number that names no one provision, a collision).
    A reference with a pinpoint inside it is split as in "FG24/6 p10.7", "MiCA Article 59"."""
    resolved = _resolve(ref, source, jurisdictions)
    if provision is None and (isinstance(resolved, dict) or resolved[2] is None):
        split = _split_reference(ref, source, jurisdictions)
        if split is not None:
            resolved = split
    if isinstance(resolved, dict):
        return resolved
    adapter, document_id, provision_label = resolved
    provision, refusal = _bare_number(adapter, document_id, _spell(adapter, provision))
    if refusal is not None:
        return refusal
    with index.LOCK:
        clash = _bare_collision(adapter, document_id, provision if provision is not None else provision_label)
    if clash is not None:
        return clash
    return adapter, document_id, provision_label, provision


@_never_raises
@_note_former_id
@_warn_fca_suffix
@_carry_licence
def get(ref, source=None, granularity="provision", limit=None, offset=0, provision=None, jurisdiction=None):
    """Cache-only read. Never fetches — a miss returns the ingest call to make.

    Oversized results are gated, not truncated: with no explicit `limit`, a
    document with more than DEFAULT_PROVISION_LIMIT provisions returns
    `too_large` and nothing else, with the total and the override in `hint`.
    `limit=0` returns everything; `limit=N`/`offset=M` pages. Returning the
    first 200 of 1,247 unasked would be an answer that looks complete and
    isn't — the exact failure this codebase is built to refuse.

    A reference by a name several cached documents carry ("Data Protection Act 2018", "DPA 2018") is `ambiguous`,
    with the candidates, unless `source` or `jurisdiction` (a name or short code, or a list) leaves exactly one.
    A reference by id is never ambiguous.
    """
    refusal = _bad_text("ref", ref, source) or _bad_paging(limit, offset, source)
    if refusal is not None:
        return refusal
    jurisdictions, refusal = _jurisdictions(jurisdiction, source)
    if refusal is not None:
        return refusal
    target = _target(ref, source, provision, jurisdictions)
    if isinstance(target, dict):
        return target
    adapter, document_id, provision_label, provision = target

    # Answered from the index when it holds this document; the JSON is read otherwise (and the
    # envelope says so in result.index when the index itself was the problem).
    with index.LOCK:
        view, why = _view(adapter, document_id)
        if view is not None:
            try:
                return _get_from(adapter, document_id, view, provision_label, provision, granularity, limit, offset)
            except Exception as error:
                why = index.fault(error)
    envelope = _get_from_json(adapter, document_id, ref, provision_label, provision, granularity, limit, offset)
    return _note_fallback(envelope, why)


# the tail of a reference that names a provision of an act ("Article 6", "s 21"): what `get` must not drop
_PROVISION_TAIL = re.compile(
    r"^(?:(?:art(?:icle|ikel)?|ss?|sec(?:tion)?|reg(?:ulation)?|rule|para(?:graph)?|recital|annex|sch(?:edule)?|chapter|part|title)"
    r"\.?\s*\d|\d+\s*(?:kap\.?|§))", re.IGNORECASE)


def _jurisdictions(jurisdiction, source):
    """(full jurisdiction names or None, None), or (None, error envelope) for a name that is not one. "all" is no narrowing."""
    values = [v for v in scoping.as_list(jurisdiction) or () if str(v).strip().casefold() != "all"]
    try:
        return (scoping.jurisdictions(values) if values else None), None
    except ValueError as error:
        return None, response("error", source=source, error=str(error))


def _split_reference(ref, source, jurisdictions=None):
    """(adapter, document_id, provision_label) when `ref` is an act and a provision side by side ("MiCA Article 59",
    "Article 6 GDPR", "Financial Services and Markets Act 2000 s 21"), as `search` mode auto splits a citation; or a
    not_found envelope when the act resolves and the tail names a provision it lacks; else None (the reference stands
    as `_resolve` took it); or an `ambiguous` envelope when the act is a name several cached documents carry.
    Never the whole act in place of a provision the reference names."""
    if source is None:
        detect = lambda text: registry.detect(text, None, jurisdictions)
    else:
        adapter = registry.adapter_for(source)
        if adapter is None:
            return None
        detect = lambda text: (registry.resolve_named(text, {source}, jurisdictions)
                               or (lambda r: None if r is None else (adapter, *r))(registry.resolve_in(adapter, text)))
    unmatched, fault = None, None
    try:
        for adapter, document_id, tail in _act_and_provision(ref, detect):
            wanted = _spell(adapter, tail)
            try:
                if _cited_units(adapter, document_id, wanted):
                    return adapter, document_id, wanted
            except _ReadFault as error:
                fault = fault or error  # another way of splitting the words may name a document that reads
                continue
            if unmatched is None and _PROVISION_TAIL.match(tail):
                unmatched = (adapter, document_id, tail)
    except registry.AmbiguousReference as error:
        return _ambiguous(error)
    if fault is not None:
        raise fault  # no candidate answered, and one could not be read: not an absence
    if unmatched is None:
        return None
    adapter, document_id, tail = unmatched
    if document_id not in (adapter.documents() or ()):
        return adapter, document_id, _spell(adapter, tail)  # not cached: get says so, with the ingest hint
    return response("not_found", source=adapter.NAME,
                    error=f"{ref!r} names {document_id!r}, but {tail!r} matches no provision in it")


def _view(adapter, document_id):
    """(View, None), or (None, reason): the index cannot answer for this document right now."""
    if not index.indexed(adapter):
        return None, None
    connection = index.ready({adapter.NAME})
    if connection is None:
        return None, index.reason()
    try:
        return index.view(adapter, document_id, connection), None
    except Exception as error:
        return None, index.fault(error)


def _note_fallback(envelope, why):
    """Say in result.index that the JSON was read because the index could not be used."""
    if why and isinstance(envelope.get("result"), dict):
        envelope["result"]["index"] = f"not used: {why}"
    return envelope


def _uncached_note(adapter, document_id):
    """"; <why>" when the adapter can say why a document is not cached (e.g. its parse failed the gate), else ""."""
    extra = getattr(adapter, "uncached_hint", lambda _: None)(document_id)
    return f"; {extra}" if extra else ""


def _get_from_json(adapter, document_id, ref, provision_label, provision, granularity, limit, offset):
    try:
        units = adapter.provisions(document_id)
    except Exception as error:
        return response(
            "error",
            source=adapter.NAME,
            error=f"could not read {document_id!r}: {type(error).__name__}: {error}",
        )
    if units is None:
        hint = f"call ingest with ref={_ingest_ref(adapter, ref)!r}"
        extra = getattr(adapter, "uncached_hint", lambda _: None)(document_id)
        if extra:
            hint += "; " + extra
        return response(
            "not_cached",
            source=adapter.NAME,
            error=f"{document_id!r} is not in the local cache",
            hint=hint,
        )

    units, wanted = _select(units, provision_label, provision, adapter.NAME)
    return _get_envelope(adapter, document_id, units, wanted, len(units), list, granularity, limit, offset, found=None)


def _get_from(adapter, document_id, view, provision_label, provision, granularity, limit, offset):
    wanted = provision if provision is not None else provision_label
    selected = view.select(wanted, adapter.NAME)
    return _get_envelope(
        adapter, document_id, selected, wanted, len(selected), view.load, granularity, limit, offset, found=list(view.warnings)
    )


def _get_envelope(adapter, document_id, selected, wanted, total, load, granularity, limit, offset, found):
    """The `get` answer. `selected` is the units (or their positions in the index), `load` makes them units."""
    if wanted is not None and not total:
        return response(
            "not_found",
            source=adapter.NAME,
            error=f"no provision {wanted!r} in {document_id!r}",
            hint=("guidance paragraphs are cited by number (\"10.7\", \"paragraph 10.7\") or id (\"p10.7\"); "
                  "points are \"p10.7.a\"; numbering that restarts is \"Annex I, paragraph 4\"") if adapter.NAME == "guidance"
            else getattr(adapter, "not_found_hint", lambda *_: None)(document_id, wanted),
        )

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
        selected = selected[offset:] if limit == 0 else selected[offset : offset + limit]
    units = load(selected)

    tree = adapter.document(document_id) if granularity == "document" else None
    document = _document_block(adapter, document_id, tree)
    result = {"total": total, "returned": len(units)}
    # An adapter may say what a reader must know before treating the text as current.
    notices = getattr(adapter, "warnings", None)
    if found is None:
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
        document=document,
        result=result,
    )


def _document_facts(adapter, document_id):
    """The document's facts from the index, else read by the adapter; {} when the source keeps none."""
    held = index.document_facts(adapter, document_id) if index.indexed(adapter) else None
    if held is not None:
        return held
    reader = getattr(adapter, "facts", None)
    try:
        return reader(document_id) if reader is not None else {}
    except Exception:
        return {}  # facts are an addition to the answer: a document that cannot yield them is still served


def _document_block(adapter, document_id, tree):
    """`get`'s `document`: with granularity "document" the source's own tree (a source with none gives None), else None;
    in both, the document's facts under `facts` when it has any (gateway/README.md, "Document facts")."""
    found = _document_facts(adapter, document_id)
    if not found:
        return tree
    return {**(tree if isinstance(tree, dict) else {}), "facts": found}


@_never_raises
def list_sources(source=None):
    """Which sources exist, which verbs each answers, how much is cached.

    With `source`, `result.document_facts` also lists that source's documents: {document_id: facts} (the facts
    `get` returns on `document.facts`, gateway/README.md "Document facts"); an unknown source is an error."""
    if source is not None and registry.adapter_for(source) is None:
        return response("error", error=f"unknown source {source!r} (known: {', '.join(sorted(registry.ADAPTERS))})")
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
        held = set(adapter.documents())
        sources[name] = {
            "verbs": sorted(adapter.CAPABILITIES),
            "jurisdiction": schema.JURISDICTIONS.get(name, "per publisher (EU or UK)"),
            "documents": document_count,
            "aliases": {d["document_id"]: d["aliases"] for d in instrument_aliases.documents()
                        if d["source"] == name and d["document_id"] in held},
        }
    result = {"sources": sources, "index": index.describe()}
    if source is not None:
        adapter = registry.adapter_for(source)
        result["document_facts"] = {d: _document_facts(adapter, d) for d in adapter.documents()}
    return response("ok", result=result)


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


# The search index for one `source` filter, kept between calls while nothing it was built from
# has changed: (signature, index). See _index().
_INDEX_CACHE = {}
_DEFINED_TERM = index.DEFINED_TERM
_GUIDANCE_KEYS = ("issuer", "doc_type", "legal_weight", "lifecycle_status", "responses_close", "title", "references", "tags")
# what a search hit carries beyond the common keys, by source: the type the source itself gives, shown and never filtered
_HIT_KEYS = {"guidance": _GUIDANCE_KEYS, "fca": ("provision_type",)}
_OPTIONAL_HIT_KEYS = {"fca"}  # a Handbook provision may carry no type; a guidance document always has its keys
_STATUS_KEYS = ("status", "in_force_from", "ceases", "pending_text", "pending_title")


def _known_status(unit):
    return {key: unit[key] for key in _STATUS_KEYS if key in unit and unit[key] not in (None, "")}


def _append_hit_status(verb):
    """Add source facts last, after every pre-existing key (including auto's match_kind)."""
    @functools.wraps(verb)
    def wrapped(*args, **kwargs):
        envelope = verb(*args, **kwargs)
        for hit in envelope.get("provisions") or []:
            hit.update(hit.pop("_status", {}))
        return envelope
    return wrapped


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


def _digest(units):
    """What the search table needs from one document's units, so the units themselves can be dropped:
    its table rows, and the facts `_build_index` keeps beside the table."""
    ids = collections.Counter((u["source"], u["document_id"], u["id"]) for u in units)  # rep: the id repeats in its document
    prefixed = _prefixed_sources()
    rows, defined, extra, where, placed = [], [], {}, {}, {}
    for position, unit in enumerate(units):
        key = (unit["source"], unit["document_id"], unit["id"])
        jurisdiction, layer = schema.jurisdiction_for(unit), schema.layer_for(unit)
        issuer = str(unit["issuer"]).casefold() if unit.get("issuer") else None
        rows.append((unit["source"], unit["document_id"], unit["id"], unit["label"], unit["url"], unit["text"],
                     jurisdiction, issuer, layer, int(ids[key] > 1)))
        if key not in placed and (unit.get("_place") or ids[key] > 1):  # a repeated id is answered by its first unit, placed or not (as index.places does)
            placed[key] = tuple(unit["_place"]) if unit.get("_place") else (None, [])
        where[(unit["source"], unit["document_id"])] = (jurisdiction, issuer, layer)
        if unit["source"] in prefixed:
            found = _DEFINED_TERM.search(unit["label"])
            if found:
                excerpt = unit["text"][:120]
                defined.append((position, found.group(1).casefold(), (*key, unit["label"], unit["url"], excerpt, excerpt)))
        if unit["source"] in _HIT_KEYS:
            extra.setdefault(key, {}).update({k: (unit.get(k) if unit["source"] in _OPTIONAL_HIT_KEYS else unit[k])
                                               for k in _HIT_KEYS[unit["source"]]})
        status = _known_status(unit)
        if status or ids[key] > 1:
            extra.setdefault(key, {}).setdefault("_status", status)
    return {"rows": rows, "defined": defined, "extra": extra, "where": where, "placed": placed,
            "repeats": any(count > 1 for count in ids.values())}


# One digest per document, kept between builds of the JSON-path index while the corpus signature is unchanged:
# (signature, {(source, document_id): digest}). Reading a document (and, for guidance, resolving its citations)
# is most of what a build costs, and the index is built again for every other source filter. The signature
# covers every file of every source and the readers themselves, so a changed, added or removed file, or a
# replaced reader, drops all of it (one source's units can depend on another's file).
_DIGESTS = (None, {})


def _build_index(source, signature=None):
    """The in-memory search table over every cached document of `source` (all if None), and what was skipped.

    This is the thing common/query.py could not do: it indexes only top-level output/*.json, silently missing
    output/secondary/ (37 instruments), output/uk/ (3) and all of FCA, so it answered from four documents out
    of more than forty with no indication anything was left out. With a `signature` a document read here is
    kept (as its digest) for the next build."""
    global _DIGESTS
    skipped = []
    kept = _DIGESTS[1] if signature is not None and _DIGESTS[0] == signature else {}
    digests, fresh = [], {}
    for name, adapter in registry.ADAPTERS.items():
        if source is not None and name not in source:
            continue
        try:
            document_ids = adapter.documents()
        except Exception as error:
            skipped.append({"source": name, "document_id": None,
                            "error": f"{type(error).__name__}: {error}"})
            continue
        for document_id in document_ids:
            digest = kept.get((name, document_id))
            if digest is None:
                try:
                    registry.layer_of(name, document_id)  # an unclassified document is unread, as the index treats it
                    units = adapter.provisions(document_id)
                except Exception as error:
                    skipped.append({"source": name, "document_id": document_id,
                                    "error": f"{type(error).__name__}: {error}"})
                    continue
                digest = _digest(units) if units else {}
                fresh[(name, document_id)] = digest
            if digest:
                digests.append(digest)
    if signature is not None:
        _DIGESTS = (signature, {**kept, **fresh})
    connection = sqlite3.connect(":memory:", check_same_thread=False)  # used under _INDEX_LOCK
    connection.execute(
        """
        CREATE VIRTUAL TABLE units USING fts5(
            source UNINDEXED,
            document_id UNINDEXED,
            citation_id UNINDEXED,
            label UNINDEXED,
            url UNINDEXED,
            text,
            jurisdiction UNINDEXED,
            issuer UNINDEXED,
            layer UNINDEXED,
            rep UNINDEXED
        )
        """
    )
    # Only what a search reads afterwards is kept, never the units themselves: the index already
    # holds their text once, and a kept index is held for the life of the process.
    defined, extra, where, placed, offset = {}, {}, {}, {}, 0
    for digest in digests:
        connection.executemany(
            "INSERT INTO units (source, document_id, citation_id, label, url, text, jurisdiction, issuer, layer, rep) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", digest["rows"])
        for position, term, entry in digest["defined"]:
            defined.setdefault(term, []).append((offset + position, entry))
        extra.update(digest["extra"])
        where.update(digest["where"])
        for key, place in digest["placed"].items():
            placed.setdefault(key, place)
        offset += len(digest["rows"])
    index = {
        "connection": connection,
        "provisions": offset,
        "documents": len(where),
        "defined": defined,
        "extra": extra,
        "placed": placed,
        "where": where,
        "repeats": any(digest["repeats"] for digest in digests),
    }
    return index, skipped


def _index(source):
    """(index, skipped) for a search over `source`, read from the JSON. Call with _INDEX_LOCK held.

    This is the fallback path: a search normally answers from the persistent index (gateway/index.py).

    Building it reads every cached document, so it is kept and reused, but only while the corpus
    signature is exactly what it was when the index was built: a regenerated, added or removed
    output file changes the signature and the index is rebuilt, so a search still never answers
    from a stale index. An index is kept only if every document was read and no file changed
    while it was being built. LEX_SEARCH_NO_CACHE=1 rebuilds on every call.
    """
    global _DIGESTS
    signature = None if os.environ.get("LEX_SEARCH_NO_CACHE") else _corpus_signature()
    kept = _INDEX_CACHE.get(source)
    if signature is not None and kept is not None and kept[0] == signature:
        return kept[1], []
    _INDEX_CACHE.pop(source, None)
    index, skipped = _build_index(source, signature)
    unchanged = signature is not None and _corpus_signature() == signature
    if signature is not None and not unchanged:
        _DIGESTS = (None, {})  # a file changed while it was built: nothing read then is trusted
    if unchanged and not skipped:
        if len(_INDEX_CACHE) >= _INDEX_CACHE_MAX:
            _INDEX_CACHE.clear()
        _INDEX_CACHE[source] = (signature, index)
    return index, skipped




def _dutch_search(index, queries, rows, limit, scope=None, fill=True):
    """Search adapted for a source whose words are compounds (adapter attribute SEARCH_PREFIX, Dutch): units whose
    label is the definition of a term the query names come first, and words that begin with a one-word query
    (`crypto` -> `cryptoactiva`, `cryptoactivadienstverlener`) fill what the exact match left. Other sources are untouched.
    `fill=False` (the phrase and all-words legs of mode "auto") only de-duplicates, as the default does, and adds neither."""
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

    wanted = {q.strip().casefold() for q in queries} if fill else set()
    for _position, row in sorted(entry for term in wanted for entry in index["defined"].get(term, ())):
        if scope is None or scoping.holds(scope, row[0], row[1], *index["where"][(row[0], row[1])]):
            add(row)  # in corpus order, whichever query named the term
    for row in rows:
        add(row)
    words = [q for q in queries if re.fullmatch(r"\w+", q.strip())] if fill else []
    if words and len(out) < limit:
        marks = ",".join("?" * len(prefixed))
        expr = " OR ".join(f'"{w.strip()}"*' for w in words)
        extra, extra_params = scoping.sql(scope, _JSON_COLUMNS) if scope else ("", [])
        for row in connection.execute(
            "SELECT source, document_id, citation_id, label, url, "
            "snippet(units, 5, '', '', '...', 12), snippet(units, 5, '**', '**', '...', 12) "
            f"FROM units WHERE units MATCH ? AND source IN ({marks}){extra} ORDER BY rank{', rowid' if scope else ''} LIMIT ?",
            (expr, *sorted(prefixed), *extra_params, limit),
        ):
            add(row)
    return out[:limit]


_JSON_COLUMNS = ("source", "document_id", "jurisdiction", "issuer", "layer")


def _names(source):
    """`source` (one name, several, or None) as a tuple of names, or None for every source."""
    if source is None:
        return None
    return (source,) if isinstance(source, str) else tuple(source)


# a provision named after a document: "..., Article 5", "uksi/2017/692 reg 3(1)", "gdpr art 5"
_PINPOINT = re.compile(r"(?:^|[\s,;])(?:art(?:icle|ikel)?|sections?|reg(?:ulation)?|paragraphs?|para|recital|annex|schedule|rule|kap|§)\.?\s*\d[\w().:-]*\s*$",
                       re.IGNORECASE)


def _applied(names, document, jurisdiction, issuer, layer, tags=None):
    given = [("source", names), ("document", scoping.as_list(document)), ("jurisdiction", scoping.as_list(jurisdiction)),
             ("issuer", scoping.as_list(issuer)), ("layer", scoping.as_list(layer)),
             *[(facet, values) for facet, values in (tags or {}).items() if values is not None]]
    return ", ".join(f"{key}={list(value)}" for key, value in given if value is not None)


def _scope(names, source, document, jurisdiction, issuer, layer, tags=None, reader="search"):
    """(scope, None), or (None, envelope) when a filter is unknown, names a document that is not there, or the
    filters cannot overlap. Never widens: a bad value is refused, not dropped."""
    try:
        wanted_jurisdictions = scoping.jurisdictions(scoping.as_list(jurisdiction))
        wanted_issuers = scoping.issuers(scoping.as_list(issuer))
        wanted_layers = scoping.layers(scoping.as_list(layer))
    except ValueError as error:
        return None, response("error", source=source, error=str(error))
    refs = scoping.as_list(document)
    documents = None
    if refs is not None:
        if not refs:
            return None, response("error", source=source, error="document names no reference")
        documents = []
        for ref in refs:
            resolved = _resolve(ref, None, wanted_jurisdictions, set(names) if names else None)
            if isinstance(resolved, dict):
                return None, resolved  # not_found, naming the reference; or ambiguous, listing the documents it names
            adapter, document_id, label = resolved
            names_document = getattr(adapter, "names_document", None)
            if names_document is not None and names_document(document_id, label):
                label = None  # a chapter reference ("CASS 13") is the document, not a provision of it
            if label is not None or _PINPOINT.search(ref):  # not every adapter reports the pinpoint it dropped
                return None, response(
                    "error", source=adapter.NAME,
                    error=f"document takes a whole document, but {ref!r} names a provision; "
                          "name the document alone, or use get for a provision")
            try:
                cached = document_id in adapter.documents()
            except Exception as error:
                return None, response("error", source=adapter.NAME,
                                      error=f"could not list {adapter.NAME} documents: {type(error).__name__}: {error}")
            if not cached:
                return None, response(
                    "not_cached", source=adapter.NAME,
                    error=f"{ref!r} ({document_id}) is not among the cached documents {reader} reads",
                    hint=f"call ingest with ref={_ingest_ref(adapter, ref)!r}" + _uncached_note(adapter, document_id))
            if (adapter.NAME, document_id) not in documents:
                documents.append((adapter.NAME, document_id))
    if any(v is not None for v in (tags or {}).values()):
        try:
            tagged = scoping.tagged_documents(registry.ADAPTERS.get("guidance"), tags)
        except ValueError as error:
            return None, response("error", source=source, error=str(error))
        documents = tagged if documents is None else [d for d in documents if d in tagged]
        if not documents:
            return None, response(
                "not_found", source=source,
                error="no cached guidance document carries these tags"
                      + (" among the documents named" if refs is not None else "")
                      + f": {_applied(names, document, jurisdiction, issuer, layer, tags)}")
    guidance = getattr(registry.ADAPTERS.get("guidance"), "issuer_of", lambda _id: None)
    scope = scoping.combine(names, documents, wanted_jurisdictions, wanted_issuers, lambda _id: (guidance(_id) or "").casefold(),
                             wanted_layers)
    scope["applied"] = _applied(names, document, jurisdiction, issuer, layer, tags)
    if not scope["sources"]:
        return None, response(
            "not_found", source=source, result={"scope": scope["report"]},
            error=f"these filters select no source: {scope['applied']}")
    return scope, None


def _scope_result(result, scope):
    """What result.scope and result.warnings add to a search that was narrowed by document, jurisdiction or issuer."""
    result["scope"] = scope["report"]
    if "fca" in scope["sources"]:
        hook = getattr(registry.ADAPTERS["fca"], "scope_warning", None)
        result["warnings"] = [hook() if hook is not None else
                              "FCA Handbook: search reads the cached chapters only and never fetches; "
                              "an uncached chapter is not searched (ingest it to include it)"]


def _facets(counted, cap=None):
    """The result keys `total`, `capped` and `facets` from [(source, document_id, jurisdiction, issuer, layer, count)].

    `total` is how many provisions the whole search matches (what an unlimited search would return), `facets`
    counts them by layer, jurisdiction and issuer (a document without one adds to none of that facet, so `issuer`
    covers guidance only) and lists the ten documents with most hits. `capped` is true when the count reached
    index.MATCH_CAP: `total` is then that cap, a lower bound, and `facets` is null, since a cut-off count would
    mislead. `limit` plays no part.
    """
    cap = index.MATCH_CAP if cap is None else cap
    total = sum(row[5] for row in counted)
    if total >= cap:
        return {"total": cap, "capped": True, "facets": None}
    out = {}
    for position, name in ((4, "layer"), (2, "jurisdiction"), (3, "issuer")):
        tally = {}
        for row in counted:
            if row[position] is not None:
                tally[row[position]] = tally.get(row[position], 0) + row[5]
        out[name] = dict(sorted(tally.items(), key=lambda item: (-item[1], item[0])))
    top = sorted(counted, key=lambda row: (-row[5], row[0], row[1]))[:10]
    out["documents"] = [{"source": row[0], "document_id": row[1], "count": row[5]} for row in top]
    out.update(_tag_facets(counted))
    return {"total": total, "capped": False, "facets": out}


def _tag_facets(counted):
    """{"instrument": {id: n}, "firm_type": ..., "topic": ...}: matched provisions counted by guidance tag (a document
    with no tag adds to none; the keys are absent when no matched document is tagged)."""
    reader = getattr(registry.ADAPTERS.get("guidance"), "tags_of", None)
    if reader is None:
        return {}
    tallies = {"instrument": {}, "firm_type": {}, "topic": {}}
    for row in counted:
        if row[0] != "guidance":
            continue
        tags = reader(row[1]) or {}
        for key, facet in (("instrument", "instruments"), ("firm_type", "firm_types"), ("topic", "topics")):
            for tag in tags.get(facet, ()):
                tallies[key][tag] = tallies[key].get(tag, 0) + row[5]
    return {k: dict(sorted(v.items(), key=lambda item: (-item[1], item[0]))) for k, v in tallies.items() if v}


def _not_searched(source, scope):
    """result.not_searched: what the search was asked to cover and could not, because it is not held at all.

    Each entry is {source, document_id, reason, detail}. It is a different list from `skipped` (documents held
    but unreadable, each with its error): nothing is in both. Only a source that knows its own gap says it, through
    an adapter hook `not_searched()` (today the FCA Handbook, of which only some chapters are cached). A search
    that names its documents has no gap: those are the documents it searches."""
    if scope is not None and scope["documents"] is not None:
        return []
    out = []
    for name in (scope["sources"] if scope is not None else _names(source) or tuple(registry.ADAPTERS)):
        hook = getattr(registry.ADAPTERS[name], "not_searched", None)
        for entry in (hook() if hook is not None else ()):
            out.append({"source": name, **entry})
    return out


def _answer(source, hits, documents, provisions, skipped, scope, counted):
    result = {"documents_indexed": documents, "provisions_indexed": provisions, "skipped": skipped,
              "not_searched": _not_searched(source, scope)}
    if scope is not None:
        _scope_result(result, scope)
    result.update(_facets(counted))
    # limit=0 asks for the count without hits: matches with no hits listed are still an answer
    found = bool(hits) or result["total"] > 0
    error = _incomplete_error("search", found, skipped)
    if scope is not None and not documents and not skipped:
        error = f"no cached document lies inside the scope: {scope['applied']}"
    return response(_status(found, skipped), source=source, provisions=hits, result=result, error=error)


@_never_raises
@_append_hit_status
@_note_former_id
@_warn_fca_suffix
@_carry_licence
def search(queries, source=None, limit=defaults.LIMIT, document=None, jurisdiction=None, issuer=None, layer=None, mode=None,
           instrument=None, firm_type=None, topic=None):
    """Full-text search across every cached source at once.

    `queries` is a list: query expansion is the caller's job (an agent
    expanding "safeguarding" into "safeguarding", "custody",
    "segregation of client funds"), not this tool's. They are ORed.
    `source` is one source, a list of them, or None for all.

    `document` (references, resolved as `get` resolves them), `jurisdiction` (names or short codes, or "all") and
    `issuer` (guidance publishers) and `layer` (legislation, rules, guidance) each take one value or a list and narrow the search before `limit`
    applies. They combine by intersection, with each other and with `source`; result.scope says what ran.

    `instrument`, `firm_type` and `topic` (guidance tags, the controlled vocabulary in common/guidance_vocabulary.json)
    each take one id or a list; they keep only guidance documents carrying ANY listed id of a facet and ALL facets given,
    and combine with the other filters by intersection. An untagged document never matches; an unknown id is refused.

    `mode` is None (or "plain", or "default"): today's search, unchanged. "auto" is a cascade that says what it did (see
    `_search_auto`): a citation, else the exact phrase, else every word, else the prefix match, else (looser, labelled) a
    citation inside the question, a spelling correction, a ranked match on the rarer words. A search that finds nothing carries
    result.reason and a hint (see `_explain`); the defaults are in gateway/defaults.py.

    Answered from the index (gateway/index.py), which is brought up to date when a process
    first reads and after an ingest. A source without index hooks, or an index that cannot be
    used, is read from its JSON as before (see _index).
    """
    if isinstance(queries, str):
        queries = [queries]  # one query, never its characters
    if not queries:
        return response("error", error="search needs at least one query string")
    if not isinstance(queries, (list, tuple)) or not all(isinstance(q, str) for q in queries):
        return response("error", source=source, error="queries must be a string or a list of strings")
    refusal = _bad_paging(limit, 0, source, limit_none=False)
    if refusal is not None:
        return refusal
    mode = None if mode is None else str(mode).strip().casefold()
    if mode not in (None, *MODES):
        return response("error", error=f"unknown mode {mode!r} (known: {', '.join(MODES)})")
    if any(str(v).strip().casefold() == "all" for v in scoping.as_list(jurisdiction) or ()):
        jurisdiction = None  # "all" is the default said out loud: no narrowing by jurisdiction
    names = _names(source)
    for name in names or ():
        if registry.adapter_for(name) is None:
            known = ", ".join(sorted(registry.ADAPTERS))
            return response("error", error=f"unknown source {name!r} (known: {known})")
    scoped = None
    tags = {"instruments": scoping.as_list(instrument), "firm_types": scoping.as_list(firm_type), "topics": scoping.as_list(topic)}
    if (document is not None or jurisdiction is not None or issuer is not None or layer is not None
            or any(v is not None for v in tags.values())):
        scoped, refusal = _scope(names, source, document, jurisdiction, issuer, layer, tags)
        if refusal is not None:
            return refusal
        names = scoped["sources"]

    scope = names or tuple(registry.ADAPTERS)
    if mode == "auto":
        answer = _search_auto(queries, source, scope, names, limit, scoped)
        answer = _term_leg(answer, queries, source) if scoped is None else answer
    else:
        usable, ignored = _split_queries(queries)
        if not usable:
            return _not_run(source, ignored)
        answer = _note_ignored(_search_dispatch(usable, source, scope, names, limit, scoped), ignored, [])
    given = {"source": source, "document": document, "jurisdiction": jurisdiction, "issuer": issuer, "layer": layer,
             "instrument": instrument, "firm_type": firm_type, "topic": topic}
    return _explain(answer, queries, mode, [k for k, v in given.items() if v is not None])


# ---- common words. A query made only of the words in gateway/common_words.py is not run.

_WORD = re.compile(r"[^\W_]+")


def _tokens(text):
    return [common_words.fold(w) for w in _WORD.findall(str(text))]


def _quoted(query):
    """True for a query the caller wrapped in double quotes round two or more words: an exact phrase, run as written."""
    text = str(query).strip()
    return len(text) > 1 and text[0] in '"\u201c' and text[-1] in '"\u201d' and len(_WORD.findall(text)) > 1


def _split_queries(queries):
    """(the queries to run, the queries left out): one is left out when every word in it is a common word and it is not
    a quoted phrase of two or more words. A query with no word at all (punctuation) is run as it always was."""
    usable, ignored = [], []
    for query in queries:
        tokens = _tokens(query)
        (ignored if tokens and not _quoted(query) and all(t in common_words.COMMON for t in tokens) else usable).append(query)
    return usable, ignored


def _all_words(query):
    """(words kept, words left out) of one query for the all-words leg: common words go while a distinctive one
    remains, and a quoted phrase keeps them all (the caller said they matter)."""
    words = [w for w in query.split() if re.search(r"\w", w)]
    if len(words) < 2 or _quoted(query):
        return words, []
    kept = [w for w in words if not (_tokens(w) and all(t in common_words.COMMON for t in _tokens(w)))]
    if not kept:
        return words, []
    return kept, [w for w in words if w not in kept]


def _words_of(texts):
    return list(dict.fromkeys(w.lower() for text in texts for w in _WORD.findall(str(text))))


def _explain(answer, queries, mode, filters):
    """Say why on an answer that found nothing: result.reason (a short code a host can count and group) and a hint that
    names the next call. Codes: only_common_words (not run), filtered_out (the filters in `filters` excluded matches
    that exist: result.unfiltered says how many and where), not_held (a cited document is not cached),
    provision_not_found (the cited document is held, the provision is not), no_act_named (a provision without an
    act), no_token_match (no cached text has the words: result.unmatched_terms). An answer that found something is
    returned as it is."""
    result = answer.get("result")
    if answer.get("status") != "not_found" or not isinstance(result, dict):
        return answer
    again = {"mode": "auto"} if mode != "auto" else {}
    reason, hint = None, None
    if filters:
        wider = search(queries, mode=mode, limit=0)
        total = (wider.get("result") or {}).get("total", 0) if wider.get("status") == "ok" else 0
        if total:
            facets = wider["result"]["facets"] or {}
            where = sorted((facets.get("jurisdiction") or {}).items(), key=lambda kv: (-kv[1], kv[0]))
            reason = "filtered_out"
            result["unfiltered"] = {"total": total, "facets": {k: facets.get(k) for k in ("jurisdiction", "layer", "issuer", "documents")}}
            hint = (f"{total} provisions match without {', '.join(filters)}"
                    + (f", most in {where[0][0]} ({where[0][1]})" if where else "")
                    + ": repeat the search without it" + (f", or with jurisdiction={where[0][0]!r}" if where else ""))
    for query in ([] if reason else queries):
        if not _citation_shaped(query):
            continue
        looked = get(query)
        if (looked.get("result") or {}).get("reason") == "not_held" and looked.get("hint"):
            reason, hint = "not_held", looked["hint"]
        elif looked.get("status") == "not_cached":
            reason, hint = "not_held", f"{looked.get('error')}; it is not searched. {looked.get('hint') or 'Ingest it to search it'}"
        elif looked.get("status") == "not_found" and re.search(r"matches no provision|^no provision .* in '", looked.get("error") or ""):
            held = re.match(r"'[^']*' names '([^']+)'|no provision .* in '([^']+)'", looked["error"])
            reason, hint = "provision_not_found", looked["error"] + (
                f". Find the provision by its subject: search([<words>], document={(held[1] or held[2])!r})" if held else "")
            if looked.get("hint"):
                hint += ". " + looked["hint"]
        elif looked.get("status") == "not_found":
            reason, hint = "no_act_named", (f"{query!r} cites a provision but names no act held here: put the act first, by title, "
                                            "abbreviation or id (\"MiCA Article 59\"); sources lists what is held")
        if reason:
            break
    if reason is None and result.get("single_term"):
        reason = "one_distinctive_word"
        hint = (f"only {result['single_term']!r} is left once question words are left out, and a ranked match needs two; "
                f"search it alone with mode=\"plain\", or add a second distinctive word")
    if reason is None:
        reason = "no_token_match"
        missing = result.get("unmatched_terms")
        if missing:
            rest = [w for w in dict.fromkeys(w for q in queries for w in _tokens(q)) if w not in missing and w not in common_words.COMMON]
            hint = (f"no cached text contains {', '.join(missing)}"
                    + (f"; search {' '.join(rest)!r} alone" if rest else "; try another word for it, or sources to see what is held"))
        else:
            hint = ("no cached text matches these words together" + ("" if mode == "auto" else
                    '; mode="auto" also tries every word in any order, a looser ranked match and a spelling correction')
                    + "; try fewer or other words, or a quoted phrase of two words")
    result["reason"] = reason
    answer["hint"] = hint
    if not answer.get("error"):
        answer["error"] = f"nothing found ({reason})"
    return answer


def _not_run(source, ignored):
    words = _words_of(ignored)
    return response(
        "not_run", source=source,
        result={"ignored_terms": words, "ignored_queries": list(ignored), "reason": "only_common_words"},
        error=f"no search ran: {'every query is' if len(ignored) > 1 else 'the query is'} made only of common words "
              f"({', '.join(words)}), which match most provisions and tell you nothing",
        hint='add a distinctive word, or quote an exact phrase of two or more words, for example "shall not"')


def _note_ignored(answer, ignored, dropped):
    """Say on a search that ran what it left out: result.ignored_queries (whole queries) and result.ignored_terms
    (words, from those queries and from the all-words leg)."""
    terms = _words_of([*ignored, *dropped])
    if terms and isinstance(answer.get("result"), dict):
        answer["result"]["ignored_terms"] = terms
        if ignored:
            answer["result"]["ignored_queries"] = list(ignored)
    return answer


def _search_dispatch(queries, source, scope, names, limit, scoped, leg=None, cited=None, expr=None):
    """One search over the index, or over the JSON where the index cannot answer. `leg` (None is the default
    mode), `cited` and `expr` (the match expression of a looser leg) are the ones of `_search_auto`."""
    why = None
    if all(index.indexed(registry.ADAPTERS[name]) for name in scope):
        with index.LOCK:
            # a narrowed search over several sources ranks against everything indexed, so all of it must be current
            connection = index.ready(None if scoped is not None and len(scope) > 1 else set(scope))
            if connection is not None:
                try:
                    found = _search_indexed(connection, queries, source, scope, names, limit, scoped, leg, cited, expr)
                    if found is not None:
                        return found
                except sqlite3.Error as error:
                    why = index.fault(error)
            else:
                why = index.reason()
    with _INDEX_LOCK:
        return _note_fallback(_search_locked(queries, source, limit, scoped, leg, cited, expr), why)


MODES = ("default", "plain", "auto")  # "plain" is the plain search; "default" is the same, kept from 1.3.0
LEGS = ("citation", "phrase", "all_words", "prefix", "embedded", "corrected", "any_words")  # the legs of mode "auto", in the order they are tried


def _match_expr(queries, leg=None):
    """The FTS5 match for one leg: the queries as phrases ORed (every leg but "all_words"), or for "all_words" each
    query of two or more words as those words ANDed, in any order, the queries ORed (common words left out, see `_all_words`).
    None when no query has two words."""
    if leg != "all_words":
        if leg == "phrase":
            queries = [forgiving.quoted_phrase(q) or q for q in queries]  # `exact phrase: "x y" in law` is the phrase x y
        # FTS5's own quoting rule: a literal " inside a quoted phrase must be doubled.
        return " OR ".join(f'"{q.replace(chr(34), chr(34) * 2)}"' for q in queries)
    groups = []
    for query in queries:
        words = [w for w in query.split() if re.search(r"\w", w)]
        if len(words) > 1:
            words = _all_words(query)[0]
            groups.append("(" + " AND ".join(f'"{w.replace(chr(34), chr(34) * 2)}"' for w in words) + ")")
    return " OR ".join(groups) or None


def _in_scope(adapter, document_id, names, scoped):
    """True if a document lies inside the filters of the search (the test `_skipped_in_scope` applies to a skipped one)."""
    if names is not None and adapter.NAME not in names:
        return False
    if scoped is None:
        return True
    issuer = index.document_issuer(adapter, document_id)
    return scoping.holds(scoped, adapter.NAME, document_id, schema.jurisdiction_for({"source": adapter.NAME, "issuer": issuer}),
                         issuer, index._layer(adapter.NAME, document_id))


def _cited_units(adapter, document_id, wanted):
    """The units a citation selects (the provision and what sits beneath it, in document order), as `get` selects them:
    from the index where it holds the document, else from the JSON. [] when the document or provision is not held.
    Raises `_ReadFault` when the JSON cannot be read: that is a fault, not an absence."""
    with index.LOCK:
        view, _why = _view(adapter, document_id)
        if view is not None:
            try:
                return view.load(view.select(wanted, adapter.NAME))
            except Exception as error:
                index.fault(error)
    try:
        units = adapter.provisions(document_id)
    except Exception as error:
        raise _ReadFault(adapter, document_id, error) from error
    return _select(units, wanted, None, adapter.NAME)[0] if units else []


_SPLIT_WORDS = 8  # a query of more words than this is never a short citation (a question is searched as words)
_NAME_PINPOINT_WORDS = 12  # `get` / `validate` of a long name with a pinpoint ("<long act title> article 60") may be this long


def _resolve_citation(query, names, scoped):
    """The units a query cites, or None. The query as typed if the registry resolves it to a provision; else, for a
    query of several words, an act and a provision named side by side ("mica art 59", "Article 59 MiCA", "FSMA 2000 s 21"):
    split at word boundaries, longest head first, act first then provision first. A split is taken only when the head
    resolves (as `get` resolves it, no looser) to a whole document, the tail, spelled as `get` spells it, selects
    units in it, and the document is inside the filters. A query that resolves to a whole document and has no such
    split is not a citation: the document is never answered in place of the provision the query names."""
    sources, jurisdictions = _narrowing(names, scoped)
    try:
        detected = registry.detect(query, sources, jurisdictions)
    except registry.AmbiguousReference:
        detected = None  # a name alone is a document, not a citation: the text legs search it. A name and a provision is below
    if detected is not None and detected[2] is not None:
        adapter, document_id, label = detected
        if not _in_scope(adapter, document_id, names, scoped):
            return None
        return _cited_units(adapter, document_id, label) or None
    fault = None
    for adapter, document_id, tail in _act_and_provision(query, lambda text: registry.detect(text, sources, jurisdictions)):
        if not _in_scope(adapter, document_id, names, scoped):
            continue
        try:
            units = _cited_units(adapter, document_id, _spell(adapter, tail))
        except _ReadFault as error:
            fault = fault or error
            continue
        if units:
            return units
    if fault is not None:
        raise fault
    return None


_PROVISION_MARKED = re.compile(r"\b(art(icle)?|section|reg(ulation)?|rule|sch(edule)?|para(graph)?|s|ss)\b\.?\s*\d|\d\s*(kap\b|§)|\d+(\.\d+)+|\d\s*:\s*\d", re.I)


def _resolve_embedded(query, names, scoped, within):
    """The units of a citation written inside a longer question ("is MiCA Article 143 in force and what does it say"),
    or None: the longest run of the question's words (up to `_SPLIT_WORDS`, with a number in it, never the whole question)
    that `_resolve_citation` reads as a citation. `within[query]` is set to the words read."""
    words = [w.strip("?!,;:()[]\"'\u201c\u201d") for w in query.split()]
    words = [w for w in words if w]
    for size in range(min(len(words) - 1, _SPLIT_WORDS), 1, -1):
        for start in range(len(words) - size + 1):
            window = " ".join(words[start:start + size])
            # the provision is at one end of the words: "MiCA Article 143" or "Article 143 of MiCA"
            if not _PROVISION_MARKED.search(window) or not (any(c.isdigit() for c in words[start + size - 1])
                                                              or _PROVISION_MARKED.match(window)):
                continue
            units = _resolve_citation(window, names, scoped)
            if units:
                within[query] = window
                return units
    return None


def _narrowing(names, scoped):
    """(sources, jurisdictions) the filters of a search leave a name to choose between; None where they do not narrow."""
    if scoped is None:
        return (set(names) if names else None), None
    sources = set(scoped["sources"])
    if scoped["documents"] is not None:
        sources &= {source for source, _id in scoped["documents"]}
    return sources, scoped["jurisdictions"]


def _act_and_provision(query, detect=registry.detect):
    """(adapter, document_id, tail) for each way `query` splits into an act and a provision named side by side, in the
    order tried: longest head first, act first then provision first. The head resolves (via `detect`) to a whole
    document; the tail is numbered."""
    words = query.split()
    if len(words) < 2 or len(words) > _NAME_PINPOINT_WORDS:
        return
    for size in range(len(words) - 1, 0, -1):
        for head, tail in ((words[:size], words[size:]), (words[len(words) - size:], words[:len(words) - size])):
            tail = " ".join(tail)
            if not any(c.isdigit() for c in tail):
                continue  # a provision is numbered
            resolved = detect(" ".join(head).strip(",;"))
            if resolved is None or resolved[2] is not None:
                continue
            yield resolved[0], resolved[1], tail.strip(",;")


def _cited(queries, names, scoped, resolve=None):
    """(hits, counted) when EVERY query resolves as a citation to a provision inside the filters, else None.

    A query that names a document only (no provision), a document outside the filters, one not cached, or a
    provision the document lacks is not a citation answer: the text legs then search it as words. Hits are in
    query order, each in document order, a provision named twice once; `counted` is as for `index.matched_counts`."""
    hits, seen, per_document = [], set(), {}
    for query in queries:
        units = (resolve or _resolve_citation)(query, names, scoped)
        if units is None:
            return None
        for unit in units:
            key = (unit["source"], unit["document_id"], unit["id"])
            if key in seen:
                continue
            seen.add(key)
            text = unit.get("text") or ""
            hit = {"source": unit["source"], "document_id": unit["document_id"], "id": unit["id"], "label": unit["label"],
                   "url": unit.get("url"), "text": text, "snippet": text}
            for name in _HIT_KEYS.get(unit["source"], ()):
                hit[name] = unit.get(name) if unit["source"] in _OPTIONAL_HIT_KEYS else unit[name]
            hit["_status"] = _known_status(unit)
            hit["heading"], hit["within"] = unit.get("_place") or (None, [])
            hits.append(hit)
            where = (unit["source"], unit["document_id"], schema.jurisdiction_for(unit),
                     str(unit["issuer"]).casefold() if unit.get("issuer") else None, schema.layer_for(unit))
            per_document[where] = per_document.get(where, 0) + 1
    return hits, [(*where, count) for where, count in per_document.items()]


def _search_auto(queries, source, scope, names, limit, scoped):
    """mode "auto": the first of seven legs that matches anything answers, and the answer says which.

    1. citation: every query resolves as a citation to a provision inside the filters; answered as `get` would, the
       provision and what sits beneath it, in document order (a citation outside the filters is not answered as one);
    2. phrase: the queries as exact phrases, ORed;
    3. all_words: only if nothing holds a phrase, each query of two or more words as all its words, in any order;
    4. prefix: only if nothing holds those, today's prefix behaviour, where a source in scope has it;
    5. embedded: a citation written inside a longer question, answered as that citation;
    6. corrected: a word held nowhere read as the nearest held word (`forgiving.plan`), all words required;
    7. any_words: a ranked match (bm25) on at least two of the rarer words, in the act the question names if it names one.
    Legs 5-7 are looser than the words asked for and never run for a short query written as a citation (`_citation_shaped`).

    result.answered_by names the leg (null when none matched); result.legs lists {name, ran, matched} for each, in
    that order, where matched is what the leg's own total says (0 for a leg that did not run); each hit carries
    match_kind, the leg that found it. total, capped and facets describe the answering leg's matches, whatever the
    legs before it did not find. Filters apply inside every leg."""
    legs, answer, answered_by, dropped, forgiven, faults = [], None, None, [], None, []
    usable, ignored = _split_queries(queries)  # the text legs run on these; a citation is answered whatever its words
    for leg in LEGS:
        if answered_by is not None or (not usable and leg != "citation"):
            legs.append({"name": leg, "ran": False, "matched": 0})
            continue
        cited, expr = None, None
        if leg == "citation":
            try:
                cited = _cited(queries, names, scoped)
            except registry.AmbiguousReference as error:
                return _ambiguous(error)  # a name several cached documents carry, and a provision: no leg may pick one
            except _ReadFault as fault:
                faults.append(fault)  # this leg cannot say; the text legs still can, and the answer says it is partial
                cited = None
            ran = cited is not None
            if not ran:
                legs.append({"name": leg, "ran": True, "matched": 0})
                continue
        elif leg == "embedded":
            within = {}
            try:
                cited = _cited(queries, names, scoped, lambda q, n, sc: _resolve_embedded(q, n, sc, within))
            except registry.AmbiguousReference as error:
                return _ambiguous(error)
            except _ReadFault as fault:
                faults.append(fault)
                cited = None
            ran = cited is not None
            if not ran:
                legs.append({"name": leg, "ran": False, "matched": 0})
                continue
        elif leg in ("corrected", "any_words"):
            if forgiven is None:
                forgiven = _forgive(usable, source, scope, names, scoped) or {}
            expr = forgiven.get("corrected" if leg == "corrected" else "loose")
            ran = expr is not None and not (leg == "any_words" and all(_citation_shaped(q) for q in usable))
        elif leg == "all_words":
            ran = _match_expr(usable, leg) is not None
            if ran:
                dropped = [w for q in usable for w in _all_words(q)[1]]
        elif leg == "prefix":
            ran = any(getattr(registry.ADAPTERS[name], "SEARCH_PREFIX", False) for name in scope)
        else:
            ran = True
        if not ran:
            legs.append({"name": leg, "ran": False, "matched": 0})
            continue
        envelope = None
        if leg == "any_words" and expr is not None and scoped is None:
            envelope = _search_named(usable, source, names, limit, leg)  # the act the question names, before every act
        if envelope is None:
            envelope = _search_dispatch(usable, source, scope, names, limit, scoped, "citation" if leg == "embedded" else leg, cited, expr)
        if not isinstance(envelope.get("result"), dict) or "total" not in envelope["result"]:
            return envelope  # a request that could not run (a bad query), as the default mode answers it
        matched = envelope["result"]["total"]
        legs.append({"name": leg, "ran": True, "matched": matched})
        answer = envelope
        if matched:
            answered_by = leg
            for hit in envelope["provisions"]:
                hit["match_kind"] = leg
    if answer is None:  # no leg could run: nothing but common words and no citation, or (cannot happen) none at all
        return _not_run(source, ignored) if ignored else response("error", source=source, error="search ran no leg")
    answer["result"]["answered_by"] = answered_by
    answer["result"]["legs"] = legs
    _note_faults(answer, faults)
    if forgiven:
        _note_forgiven(answer, forgiven, answered_by)
    confined = answer["result"].get("named_documents")
    if confined:  # the question names a cached document, so only it was read: say so, and how to read everything
        ids = ", ".join(repr(d["document_id"]) for d in confined)
        answer["hint"] = (f"the question names the cached document {ids}, so only that document was searched; take the name "
                          "out of the query to search every document. " + (answer.get("hint") or "")).strip()
    if answered_by == "embedded":
        answer["result"]["cited_within"] = [{"query": q, "read_as": w} for q, w in within.items()]
        answer["hint"] = answer.get("hint") or (
            f"the question holds the citation {next(iter(within.values()))!r}, so this answers that provision; the other words "
            "were not searched. Search them on their own for the rest")
    unplaced = [q for q in queries if answered_by != "citation" and _PINPOINT.search(q)]
    if answered_by != "citation":  # a query that is the name of one cached act: say which, since a text search ranks by words
        sources, jurisdictions = _narrowing(names, scoped)
        named = []
        for q in queries:
            try:
                found = registry.resolve_named(q, sources, jurisdictions)
            except registry.AmbiguousReference:
                continue
            if found is not None:
                named.append({"query": q, "source": found[0].NAME, "document_id": found[1]})
        if named:
            answer["result"]["names_document"] = named
            answer["hint"] = answer.get("hint") or (
                f"{named[0]['query']!r} names the cached document {named[0]['document_id']}: read it with get, "
                f"or search it alone with document={named[0]['document_id']!r}")
    if unplaced:  # a provision was cited but its act was not recognised: say so rather than let the text legs pass for a citation
        legs[0]["unplaced"] = unplaced
        answer["hint"] = answer.get("hint") or (
            f"{unplaced[0]!r} cites a provision but no cached act could be placed from the words before it, so this is a text "
            "search, not that provision. Name the act by its title, a common abbreviation (see sources) or its id, or use get")
    if answered_by == "citation":
        ignored, dropped = [], []  # every query was read as a citation: none was left out
    return _note_ignored(answer, ignored, dropped)


def _note_faults(answer, faults):
    """Report each document a leg could not read in result.skipped; an answer that found something is then `partial`,
    one that found nothing is an `error` (absence cannot be established), as for any corpus-wide read."""
    if not faults or not isinstance(answer.get("result"), dict):
        return
    skipped = answer["result"].setdefault("skipped", [])
    for fault in faults:
        entry = {"source": fault.source, "document_id": fault.document_id, "error": fault.cause}
        if entry not in skipped:
            skipped.append(entry)
    found = bool(answer.get("provisions")) or bool(answer["result"].get("total"))
    answer["status"] = _status(found, skipped)
    answer["error"] = answer.get("error") or _incomplete_error("search", found, skipped)


def _term_leg(answer, queries, source):
    """The term leg of mode "auto": a short single query read as a defined term, forgivingly (`define`: variant, short or
    long form, small typo). Found, it adds `result.definitions` (up to five: source, document_id, term, a 300-letter
    start of the text) and `result.matched` saying how the term was read, beside whatever the other legs found. A
    search that found nothing else is answered by it (`answered_by` "term", status ok, no hit invented). Not run
    when a filter narrowed the search (`define` takes its own)."""
    result = answer.get("result")
    if not isinstance(result, dict) or answer.get("status") not in ("ok", "partial", "not_found"):
        return answer
    usable, _ignored = _split_queries(queries)
    if len(usable) != 1 or len(usable[0].split()) > 4 or _citation_shaped(usable[0]):
        return answer
    looked = define(usable[0].strip().strip('"'), source=source)
    found = (looked.get("result") or {}).get("definitions")
    if looked.get("status") not in ("ok", "partial") or not found:
        return answer
    result["definitions"] = [{"source": d["source"], "document_id": d["document_id"], "term": d["term"],
                              "text": (d.get("text") or "")[:300]} for d in found[:5]]
    result["definitions_total"] = len(found)
    result["matched"] = looked["result"].get("matched", [])
    if answer["status"] == "not_found" and result.get("answered_by") is None:
        result.update({"answered_by": "term", "total": len(found), "reason": None})
        result["legs"] = [*result.get("legs", []), {"name": "term", "ran": True, "matched": len(found)}]
        answer["status"], answer["error"], answer["hint"] = "ok", None, looked.get("hint")
    return answer


_CITATION_SHAPED = re.compile(r"\b(art(icle)?|section|reg(ulation)?|rule|s)\b\.?\s*\d|\b\d+(\.\d+)+\w*\b|^\d{5}[A-Z]\d{4}\b", re.I)


def _citation_shaped(query):
    """True for a short query that is written as a citation (`Article 5`, `PRIN 2.1.1`, `32015L2366 Article 10`): a text
    match on its words would answer some other provision, so the looser legs leave it alone and the answer says
    what is wrong with the citation."""
    return bool(_CITATION_SHAPED.search(query)) and len(query.split()) <= _SPLIT_WORDS


def _named_documents(queries, names):
    """The cached documents a question names (an alias or exact title among its words, up to five in a row), in order,
    as [(source, document_id)]. A name several documents carry names none."""
    found, known = [], names_module.known_keys()
    for query in queries:
        words = [w.strip("?!,;:()[]\"'\u201c\u201d") for w in query.split()]
        for size in range(min(len(words), 5), 0, -1):
            for start in range(len(words) - size + 1):
                window = words[start:start + size]
                if instrument_aliases.fold(" ".join(window)) not in known:
                    continue
                try:
                    named = registry.resolve_named(" ".join(window), set(names) if names else None)
                except registry.AmbiguousReference:
                    continue
                if named is not None and (named[0].NAME, named[1]) not in found:
                    found.append((named[0].NAME, named[1]))
    return found


def _search_named(queries, source, names, limit, leg):
    """The ranked looser match inside the cached documents the question names, or None (none named, or nothing
    matched there): the question "DORA and NIS2 overlap on incident reporting" is read in DORA, not in every act.
    The answer carries result.scope (the documents), as `search(document=...)` does."""
    documents = _named_documents(queries, names)
    if not documents:
        return None
    scoped, refusal = _scope(names, source, [d for _s, d in documents], None, None, None)
    if refusal is not None:
        return None
    scope = scoped["sources"]
    expr = (_forgive(queries, source, scope, scope, scoped) or {}).get("loose")
    if expr is None:
        return None
    envelope = _search_dispatch(queries, source, scope, scope, limit, scoped, leg, None, expr)
    result = envelope.get("result")
    if not isinstance(result, dict) or not result.get("total"):
        return None
    result["named_documents"] = [{"source": s_, "document_id": d} for s_, d in documents]
    return envelope


def _on_connection(source, scope, names, scoped, read):
    """`read(connection, fts table)` on the connection a search over this scope reads: the index, else the JSON's
    in-memory table. None if the index could not answer and the JSON path was not asked."""
    if all(index.indexed(registry.ADAPTERS[name]) for name in scope):
        with index.LOCK:
            connection = index.ready(None if scoped is not None and len(scope) > 1 else set(scope))
            if connection is not None:
                try:
                    return read(connection, index.fts_table(names))
                except sqlite3.Error as error:
                    index.fault(error)
    with _INDEX_LOCK:
        wanted = _names(source)
        if scoped is not None:
            wanted = scoped["sources"] if len(scoped["sources"]) == 1 else None
        return read(_index(wanted)[0]["connection"], "units")


def _forgive(queries, source, scope, names, scoped):
    """`forgiving.plan` for these queries over the table a search of this scope reads (None if it cannot be read)."""
    try:
        return _on_connection(source, scope, names, scoped, lambda connection, table: forgiving.plan(connection, table, queries))
    except sqlite3.Error:
        return None


def _note_forgiven(answer, forgiven, answered_by):
    """What the looser legs found out, on the answer: result.unmatched_terms (words held nowhere), and, where a looser leg
    answered, result.corrections (a word read as a nearby word that is held) and result.matched_on (the words a ranked
    match is ranked on, with a hint saying it is looser than the search asked for)."""
    result = answer["result"]
    if forgiven["unmatched"]:
        result["unmatched_terms"] = forgiven["unmatched"]
    if forgiven["loose"] is None and len(forgiven["loose_terms"]) == 1:
        result["single_term"] = forgiven["loose_terms"][0]
    if answered_by == "corrected":
        result["corrections"] = forgiven["corrections"]
        words = ", ".join(f"{c['from']!r} as {c['to']!r}" for c in forgiven["corrections"])
        answer["hint"] = answer.get("hint") or f"no provision holds the words as typed; read {words}. Check the spelling if that is not what you meant"
    elif answered_by == "any_words":
        result["matched_on"] = forgiven["loose_terms"]
        result["weak_match"] = True
        if forgiven["corrections"]:
            result["corrections"] = forgiven["corrections"]
        answer["hint"] = answer.get("hint") or (
            "no provision holds all the words, so these are the best matches on some of them, ranked "
            f"({', '.join(forgiven['loose_terms'])}). Quote a phrase, name the act or add a filter to narrow")


def _search_indexed(connection, queries, source, scope, names, limit, scoped=None, leg=None, cited=None, expr=None):
    """The search answer from the index, or None if it holds no sound answer (the JSON is read).

    `leg` is None for the default mode; in mode "auto" it is "citation" (the hits are `cited`, already read),
    "phrase", "all_words", "corrected", "any_words" (none fills by prefix; the last two run `expr`, from `forgiving.plan`) or
    "prefix" (which is the default search itself)."""
    if index.unsound(connection, scope):
        return None
    fill = leg in (None, "prefix")
    prefixed = tuple(name for name in scope if getattr(registry.ADAPTERS[name], "SEARCH_PREFIX", False)) if _prefixed_sources() and fill else ()
    if leg == "citation":
        hits, counted = cited[0][:limit] if limit >= 0 else cited[0], cited[1]
    else:
        match_expr = expr if expr is not None else _match_expr(queries, leg)
        try:
            rows = index.search_rows(connection, match_expr, names, limit, scope=scoped)
        except sqlite3.OperationalError as error:
            if "locked" in str(error) or "no such" in str(error):
                raise
            # a query FTS5 cannot parse (a NUL character) is a bad request, not a crash
            return response("error", source=source, error=f"search could not run {queries!r}: {error}")

        # Same condition as _dutch_search: with any source that searches by prefix registered, every search
        # is de-duplicated by (source, document, id), whichever sources it covers.
        if _prefixed_sources():
            rows = _dutch_indexed(connection, queries, rows, limit, prefixed, names, scoped)
        hits = [
            {"source": r[0], "document_id": r[1], "id": r[2], "label": r[3], "url": r[4], "text": r[5], "snippet": r[6]}
            for r in rows
        ]
        for name, keys in _HIT_KEYS.items():
            wanted = [(h["source"], h["document_id"], h["id"]) for h in hits if h["source"] == name]
            extras = index.unit_extras(connection, wanted, keys, optional=name in _OPTIONAL_HIT_KEYS)
            for hit in hits:
                if hit["source"] == name:
                    hit.update(extras[(name, hit["document_id"], hit["id"])])
        placed = index.places(connection, [(h["source"], h["document_id"], h["id"]) for h in hits])
        for hit in hits:
            hit["heading"], hit["within"] = placed[(hit["source"], hit["document_id"], hit["id"])]
        statuses = index.unit_extras(connection, [(h["source"], h["document_id"], h["id"]) for h in hits],
                                     _STATUS_KEYS, present_only=True)
        for hit in hits:
            hit["_status"] = _known_status(statuses[(hit["source"], hit["document_id"], hit["id"])])
        words = [q for q in queries if re.fullmatch(r"\w+", q.strip())]
        counted = index.matched_counts(
            connection, match_expr, names, scoped, sorted({q.strip().casefold() for q in queries}) if fill else [], prefixed,
            " OR ".join(f'"{w.strip()}"*' for w in words) if fill else "")
    skipped = index.skipped(connection, scope, scope=scoped)
    documents, provisions = index.counts(connection, scope, scoped)
    return _answer(source, hits, documents, provisions, skipped, scoped, counted)


def _dutch_indexed(connection, queries, rows, limit, prefixed, names, scoped=None):
    """_dutch_search over the index: same order, same fill, same cut."""
    seen, out = set(), []

    def add(row):
        if tuple(row[:3]) not in seen:
            seen.add(tuple(row[:3]))
            out.append(tuple(row))

    wanted = sorted({q.strip().casefold() for q in queries})
    for row in index.defined_rows(connection, wanted, prefixed, scoped):
        add(row)
    for row in rows:
        add(row)
    words = [q for q in queries if re.fullmatch(r"\w+", q.strip())]
    # only a source that searches by prefix is filled by prefix: with none in scope there is nothing to add
    if words and prefixed and len(out) < limit:
        expr = " OR ".join(f'"{w.strip()}"*' for w in words)
        for row in index.search_rows(connection, expr, names, limit, only=prefixed, scope=scoped):
            add(row)
    return out[:limit]


def _skipped_in_scope(entry, scoped):
    if entry["document_id"] is None:
        return entry["source"] in scoped["sources"]
    issuer = index.document_issuer(registry.ADAPTERS[entry["source"]], entry["document_id"])
    return scoping.holds(scoped, entry["source"], entry["document_id"],
                         schema.jurisdiction_for({"source": entry["source"], "issuer": issuer}), issuer,
                         index._layer(entry["source"], entry["document_id"]), keep_unclassified=True)


def _search_locked(queries, source, limit, scoped=None, leg=None, cited=None, expr=None):
    """The JSON path: read every document into an in-memory index (kept while nothing changed). `leg` and `cited` as in `_search_indexed`."""
    names = _names(source)
    if scoped is not None:  # one source ranks against itself; several against everything, as the index does
        names = scoped["sources"] if len(scoped["sources"]) == 1 else None
    index, skipped = _index(names)
    connection = index["connection"]

    fill = leg in (None, "prefix")
    extra, extra_params = scoping.sql(scoped, _JSON_COLUMNS) if scoped is not None else ("", [])
    if leg == "citation":
        hits, counted = cited[0][:limit] if limit >= 0 else cited[0], cited[1]
    else:
        match_expr = expr if expr is not None else _match_expr(queries, leg)
        try:
            rows = connection.execute(
                "SELECT source, document_id, citation_id, label, url, "
                "snippet(units, 5, '', '', '...', 12), "
                "snippet(units, 5, '**', '**', '...', 12) "
                f"FROM units WHERE units MATCH ?{extra} ORDER BY rank{', rowid' if scoped is not None else ''} LIMIT ?",
                (match_expr, *extra_params, limit),
            ).fetchall()
        except sqlite3.Error as error:
            # a query FTS5 cannot parse (a NUL character) is a bad request, not a crash
            return response("error", source=source, error=f"search could not run {queries!r}: {error}")

        rows = _dutch_search(index, queries, rows, limit, scoped, fill)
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
            heading, within = index["placed"].get((hit["source"], hit["document_id"], hit["id"]), (None, []))
            hit["heading"], hit["within"] = heading, list(within)
        counted = _matched_counts_json(index, queries, match_expr, extra, extra_params, scoped, fill)
    documents, provisions = index["documents"], index["provisions"]
    if scoped is not None:  # counted and reported inside the scope, as the index path does
        skipped = [entry for entry in skipped if _skipped_in_scope(entry, scoped)]
        inside = [key for key, found in index["where"].items() if scoping.holds(scoped, *key, *found)]
        documents = len(inside)
        provisions = connection.execute(
            f"SELECT count(*) FROM units WHERE 1{extra}", extra_params).fetchone()[0]
    return _answer(source, hits, documents, provisions, skipped, scoped, counted)


def _matched_counts_json(memory, queries, match_expr, extra, extra_params, scoped, fill=True):
    """index.matched_counts for the JSON path: the same set (phrase matches, defining units, prefix matches), counted per document."""
    connection = memory["connection"]
    prefixed = sorted(_prefixed_sources()) if fill else []
    marks = ",".join("?" * len(prefixed))
    repeats = memory["repeats"]
    per_document = {(source, document_id): count for source, document_id, count in connection.execute(
        f"SELECT source, document_id, count(*) FROM units WHERE units MATCH ?{' AND rep = 0' if repeats else ''}{extra}"
        + (f" AND source NOT IN ({marks})" if prefixed else "") + " GROUP BY source, document_id",
        (match_expr, *extra_params, *prefixed)).fetchall()}
    for source, document_id, count in (connection.execute(  # a repeated id is listed once
            f"SELECT source, document_id, count(*) FROM (SELECT DISTINCT source, document_id, citation_id FROM units "
            f"WHERE units MATCH ? AND rep = 1{extra}" + (f" AND source NOT IN ({marks})" if prefixed else "")
            + ") GROUP BY source, document_id", (match_expr, *extra_params, *prefixed)) if repeats else ()):
        per_document[(source, document_id)] = per_document.get((source, document_id), 0) + count
    if prefixed:  # a few documents: the phrase matches, defining units and prefix matches, de-duplicated
        words = [q for q in queries if re.fullmatch(r"\w+", q.strip())]
        either = " OR ".join([match_expr, *(f'"{w.strip()}"*' for w in words)])  # phrase and prefix matches in one match
        keys = set(connection.execute(
            f"SELECT DISTINCT source, document_id, citation_id FROM units WHERE units MATCH ? AND source IN ({marks}){extra}",
            (either, *prefixed, *extra_params)).fetchall())
        for term in {q.strip().casefold() for q in queries}:
            for _position, row in memory["defined"].get(term, ()):
                if scoped is None or scoping.holds(scoped, row[0], row[1], *memory["where"][(row[0], row[1])]):
                    keys.add(tuple(row[:3]))
        for source, document_id, _id in keys:
            per_document[(source, document_id)] = per_document.get((source, document_id), 0) + 1
    return [(*key, *memory["where"][key], count) for key, count in per_document.items()]


@_never_raises
def catalogue(instrument=None, firm_type=None, topic=None):
    """What guidance is held: every cached guidance document with reference, title, issuer, about and tags, and the
    tag vocabulary. `instrument`, `firm_type` and `topic` narrow it as they narrow `search` (any id of a facet, all
    facets given); an unknown id is refused. Read from the cached documents, never fetches. An untagged document is
    listed (with empty tags) only when no filter is given."""
    from common import guidance_tags
    adapter = registry.ADAPTERS.get("guidance")
    wanted = {"instruments": scoping.as_list(instrument), "firm_types": scoping.as_list(firm_type), "topics": scoping.as_list(topic)}
    try:
        if any(v is not None for v in wanted.values()):
            ids = [d[1] for d in scoping.tagged_documents(adapter, wanted)]
        else:
            ids = list(adapter.documents())
    except ValueError as error:
        return response("error", source="guidance", error=str(error))
    listed = []
    for document_id in ids:
        meta = adapter.document(document_id)["document"]
        tags = meta.get("tags") or {}
        listed.append({"document_id": document_id, "reference": meta["reference"], "title": meta["title"],
                       "issuer": meta["issuer"], "doc_type": meta["doc_type"], "about": tags.get("about"),
                       "tags": {f: tags.get(f, []) for f in guidance_tags.FACETS},
                       **{k: v for k, v in _document_facts(adapter, document_id).items()
                          if k in ("published", "updated", "lifecycle_status", "legal_weight", "responses_close")}})
    result = {"total": len(listed), "documents": listed,
              "vocabulary": {f: ({k: v["name"] for k, v in vals.items()} if f == "instruments" else dict(vals))
                             for f, vals in guidance_tags.vocabulary().items()}}
    return response("ok" if listed else "not_found", source="guidance", result=result,
                    error=None if listed else "no cached guidance document carries these tags",
                    hint="filter search with the same instrument, firm_type or topic")


@_never_raises
@_note_former_id
def define(term, source=None, jurisdiction=None, document=None):
    """Glossary lookup: the exact term or any alias, and also its variants, short or long forms and small typos
    (gateway/terms.py), each reported in result.matched; an exact entry comes first.

    A source that has no glossary reports `unsupported`, not `error`: a capability it lacks, not a failure.
    """
    refusal = _bad_text("term", term, source)
    if refusal is not None:
        return refusal
    if source is not None:
        adapter = registry.adapter_for(source)
        if adapter is None:
            known = ", ".join(sorted(registry.ADAPTERS))
            return response("error", error=f"unknown source {source!r} (known: {known})")
        adapters = [adapter]
    else:
        adapters = list(registry.ADAPTERS.values())

    scoped = None
    if any(str(v).strip().casefold() == "all" for v in scoping.as_list(jurisdiction) or ()):
        jurisdiction = None
    if document is not None or jurisdiction is not None:
        scoped, refusal = _scope(_names(source), source, document, jurisdiction, None, None, reader="define")
        if refusal is not None:
            return refusal
        if scoped["documents"] is not None:
            scoped["documents"] = list(dict.fromkeys(
                (name, _definition_document(registry.ADAPTERS[name], doc)) for name, doc in scoped["documents"]))
            scoped["report"]["documents"] = list(dict.fromkeys(doc for _, doc in scoped["documents"]))
        adapters = [a for a in adapters if a.NAME in scoped["sources"]]

    usable = [a for a in adapters if "define" in a.CAPABILITIES]
    if not usable:
        return response("unsupported", source=source, result={"reason": "no_glossary"},
                        hint="no source in scope holds definitions; drop source or jurisdiction to look in every source that does")

    wanted = term.lower()
    found, skipped, why, held, matched, candidates = None, None, None, None, [], None
    if all(index.indexed(a) for a in usable):
        with index.LOCK:
            connection = index.ready({a.NAME for a in usable})
            if connection is not None:
                try:
                    names = tuple(a.NAME for a in usable)
                    found = [{"source": r[0], "document_id": r[1], **json.loads(r[2])}
                             for r in index.definition_rows(connection, wanted, names, scope=scoped)]
                    skipped = index.skipped(connection, names, definitions=True, scope=scoped)
                    if not found or len(usable) > 1:  # read it too as a variant, short or long form (a typo only if nothing is exact)
                        held = index.definition_terms(connection, names, scoped)
                        found, matched, candidates = _forgiven_terms(
                            term, held, found, lambda key: [{"source": r[0], "document_id": r[1], **json.loads(r[2])}
                                                     for r in index.definition_rows(connection, key, names, scope=scoped)])
                except sqlite3.Error as error:
                    found, why = None, index.fault(error)
            else:
                why = index.reason()
    if found is None:
        found, skipped = _definitions_from_json(usable, {wanted}, scoped)
        if not found or len(usable) > 1:
            every, _ = _definitions_from_json(usable, None, scoped)
            held = [e["term"].lower() for e in every] + [a.lower() for e in every for a in e.get("aliases", [])]
            found, matched, candidates = _forgiven_terms(
                term, held, found, lambda key: [e for e in every if key == e["term"].lower() or key in [a.lower() for a in e.get("aliases", [])]])
    canonical = {}

    def canonical_id(entry):
        key = (entry["source"], entry["document_id"])
        if key not in canonical:
            canonical[key] = _definition_document(registry.ADAPTERS[key[0]], key[1])
        return canonical[key]
    found = [entry for entry in found if entry["document_id"] == canonical_id(entry)]

    # An entry that only points elsewhere ("has the meaning given by section 766C": `kind` "signpost", set by
    # sources/au) goes after the real definitions; every other entry keeps its order (the sort is stable).
    found.sort(key=lambda entry: entry.get("kind") == "signpost")
    result = {"definitions": found, "skipped": skipped}
    if scoped is not None:
        result["scope"] = scoped["report"]
    status, hint = _status(bool(found), skipped), None
    if matched:  # the answer came through a variant, a short or long form or a typo: never a silent substitution
        result["matched"] = matched
        hint = "; ".join(f"{m['asked']!r} answered by {m['term']!r} ({m['reason']}: {m['detail']})" for m in matched[:3])
    elif candidates:
        status, result["candidates"], result["reason"] = "ambiguous", candidates, "ambiguous_term"
        hint = "several terms are plausible; repeat define with the exact term of one: " + ", ".join(repr(c["term"]) for c in candidates[:5])
    elif not found and not skipped:
        result["reason"] = "no_term_match"
        near = terms_module.nearest(term, held or [])
        result["nearest"] = near
        hint = (f"no defined term is {term!r} or a variant, short or long form or small typo of it"
                + (f"; nearest held terms: {', '.join(repr(n) for n in near)}; call define with one of them" if near else
                   "; no held term is close. search the words with mode='auto' to find provisions that use them"))
    return _note_fallback(
        response(
            status,
            source=source,
            result=result,
            error=_incomplete_error("definition lookup", bool(found), skipped),
            hint=hint,
        ),
        why,
    )


def _forgiven_terms(term, held, have, lookup):
    """(entries, matched, candidates): the entries `have` (held under the exact term) plus those `terms.match` reads the
    term as, in other sources or under other forms. Exact entries come first.

    `lookup(key)` is the entries held under one key. With no exact entry, more than one distinct term (short and long
    forms read as one) gives no entries and the candidates, one per term; a single term gives its entries and
    `matched`, a {asked, term, reason, detail} for each key found. With an exact entry a typo is never read, and an
    entry already held is not added twice."""
    hits = terms_module.match(term, held)
    if have:
        hits = [h for h in hits if h[1] != "typo" and h[0] != term.lower()]
    if not hits:
        return have, [], None
    distinct = {abbreviations.canonical(key) for key, _r, _d in hits}
    entries = {key: lookup(key) for key, _r, _d in hits}
    if len(distinct) > 1 and not have:
        picked = [(key, entry) for key, rows in entries.items() for entry in rows[:1]]
        return [], [], [{"term": entry["term"], "source": entry["source"], "document_id": entry["document_id"],
                         "reason": next(r for k, r, _d in hits if k == key)} for key, entry in picked]
    seen = {(e["source"], e["document_id"], e["term"]) for e in have}
    new = [e for rows in entries.values() for e in rows if (e["source"], e["document_id"], e["term"]) not in seen]
    return (have + new,
            [{"asked": term, "term": key, "reason": reason, "detail": detail} for key, reason, detail in hits if entries[key]],
            None)


def _definition_document(adapter, document_id):
    hook = getattr(adapter, "definition_document_id", None)
    return hook(document_id) if hook else document_id


def _definitions_from_json(usable, wanted, scoped=None):
    """Every definition entry of the usable adapters whose term or alias is in `wanted` (all of them if None)."""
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
            if scoped is not None and not _in_scope(adapter, document_id, None, scoped):
                continue
            try:
                entries = adapter.definitions(document_id)
            except Exception as error:
                skipped.append({"source": adapter.NAME, "document_id": document_id,
                                "error": f"{type(error).__name__}: {error}"})
                continue
            for entry in entries:
                aliases = [a.lower() for a in entry.get("aliases", [])]
                if wanted is None or entry["term"].lower() in wanted or wanted.intersection(aliases):
                    found.append({"source": adapter.NAME, "document_id": document_id, **entry})
    return found, skipped


@_never_raises
@_note_former_id
@_warn_fca_suffix
@_carry_licence
def validate(citation, quote=None, source=None, provision=None, jurisdiction=None):
    """Does this citation exist, and is this quote genuine?

    Three outcomes must stay distinct:
      exists False        -- checked, genuinely absent
      quote_found False   -- exists, but the quote isn't in it
      status "error"      -- COULD NOT CHECK

    The third is not the first. Reporting exists:False for a read failure
    is the bug sources/fca/lookup.py was corrected for; the same mistake
    one layer up would be just as misleading.

    A citation by a name several cached documents carry ("Data Protection Act 2018") is `ambiguous`: a quote is
    never reported found or not found in a document the caller did not choose. `source` or `jurisdiction` choose.
    """
    refusal = _bad_text("citation", citation, source) or (None if quote is None else _bad_text("quote", quote, source))
    if refusal is not None:
        return refusal
    if quote is not None and not quote.strip():
        return response("error", source=source, error="quote must contain non-whitespace text")
    jurisdictions, refusal = _jurisdictions(jurisdiction, source)
    if refusal is not None:
        return refusal
    target = _target(citation, source, provision, jurisdictions)  # a name several cached documents carry is `ambiguous`, never checked
    if isinstance(target, dict):
        return target
    adapter, document_id, provision_label, provision = target

    with index.LOCK:
        view, why = _view(adapter, document_id)
        if view is not None:
            try:
                wanted = provision if provision is not None else provision_label
                selected = view.select(wanted, adapter.NAME)
                return _validate_envelope(
                    adapter, document_id, wanted, len(selected), quote,
                    find=lambda text: _find_quote(view, selected, text),
                    load=lambda: view.load(selected),
                    first=lambda: view.load(selected[:1]),
                )
            except Exception as error:
                why = index.fault(error)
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
            hint=f"call ingest with ref={_ingest_ref(adapter, citation)!r}" + _uncached_note(adapter, document_id),
        )

    units, wanted = _select(units, provision_label, provision, adapter.NAME)
    return _note_fallback(
        _validate_envelope(
            adapter, document_id, wanted, len(units), quote,
            find=lambda text: next((u for u in units if text in " ".join(u["text"].split())), None),
            load=lambda: units,
            first=lambda: units[:1],
        ),
        why,
    )


def _find_quote(view, selected, text):
    """The first selected unit (in order) whose text, whitespace-normalised, contains `text`."""
    for position, body in view.texts(selected):
        if text in " ".join(body.split()):
            return view.load([position])[0]
    return None


def _validate_envelope(adapter, document_id, wanted, count, quote, find, load, first):
    # An FCA citation resolves to one provision on its own; an EU/UK
    # reference names a whole document unless the caller adds
    # provision=. Without this distinction a quote was checked against
    # every provision in the document, so text lifted from Article 90
    # would "verify" a citation to Article 3 — precisely the
    # hallucination this verb exists to catch. The check still runs, but
    # the caller is told which question was actually answered.
    scope = "provision" if wanted is not None else "document"

    if not count:
        return response(
            "not_found",
            source=adapter.NAME,
            result={"exists": False, "quote_found": None, "scope": scope},
            error=f"no provision {wanted!r} in {document_id!r}" if wanted is not None else f"{document_id!r} holds no provisions",
            hint=getattr(adapter, "not_found_hint", lambda *_: None)(document_id, wanted) if wanted is not None else None,
        )

    quote_found, match = None, None
    if quote is not None:
        match = find(" ".join(quote.split()))
        quote_found = match is not None

    result = {"exists": True, "quote_found": quote_found, "scope": scope}
    # An adapter may say whether what exists is law in force (a repealed article still "exists" as a stub).
    describe = getattr(adapter, "describe_units", None)
    if describe is not None:
        result.update(describe(document_id, [match] if quote_found else load()))
    return response(
        "ok",
        source=adapter.NAME,
        provisions=[match] if quote_found else first(),
        result=result,
    )


# Underlying entry points return different status vocabularies. "gate_failed" (uk, ie, ca, nl, se, au: the
# parse failed its check, was not served, and the problems travel in `error`) is an error. "incomplete" is
# what the guidance sources (eba, esma, fca_guidance, jmlsg) return for the same thing; it is also an error,
# and `ingest` below turns it into "error" for the guidance adapter.
_INGEST_STATUS = {
    "ok": "ok",
    "gate_failed": "error",
    "incomplete": "error",
    "blocked": "blocked",
    "not_found": "not_found",
}


@_never_raises(freeze_names=False)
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
    refreshed = index.refresh({adapter.NAME})  # the next read sees what was just written
    if not refreshed:
        result = {**result, "index": refreshed.message(), "warnings": [*result.get("warnings", []), f"the index was not updated ({refreshed.message()}): the document is written; the next read retries"]}

    status = _INGEST_STATUS.get(result.get("status"), "error")
    return response(
        status,
        source=adapter.NAME,
        result=result,
        error=result.get("error"),
    )
