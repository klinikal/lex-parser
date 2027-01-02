"""Reference examples are extracted from EBA/GL/2022/15's English PDF."""

import pytest

from gateway.xref import references


@pytest.fixture
def cached_directive(monkeypatch):
    # Labels taken from the cached consolidated directive; CI can run without it.
    labels = {'Article 13(1)(a)', 'Article 13(1)(b)', 'Article 13(1)(c)',
              'Article 40(1)(a)', 'Article 3(1)', 'Article 3(2)',
              'Article 8(3)', 'Article 8(4)(a)', 'Article 8'}
    monkeypatch.setattr('gateway.xref.eu.resolve', lambda celex: (celex, None))
    monkeypatch.setattr('gateway.xref.eu.provisions', lambda doc: [
        {'label': label} for label in labels
    ] if doc == '02015L0849-20240709' else None)
    monkeypatch.setattr('gateway.xref.eu.document', lambda doc: {'articles': []})


@pytest.mark.parametrize(('text', 'labels'), [
    ('Article 13(1) (a) and (c) of Directive (EU) 2015/849', ['Article 13(1)(a)', 'Article 13(1)(c)']),
    ('Article 13(1) points (a), (b) and (c) of Directive (EU) 2015/849', ['Article 13(1)(a)', 'Article 13(1)(b)', 'Article 13(1)(c)']),
    ('Article 40(1) point (a) of Directive (EU) 2015/849', ['Article 40(1)(a)']),
    ('article 13 (1), (a) , (b) and (c) of the AMLD', ['Article 13(1)(a)', 'Article 13(1)(b)', 'Article 13(1)(c)']),
    ('Article 3(1) and 3(2) of Directive (EU) 2015/849', ['Article 3(1)', 'Article 3(2)']),
    ('Article 8(3) and (4) point (a) of Directive (EU) 2015/849', ['Article 8(3)', 'Article 8(4)(a)']),
])
def test_directive_references(cached_directive, text, labels):
    result = references(text)
    assert [r['target_label'] for r in result] == labels
    assert all(r['status'] == 'resolved' and r['target_document_id'] == '02015L0849-20240709'
               and r['resolved_via'] == 'consolidated' for r in result)


def test_subparagraph_and_antecedent(cached_directive):
    text = ('Article 3(30) of Regulation (EU) No 910/2014 or for website authentication '
            'as referred to in Article 3(39) of that Regulation')
    result = references(text)
    assert [r['target_label'] for r in result] == ['Article 3(30)', 'Article 3(39)']
    assert all(r['status'] == 'known_not_cached' and r['celex'] == '32014R0910' for r in result)
    result = references('Regulation (EU) No 910/2014, in particular Chapter III, Section 3 and Article 24 (1), subparagraph 2, point (b) of that Regulation')
    assert result[-1]['target_label'] == 'Article 24(1), subparagraph 2, point (b)'
    assert result[-1]['status'] == 'known_not_cached'


def test_regulation_not_cached(cached_directive):
    result = references('Article 16 of Regulation (EU) No 1093/2010')
    assert result[0]['status'] == 'known_not_cached'
    assert result[0]['celex'] == '32010R1093'


def test_missing_label_is_not_a_resolution(cached_directive, monkeypatch):
    monkeypatch.setattr('gateway.xref.eu.provisions', lambda doc: [])
    result = references('Article 40(1) point (a) of Directive (EU) 2015/849')
    assert result[0]['status'] == 'unresolved'


def test_divisions_resolve_to_document_only(cached_directive):
    # All three directive division citations from the guidelines, in order.
    text = ('Chapter I, Section 4 of Directive (EU) 2015/849. '
            'Article 8 and Chapter VI of Directive (EU) 2015/849. '
            'Chapter II, Section 4 of Directive (EU) 2015/849')
    result = references(text)
    divisions = [r for r in result if r['status'] == 'resolved_document']
    assert [r['division'] for r in divisions] == [
        'Chapter I, Section 4', 'Chapter VI', 'Chapter II, Section 4']
    assert all(r['target_label'] is None and
               r['target_document_id'] == '02015L0849-20240709' for r in divisions)
    assert any(r['target_label'] == 'Article 8' and r['status'] == 'resolved' for r in result)


def guideline_pdf_text():
    from pathlib import Path
    from pypdf import PdfReader
    pdf = PdfReader(Path('sources/eba/tests/fixtures/EBA-GL-2022-15.pdf'))
    text = ' '.join(' '.join(pdf.pages[i].extract_text().split()) for i in range(8, 23))
    # Raw page text, footnote markers included: pypdf 7 glues page 10's superscript 10 to "849".
    assert '2015/84910' in text
    return text.replace('2015/84910', '2015/849 10')


def test_full_guideline_references(monkeypatch):
    from collections import Counter
    labels = {'Article 13(1)', 'Article 13(1)(a)', 'Article 13(1)(b)',
              'Article 13(1)(c)', 'Article 29', 'Article 3(1)', 'Article 3(2)',
              'Article 40(1)(a)', 'Article 8', 'Article 8(1)', 'Article 8(3)', 'Article 8(4)(a)'}
    monkeypatch.setattr('gateway.xref.eu.resolve', lambda celex: (celex, None))
    monkeypatch.setattr('gateway.xref.eu.provisions', lambda doc: [
        {'label': label} for label in labels
    ] if doc == '02015L0849-20240709' else None)
    monkeypatch.setattr('gateway.xref.eu.document', lambda doc: {'articles': []})
    result = references(guideline_pdf_text())
    assert Counter(r['status'] for r in result) == {
        'resolved': 28, 'known_not_cached': 25, 'resolved_document': 3}
    assert [r['division'] for r in result if r['status'] == 'resolved_document'] == [
        'Chapter I, Section 4', 'Chapter VI', 'Chapter II, Section 4']
