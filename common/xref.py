"""Resolve references to EU legislation in narrative text against cached output.

Resolution is local and never fetches documents. An antecedent is only carried
within the supplied text; callers should supply enough context to identify it.
Resolved means the full citation matched (label None denotes the act itself);
resolved_document means a finer division was cited but only its document matched.
"""

import re

from gateway.adapters import eu
from sources.eu.resolve import UnresolvableReference
from sources.eu.resolve import resolve as _resolve_celex


def resolve_celex(text):
    """A reference this cannot read is UNRESOLVED, never an error: one odd citation must not fail a
    whole document's retrieval."""
    try:
        return _resolve_celex(text)
    except UnresolvableReference:
        return None

_ACT = r'(?:Directive|Regulation|Decision)\s*\((?:EU|EC|EEC)\)\s*(?:No\s*)?\d{1,4}/\d{1,4}'
_ACT_RE = re.compile(_ACT, re.I)
_CITATION = re.compile(
    r'\bArticle\s+(?P<article>\d+[a-z]?)\s*'
    r'(?P<paragraph>\(\s*\d+[a-z]?\s*\))?'
    r'(?P<points>(?:\s*,?\s*(?:points?\s*)?\([a-z]\)|\s*(?:,|and|or)\s*\([a-z]\))*)'
    r'(?P<subparagraph>\s*,\s*subparagraph\s+\d+\s*,\s*point\s*\([a-z]\))?'
    r'(?:\s+and\s+(?P<other>\d*\s*\(\s*\d+\s*\)(?:\s+point\s*\([a-z]\))?))?'
    r'(?:\s+and\s+Chapter\s+[IVX]+)?'
    r'(?:\s*of\s+(?:the\s+)?(?P<act>' + _ACT + r'|that\s+(?:Regulation|Directive)|AMLD))?', re.I)
_DIVISION = re.compile(r'\bChapter\s+[IVX]+(?:\s*,\s*Section\s+\d+)?', re.I)
_ALIAS = {'AMLD': '32015L0849'}
_CONSOLIDATED = {'32015L0849': '02015L0849-20240709'}


def _act_celex(text, antecedent):
    if not text:
        return antecedent
    if text.lower().startswith('that '):
        return antecedent
    if text.upper() in _ALIAS:
        return _ALIAS[text.upper()]
    return resolve_celex(text)


def _record(text, celex, label, division=None):
    result = {'text': text, 'celex': celex, 'target_source': 'eu',
              'target_document_id': None, 'target_label': label, 'status': 'unresolved'}
    if division:
        result['division'] = division
    if not celex:
        return result
    target = _CONSOLIDATED.get(celex, celex)
    resolved = eu.resolve(target)
    document_id = resolved[0] if resolved else target
    result['target_document_id'] = document_id
    units = eu.provisions(document_id)
    if units is None:
        result['status'] = 'known_not_cached'
    elif division:
        result['status'] = 'resolved_document'
    elif label is None or any(u['label'].casefold() == label.casefold() for u in units) or any(
        a.get('label', '').casefold() == label.casefold()
        for a in eu.document(document_id).get('articles', [])
    ):
        result['status'] = 'resolved'
    if celex in _CONSOLIDATED and document_id == target and units is not None:
        result['resolved_via'] = 'consolidated'
    return result


def references(text):
    """Return citation records in textual order, expanding multiple point targets."""
    matches = []
    for m in _CITATION.finditer(text):
        matches.append((m.start(), 'citation', m))
    citations = [item for _, _, item in matches]
    for m in _DIVISION.finditer(text):
        matches.append((m.start(), 'division', m))
    for m in _ACT_RE.finditer(text):
        if not any(start <= m.start() < item.end() for start, kind, item in matches if kind == 'citation'):
            matches.append((m.start(), 'act', m))
    antecedent = None
    out = []
    for _, kind, m in sorted(matches, key=lambda item: item[0]):
        if kind == 'division':
            enclosing = next((c for c in citations if c.start() <= m.start() < c.end()), None)
            suffix = text[m.end():]
            following = re.match(r'\s+of\s+(?:the\s+)?(' + _ACT + r'|that\s+(?:Regulation|Directive)|AMLD)', suffix, re.I)
            act = enclosing.group('act') if enclosing else (following.group(1) if following else None)
            celex = _act_celex(act, antecedent)
            out.append(_record(m.group(), celex, None, m.group()))
            continue
        if kind == 'act':
            antecedent = resolve_celex(m.group())
            out.append(_record(m.group(), antecedent, None))
            continue
        antecedent = _act_celex(m.group('act'), antecedent)
        number = m.group('article')
        para = re.sub(r'\s+', '', m.group('paragraph') or '')
        points = re.findall(r'\(([a-z])\)', m.group('points'), re.I)
        base = f'Article {number}{para}'
        labels = [base + f'({point})' for point in points] if points else [base]
        if m.group('subparagraph'):
            labels = [base + re.sub(r'\s+', ' ', m.group('subparagraph'))]
        for label in labels:
            out.append(_record(m.group().strip(), antecedent, label))
        if m.group('other'):
            other = re.sub(r'\s+', '', m.group('other'))
            n = re.match(r'\d+', other)
            other_number = n.group() if n else number
            other = other[len(other_number):] if n else other
            other = other.replace('point', '')
            out.append(_record(m.group().strip(), antecedent, f'Article {other_number}{other}'))
    return out
