"""The `document`, `jurisdiction`, `issuer` and `layer` arguments of `search`: what they mean and how a row is tested against them.

Pure: it knows names and the registry, never a document's text. verbs.search resolves `document` references
(it needs the adapters' `resolve`) and hands the result here.

A scope is a dict with `documents` ([(source, document_id)]), `jurisdictions` (full names) and `issuers`
(lower case) and `layers`, each None when that argument was not given, plus `sources` (the sources it can reach) and
`report` (what the envelope shows as result.scope). The four combine by intersection, with `source` too.
"""

from gateway import registry, schema

CODES = ("eu", "uk", "se", "nl", "ie", "ca", "au")  # short codes for the names schema.JURISDICTIONS stamps
ISSUERS = tuple(schema.GUIDANCE_JURISDICTIONS)
LAYERS = schema.LAYERS


def as_list(value):
    """One value or a list of them as a list; None stays None."""
    if value is None:
        return None
    return [value] if isinstance(value, str) else list(value)


def known_jurisdictions():
    return sorted({schema.JURISDICTIONS[code] for code in CODES} | set(schema.GUIDANCE_JURISDICTIONS.values()))


def jurisdictions(values):
    """Full names for names or short codes (any case). Raises ValueError, listing the known ones, for an unknown value."""
    if values is None:
        return None
    by_name = {name.casefold(): name for name in known_jurisdictions()}
    by_name.update({code: schema.JURISDICTIONS[code] for code in CODES})
    out = []
    for value in values:
        found = by_name.get(str(value).strip().casefold())
        if found is None:
            raise ValueError(f"unknown jurisdiction {value!r} (known: {', '.join(known_jurisdictions())}; "
                             f"codes: {', '.join(CODES)})")
        if found not in out:
            out.append(found)
    return out


def issuers(values):
    if values is None:
        return None
    out = []
    for value in values:
        key = str(value).strip().casefold()
        if key not in ISSUERS:
            raise ValueError(f"unknown issuer {value!r} (known: {', '.join(ISSUERS)})")
        if key not in out:
            out.append(key)
    return out


def layers(values):
    if values is None:
        return None
    out = []
    for value in values:
        key = str(value).strip().casefold()
        if key not in LAYERS:
            raise ValueError(f"unknown layer {value!r} (known: {', '.join(LAYERS)})")
        if key not in out:
            out.append(key)
    return out


def tagged_documents(adapter, wanted):
    """[("guidance", document_id)] of the cached guidance documents that carry any wanted id of every facet given.
    `wanted` is {facet: [ids] or None}. Raises ValueError for an id outside the vocabulary."""
    from common import guidance_tags
    vocab = guidance_tags.vocabulary()
    for facet, values in wanted.items():
        for value in values or ():
            if value not in vocab[facet]:
                raise ValueError(f"unknown {facet} tag {value!r} (known: {', '.join(vocab[facet])})")
    if adapter is None or not hasattr(adapter, "tags_of"):
        return []
    found = []
    for document_id in adapter.documents():
        have = adapter.tags_of(document_id) or {}
        if all(v is None or set(v) & set(have.get(facet, ())) for facet, v in wanted.items()):
            found.append(("guidance", document_id))
    return found


def combine(names, documents, wanted_jurisdictions, wanted_issuers, issuer_of, wanted_layers=None):
    """The scope dict. `names` is the `source` argument as a tuple (or None), `documents` [(source, id)] or None,
    `issuer_of(document_id)` the publisher of a guidance document."""
    sources = [s for s in (names or tuple(registry.ADAPTERS)) if s in registry.ADAPTERS]
    if documents is not None:
        sources = [s for s in sources if any(s == d[0] for d in documents)]
    if wanted_issuers is not None:
        sources = [s for s in sources if s == "guidance"]
    if wanted_layers is not None:
        sources = [s for s in sources if set(registry.layers_of(s)) & set(wanted_layers)]
    issuers_in = []
    if "guidance" in sources:
        issuers_in = [i for i in ISSUERS if wanted_issuers is None or i in wanted_issuers]
        named = [issuer_of(d[1]) for d in (documents or ()) if d[0] == "guidance"]
        if named:
            issuers_in = [i for i in issuers_in if i in named]
        if wanted_jurisdictions is not None:
            issuers_in = [i for i in issuers_in if schema.GUIDANCE_JURISDICTIONS[i] in wanted_jurisdictions]
        if not issuers_in:
            sources.remove("guidance")
    if wanted_jurisdictions is not None:
        sources = [s for s in sources if s == "guidance" or schema.JURISDICTIONS.get(s) in wanted_jurisdictions]
    reached = []
    for source in sources:
        for name in ([schema.GUIDANCE_JURISDICTIONS[i] for i in issuers_in] if source == "guidance"
                     else [schema.JURISDICTIONS.get(source)]):
            if name is not None and name not in reached:
                reached.append(name)
    return {
        "documents": documents, "jurisdictions": wanted_jurisdictions, "issuers": wanted_issuers, "layers": wanted_layers,
        "sources": tuple(sources),
        "report": {"sources": sources, "jurisdictions": reached, "issuers": issuers_in,
                   "documents": None if documents is None else list(dict.fromkeys(d[1] for d in documents)),
                   **({} if wanted_layers is None else {"layers": wanted_layers})},
    }


def sql(scope, columns, keep_unclassified=False):
    """(" AND ...", params) keeping a row inside `scope`; `columns` names (source, document_id, jurisdiction, issuer, layer)."""
    source, document_id, jurisdiction, issuer, layer = columns
    parts = [f"{source} IN ({','.join('?' * len(scope['sources']))})"]
    params = list(scope["sources"])
    if scope["documents"] is not None:
        parts.append("(" + " OR ".join(f"({source} = ? AND {document_id} = ?)" for _ in scope["documents"]) + ")")
        params += [x for d in scope["documents"] for x in d]
    for column, values in ((jurisdiction, scope["jurisdictions"]), (issuer, scope["issuers"]), (layer, scope["layers"])):
        if values is not None:
            marks = ','.join('?' * len(values))
            # `keep_unclassified`: a document whose layer is unknown stays in view (a skipped-document list must show it)
            parts.append(f"({column} IN ({marks}) OR {column} IS NULL)" if keep_unclassified and column == layer
                         else f"{column} IN ({marks})")
            params += values
    return "".join(f" AND {p}" for p in parts), params


def holds(scope, source, document_id, jurisdiction, issuer, layer, keep_unclassified=False):
    """The same test as `sql`, for a row already in hand."""
    return (source in scope["sources"]
            and (scope["documents"] is None or (source, document_id) in scope["documents"])
            and (scope["jurisdictions"] is None or jurisdiction in scope["jurisdictions"])
            and (scope["issuers"] is None or issuer in scope["issuers"])
            and (scope["layers"] is None or layer in scope["layers"] or (keep_unclassified and layer is None)))
