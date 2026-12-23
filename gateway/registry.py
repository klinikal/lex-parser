"""Which sources exist and which one a reference belongs to.

A hand-written three-entry dict, on purpose. There is no plugin
protocol, no entry-point discovery, no dynamic import — see
docs/specs/prd-v2-gateway.md section 6. An abstraction designed from one
hypothetical fourth source would be wrong; source #4 gets to define it.

Guidance precedes fca: "FCG 3.2.1" fits both shapes and only guidance serves it.

Detection asks each adapter in registry order and takes the first that
claims the reference. Verified 2026-09-08 that the three reference
shapes are mutually exclusive, so order changes no answer today — it is
fixed anyway so behaviour stays deterministic if a future source
overlaps.

Sweden (added 2026-09-18) is the fourth, and the one place that
non-overlap stopped being obvious: Swedish instruments are numbered
`year:number` ("2017:630", "FFFS 2017:2"), which no EU, UK or FCA
reference shape contains — EU uses a slash or a bare CELEX, UK uses
`type/year/number`, FCA uses dots. That is asserted in
tests/test_lex_registry.py in both directions, not assumed.
"""

from gateway import names, schema
from gateway.adapters import au, ca, eu, fca, guidance, ie, nl, se, uk

ADAPTERS = {
    "eu": eu, "uk": uk, "guidance": guidance, "fca": fca, "se": se,
    "ca": ca, "au": au, "ie": ie, "nl": nl,
}


def adapter_for(source):
    return ADAPTERS.get(source)


def resolve_in(adapter, ref):
    """`adapter.resolve(ref)`, then (only if that declines) its case-insensitive short-name form,
    then its `resolve_explicit` (a wider form only an explicit source may use)."""
    resolved = adapter.resolve(ref)
    for name in ("resolve_loose", "resolve_explicit"):
        if resolved is not None:
            break
        hook = getattr(adapter, name, None)
        resolved = hook(ref) if hook else None
    return resolved


class AmbiguousReference(Exception):
    """`reference` is a name (an abbreviation or a title) carried by more than one cached document, and nothing the
    caller gave (`source`, `jurisdiction`) leaves exactly one. `candidates` lists them, as `names.candidate` shapes them."""

    def __init__(self, reference, candidates):
        super().__init__(f"{reference!r} names {len(candidates)} cached documents")
        self.reference, self.candidates = reference, candidates


def resolve_named(ref, sources=None, jurisdictions=None):
    """(adapter, document_id, None) when `ref` is a name that settles on one cached document, else None.

    A name is an alias from common/instrument_aliases.json or an exact title (see gateway/names.py). `sources` and
    `jurisdictions` (full names) narrow the holders. Several left raises AmbiguousReference: a name carried by more than
    one cached document is never answered with one of them. One left is taken when the alias file names it, or when
    narrowing removed the others; a lone title-holder is left to the adapters, which have always resolved it.
    Nothing left (or no holder at all) is None, so a name that does not resolve fails as it did."""
    held = names.named(ref)
    keep = [h for h in held if (sources is None or h[0] in sources)
            and (jurisdictions is None or schema.JURISDICTIONS.get(h[0]) in jurisdictions)]
    if len(keep) > 1:
        raise AmbiguousReference(ref, [names.candidate(source, document_id) for source, document_id, _ in keep])
    if len(keep) == 1 and (keep[0][2] or len(held) > 1):
        return ADAPTERS[keep[0][0]], keep[0][1], None
    return None


def detect(ref, sources=None, jurisdictions=None):
    """(adapter, document_id, provision_label) for `ref`, or None.

    A name several cached documents carry raises AmbiguousReference (see resolve_named); `sources` and
    `jurisdictions` narrow that choice. Never raises otherwise: every adapter's resolve() swallows its own
    UnresolvableReference/UnparsableCitation and returns None instead.
    """
    if not ref or not ref.strip():
        return None
    named = resolve_named(ref, sources, jurisdictions)
    if named is not None:
        return named
    for name, adapter in ADAPTERS.items():
        if sources is not None and name not in sources:
            continue
        resolved = adapter.resolve(ref)
        if resolved is not None:
            document_id, provision_label = resolved
            return adapter, document_id, provision_label
    # Nothing claimed it as typed: a short name in another case. Taken only if exactly one adapter
    # finds exactly one cached id, so it never overrides a reference that resolves today.
    found = [(a, r) for n, a in ADAPTERS.items() if (sources is None or n in sources)
             and hasattr(a, "resolve_loose") and (r := a.resolve_loose(ref)) is not None]
    if len(found) == 1:
        return found[0][0], *found[0][1]
    return None


def check_layers(adapters=None):
    """Raise ValueError unless every adapter declares LAYERS (non-empty, within schema.LAYERS) and, when it declares
    more than one, a `layer_of` hook to tell them apart. Run when this module loads, so a bad adapter fails at once."""
    for name, adapter in (ADAPTERS if adapters is None else adapters).items():
        layers = getattr(adapter, "LAYERS", None)
        if not layers or not set(layers) <= set(schema.LAYERS):
            raise ValueError(f"adapter {name!r} must declare LAYERS, a non-empty subset of {schema.LAYERS}; got {layers!r}")
        if len(layers) > 1 and not callable(getattr(adapter, "layer_of", None)):
            raise ValueError(f"adapter {name!r} declares layers {layers} and needs a layer_of(document_id) hook")


def layer_of(source, document_id=None):
    """The layer (`legislation`, `rules` or `guidance`) of one document: the adapter's `layer_of`, else the one layer
    it declares in LAYERS. None for an unknown source."""
    adapter = ADAPTERS.get(source)
    if adapter is None:
        return None
    hook = getattr(adapter, "layer_of", None)
    return hook(document_id) if hook is not None and document_id is not None else adapter.LAYERS[0]


def layers_of(source):
    """Every layer a source can hold."""
    return tuple(ADAPTERS[source].LAYERS)


def capabilities():
    """source -> sorted verb list, for list_sources()."""
    return {name: sorted(adapter.CAPABILITIES) for name, adapter in ADAPTERS.items()}


check_layers()
