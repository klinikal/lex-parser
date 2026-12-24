"""Cached guidance documents (EBA, ESMA, FCA, JMLSG) served as paragraph, point and table-row provisions."""

import json
import re

from common.paths import OUTPUT_DIR
from gateway.xref import references
from gateway.schema import place, provision

NAME = 'guidance'
LAYERS = ("guidance",)  # what every document of this source is (gateway/README.md, "Layers")
CAPABILITIES = frozenset({'get', 'search', 'validate', 'ingest'})
GUIDANCE_DIR = OUTPUT_DIR / 'guidance'


# One entry per publisher: its output directory name and the module that
# registers its documents. A new publisher is one line here plus its own
# sources/<publisher>/ package (registry, scheme, fetch, ingest); nothing else
# in this adapter changes. Imported lazily so unrelated sources load without
# importing a publisher's parser dependencies.
PUBLISHERS = {
    'eba': ('sources.eba.documents', 'sources.eba.ingest'),
    'esma': ('sources.esma.documents', 'sources.esma.ingest'),
    'fca': ('sources.fca_guidance.documents', 'sources.fca_guidance.ingest'),
    'jmlsg': ('sources.jmlsg.documents', 'sources.jmlsg.ingest'),
}


def _module(name):
    from importlib import import_module
    return import_module(name)


def _paths():
    # Only registered documents can resolve through get(); do not make other
    # files on disk visible to search.
    paths = {}
    for issuer, (documents_module, _) in PUBLISHERS.items():
        directory = GUIDANCE_DIR / issuer
        for slug in _module(documents_module).DOCUMENTS:
            if (directory / f'{slug}.json').is_file():
                paths[slug] = directory / f'{slug}.json'
    return paths


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(_paths().values())


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return _paths()


def shared_files():
    """A document's units depend on other cached guidance (the amending document's targets), so any change re-reads all."""
    return sorted(_paths().values())


def documents():
    return sorted(_paths())


EMPTY_TAGS = {'instruments': [], 'firm_types': [], 'topics': []}


def tags_of(document_id):
    """The `document.tags` block of a cached document (empty lists when untagged), None if it is not cached."""
    path = _paths().get(document_id)
    if path is None:
        return None
    key = (path, path.stat().st_mtime_ns)
    if key not in _TAGS:
        _TAGS[key] = json.loads(path.read_text(encoding='utf-8'))['document'].get('tags') or EMPTY_TAGS
    return _TAGS[key]


_TAGS = {}  # (path, mtime) -> tags: a search counts them for every matched document, so the JSON is read once


def facts(document_id):
    """The document facts the index keeps (gateway/README.md, "Document facts"): only what the parsed header
    states; a key the document does not carry is absent, never guessed."""
    path = _paths().get(document_id)
    if path is None:
        return {}
    header = json.loads(path.read_text(encoding="utf-8"))["document"]
    life = header.get("lifecycle") or {}
    found = {"title": header.get("title"), "reference": header.get("reference"), "issuer": header.get("issuer"),
             "doc_type": header.get("doc_type"), "legal_weight": header.get("legal_weight"),
             "lifecycle_status": life.get("status"), "status_as_of": life.get("status_as_of"),
             "published": life.get("published"), "published_precision": life.get("published_precision"),
             "published_basis": life.get("published_basis"),
             "updated": life.get("updated"), "updated_precision": life.get("updated_precision"),
             "updated_basis": life.get("updated_basis"),
             "applies_from": life.get("applies_from"), "responses_close": life.get("responses_close")}
    return {k: v for k, v in found.items() if v not in (None, "")}


def issuer_of(document_id):
    """The publisher (`eba`, `esma`, `fca`, `jmlsg`) of a cached document: the folder its file is in."""
    path = _paths().get(document_id)
    return path.parent.name if path is not None else None


def _publisher(ref):
    """(issuer, document) for the first publisher whose registry resolves `ref`."""
    for issuer, (documents_module, _) in PUBLISHERS.items():
        module = _module(documents_module)
        try:
            return issuer, module.resolve(ref)
        except module.UnresolvableReference:
            continue
    return None


def former_id_note(ref):
    """A sentence naming the document when `ref` cites it by an id it no longer has, else None."""
    for documents_module, _ in PUBLISHERS.values():
        note = getattr(_module(documents_module), 'former_id_note', None)
        if note and (text := note(ref)):
            return text
    return None


def _first(name, ref):
    for documents_module, _ in PUBLISHERS.values():
        fn = getattr(_module(documents_module), name, None)
        if fn and (found := fn(ref)):
            return found
    return None


def unheld_note(ref):
    """The hint for a citation of a known paper number that is not held (FG17/6), else None."""
    return _first('unheld_note', ref)


def current_ref(ref):
    """`ref` with a former document id swapped for the current one, so an ingest hint never repeats the old id."""
    for documents_module, _ in PUBLISHERS.values():
        fn = getattr(_module(documents_module), 'current_ref', None)
        if fn and (new := fn(ref)) != ref:
            return new
    return ref


def _restart_nouns():
    """The headings under which numbering restarts ("Annex"), as the registered
    schemes declare them, so the citation form follows the scheme."""
    nouns = set()
    for documents_module, _ in PUBLISHERS.values():
        nouns |= {r.noun for d in _module(documents_module).DOCUMENTS.values()
                  for r in d.scheme.headings if r.restart and r.noun}
    return sorted(nouns)


def resolve(ref):
    """"EBA/GL/2022/15, paragraph 14(a)"; for numbering that restarts under a heading such
    as an Annex, "EBA/GL/2021/05, Annex I, paragraph 4(a)(ii)"; "ESMA35-43-3448, paragraph 59
    bullet 2"; a table row, "ESMA35-43-3448, section 2.3, row 1". The label returned is the
    served label's own spelling, which is what selection compares. The restart noun comes from
    the schemes; its number is any alphanumeric token: an unknown one is not_found."""
    ref = re.sub(r'\s+', ' ', ref)  # any Unicode whitespace (no-break space included) is a plain space
    nouns = '|'.join(re.escape(n) for n in _restart_nouns()) or r'(?!)'
    prefix = rf'(?:(?P<noun>{nouns})(?:\s+(?P<num>[A-Za-z0-9]+))?\s*,\s*)?'
    plain = rf'(?:(?:{nouns})(?:\s+[A-Za-z0-9]+)?\s*,\s*)?'  # no groups: re.split would return them
    parts = re.split(rf'\s*,\s*(?={plain}(?:paragraph|section)\s+)', ref, maxsplit=1, flags=re.I | re.ASCII)
    found = _publisher(parts[0])
    if found is None:
        # "FCG 3.2.1": a document that cites its paragraphs in its own noun (not "paragraph")
        # is also addressed by that label, which is how the Financial Crime Guide is cited.
        # and "FG24/6 10.7" (any document and a bare number) is that document's paragraph 10.7.
        bare = re.fullmatch(r'(\S+)\s+(\d[\w.()-]*)', ref.strip())
        found = _publisher(bare[1]) if bare else None
        if found is None or found[1].scheme.noun is None:
            return None
        return resolve(f'{bare[1]}, paragraph {bare[2]}')
    slug = found[1].slug
    if len(parts) == 1:
        return slug, None
    label = parts[1].strip()
    m = re.fullmatch(rf'{prefix}paragraph\s+(?P<n>\d+(?:[A-Z](?=\.))?(?:\.-?\d+)*[A-C]?)(?P<pts>(?:\([a-zivx]+\)|\s+bullet\s+\d+)*)', label, re.I | re.ASCII)
    if m:
        noun = next(n for n in _restart_nouns() if n.lower() == m['noun'].lower()) if m['noun'] else None
        # a document cites its paragraphs in its own noun: "paragraph 8.12", but "FCG 3.2.1" for the
        # Financial Crime Guide. The served label is what selection compares, so return that spelling.
        cited = found[1].scheme.noun
        return slug, (f"{noun} {m['num'].upper()}, " if noun and m['num'] else f"{noun}, " if noun else '') + f"{cited} {m['n']}{m['pts'].lower()}"
    row = re.fullmatch(r'section\s+([\d.]+),\s+row\s+(\d+)', label, re.I | re.ASCII)
    return (slug, f'section {row[1]}, row {row[2]}') if row else None


def licence_notice(issuer):
    """What a publisher's licence requires to travel with every answer that serves its text, or None.
    ESMA's disclaimer, as its source module holds it; the other publishers' terms attach no such text
    (EBA asks for acknowledgement only; FCA and JMLSG bar redistribution, which no sentence can cure)."""
    return _module(PUBLISHERS[issuer][0]).LICENCE.get('disclaimer') if issuer in PUBLISHERS else None


def document(document_id):
    path = _paths().get(document_id)
    return json.loads(path.read_text(encoding='utf-8')) if path else None


def _nodes(node):
    yield node
    for child in node.get('points', []) + node.get('sub_points', []):
        yield from _nodes(child)


def _targets(amending_reference, target_reference):
    """The paragraph ids `amending_reference` says it changes in `target_reference`, from the amending
    document's cached output; None when that output is not cached."""
    from sources.eba.documents import DOCUMENTS
    amending = next((d for d in DOCUMENTS.values() if d.reference == amending_reference), None)
    data = document(amending.slug) if amending else None
    if data is None:
        return None
    return set(data['document']['lifecycle'].get('amends_targets', {}).get(target_reference, []))


def _unnumbered_target(article, wanted, numbered):
    """A Guideline whose paragraphs carry no printed numbers (EBA/GL/2021/02's Guideline 2) cannot be
    matched by number: when an instruction names one of its paragraphs (p2.4), every unnumbered unit
    of that Guideline carries the flag, so the answer errs towards 'amended' rather than 'clean'."""
    import re
    m = re.match(r'sguideline-(\d+)', article['id'])
    return bool(m) and any(t.startswith(f'p{m.group(1)}.') and t not in numbered for t in wanted)


def _figures(node):
    """A unit that holds a diagram the document does not reproduce carries our note and description of it (`figures`);
    every other unit has no such key."""
    return {'figures': node['figures']} if node.get('figures') else {}


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    meta = data['document']
    # In force but NOT in the served text (an amending guideline newer than the official consolidation):
    # `pending_amendments` on the UNITS it changes, not stamped on every one. The units are the
    # paragraphs the amending document's own instructions name (its `amends_targets`, read from its
    # cached output); a unit the instructions do not name carries []. If that document is not
    # cached the targets are unknown, and every unit says so rather than looking clean.
    # A new key; no existing key changes.
    pending_entries = [a for a in meta['lifecycle'].get('amended_by', []) if a.get('state') != 'incorporated']
    targets = {a['reference']: _targets(a['reference'], meta['reference']) for a in pending_entries}
    extras = dict(issuer=meta['issuer'], doc_type=meta['doc_type'],
                  legal_weight=meta['legal_weight'],
                  lifecycle_status=meta['lifecycle']['status'],
                  responses_close=meta['lifecycle'].get('responses_close'),
                  tags=meta.get('tags') or EMPTY_TAGS)
    numbered = {p['id'] for art in data.get('articles', []) for p in art.get('paragraphs', [])}

    def pending_for(article, para):
        out = []
        for entry in pending_entries:
            wanted = targets[entry['reference']]
            if wanted is None:
                out.append(dict(entry, scope='unknown'))
            elif para['id'] in wanted or (not para.get('number') and _unnumbered_target(article, wanted, numbered)):
                out.append(dict(entry, scope='unit'))
        return out

    out = []
    for article in data.get('articles', []):
        start = len(out)
        if article.get('title'):
            title = article['title']
            out.append(provision(NAME, document_id, article['id'] + '-title',
                                 article.get('label') or article['id'], title,
                                 meta.get('source_url'), title=title, references=[],
                                 pending_amendments=[dict(e, scope='unknown') for e in pending_entries
                                                     if targets[e['reference']] is None],
                                 **_figures(article), **extras))
        for para in article.get('paragraphs', []):
            pending = pending_for(article, para)
            for node in _nodes(para):
                text = ' '.join((node.get('text', ''), node.get('trailing_text', ''))).strip()
                out.append(provision(NAME, document_id, node['id'], node.get('label') or node['id'],
                                     text, meta.get('source_url'), title=article.get('title'),
                                     references=[], pending_amendments=pending, **_figures(node), **extras))
        place(out[start:], article.get('title'))

    # Resolve once in reading order so a reference can inherit an antecedent
    # from an earlier paragraph. Attribute each match to the unit where it starts.
    combined = ' '.join(unit['text'] for unit in out)
    refs = references(combined)
    positions = []
    last_start, previous = -1, None
    for ref in refs:
        expanded = (previous is not None and ref['text'] == previous['text']
                    and ref['target_label'] != previous['target_label'])
        start = last_start if expanded else combined.find(ref['text'], last_start + 1)
        if start < 0:
            raise ValueError(f"reference text not found in {document_id}")
        positions.append((start, ref))
        last_start, previous = start, ref
    offset = 0
    for unit in out:
        end = offset + len(unit['text'])
        unit['references'] = [r for pos, r in positions if offset <= pos < end]
        offset = end + 1
    return out


def ingest(ref, force=False):
    found = _publisher(ref.split(',', 1)[0].strip())
    if found is None:
        # no publisher registers it: let the first one report its own refusal
        return _module(PUBLISHERS['eba'][1]).ingest(ref.split(',', 1)[0].strip(), force=force)
    return _module(PUBLISHERS[found[0]][1]).ingest(found[1].reference, force=force)
