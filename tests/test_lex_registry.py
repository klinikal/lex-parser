"""Registry and source detection."""

from functools import cache
from pathlib import Path

import pytest

from gateway import registry


@cache
def _guidance_fixture(issuer, slug, pdf):
    if issuer == 'eba':
        from sources.eba.documents import DOCUMENTS
        from sources.eba.export import build
    else:
        from sources.esma.documents import DOCUMENTS
        from sources.esma.export import build

    return build(Path(pdf), DOCUMENTS[slug])[0]


def test_sources_registered():
    assert set(registry.ADAPTERS) == {"eu", "uk", "fca", "se", "guidance", "ca", "au", "ie", "nl"}


def test_adapter_for_unknown_source_returns_none():
    assert registry.adapter_for("sweden") is None


def test_detect_routes_a_eurlex_reference_to_eu():
    adapter, _document_id, provision_label = registry.detect("Regulation (EU) 2023/1114")
    assert adapter.NAME == "eu"
    assert provision_label is None


def test_detect_routes_a_uk_id_to_uk():
    adapter, document_id, provision_label = registry.detect("uksi/2017/752")
    assert adapter.NAME == "uk"
    assert document_id == "uksi/2017/752"
    assert provision_label is None


def test_detect_routes_an_fca_citation_to_fca_with_a_provision_label():
    adapter, document_id, provision_label = registry.detect("COBS 4.12A.1")
    assert adapter.NAME == "fca"
    assert document_id == "cobs4"
    assert provision_label == "COBS 4.12A.1"


def test_detect_routes_a_swedish_statute_to_se():
    adapter, document_id, provision_label = registry.detect("Lag (2017:630) om åtgärder mot penningtvätt")
    assert adapter.NAME == "se"
    assert document_id == "2017:630"
    assert provision_label is None


def test_detect_routes_an_fffs_reference_to_se():
    adapter, document_id, _provision_label = registry.detect("FFFS 2017:2")
    assert adapter.NAME == "se"
    assert document_id == "fffs/2017:2"


def test_detect_routes_a_swedish_pinpoint_with_its_provision_label():
    adapter, document_id, provision_label = registry.detect("1 kap. 1 § lag (2017:630)")
    assert adapter.NAME == "se"
    assert document_id == "2017:630"
    assert provision_label == "1 kap. 1 §"


def test_detect_routes_a_dutch_citation_to_nl_with_its_provision_label():
    adapter, document_id, provision_label = registry.detect("artikel 3:17, tweede lid, onderdeel b Wft")
    assert adapter.NAME == "nl"
    assert document_id == "BWBR0020368"
    assert provision_label == "artikel 3:17, tweede lid, onderdeel b"


def test_the_four_reference_shapes_do_not_overlap():
    """detect() takes the FIRST adapter that claims a reference, so an
    over-claiming resolver silently hijacks another source. Sweden's
    `year:number` shape is the one that had to be checked: EU uses a slash or
    a bare CELEX, UK uses type/year/number, FCA uses dots."""
    expected = {
        "Regulation (EU) 2023/1114": "eu",
        "32023R1114": "eu",
        "uksi/2017/752": "uk",
        "ukpga/2000/8": "uk",
        "COBS 4.12A.1": "fca",
        "2017:630": "se",
        "FFFS 2017:2": "se",
        "Wft 3:17a": "nl",
        "BWBR0020368": "nl",
        "B-1.01": "ca",
        "SOR/2002-184": "ca",
    }
    for reference, source in expected.items():
        detected = registry.detect(reference)
        assert detected is not None, f"{reference!r} claimed by nobody"
        assert detected[0].NAME == source, f"{reference!r} went to {detected[0].NAME}, not {source}"


def test_esma_references_are_recognised_from_the_registry_not_by_shape():
    """Guidance is detected by asking each publisher's registry, so an ESMA reference
    is claimed only if sources.esma lists it, and nothing else is claimed by guidance."""
    cases = {
        "ESMA35-43-3448": ("esma35-43-3448", None),
        "esma35-43-3448": ("esma35-43-3448", None),
        "ESMA35 43 3448, paragraph 19(b)": ("esma35-43-3448", "paragraph 19(b)"),
        "ESMA35-43-3448, paragraph 59 bullet 2": ("esma35-43-3448", "paragraph 59 bullet 2"),
        "ESMA35-43-3448, section 2.3, row 1": ("esma35-43-3448", "section 2.3, row 1"),
        "EBA/GL/2022/15, paragraph 14": ("eba-gl-2022-15", "paragraph 14"),
    }
    for reference, (document_id, label) in cases.items():
        adapter, found, provision_label = registry.detect(reference)
        assert (adapter.NAME, found, provision_label) == ("guidance", document_id, label), reference
    # a well-formed ESMA reference nobody registered, a malformed label, and other sources' shapes
    for reference in ("ESMA35-43-9999", "ESMA35-43-3448, paragraph x", "ESMA35-43-3448, row 1"):
        assert registry.detect(reference) is None, reference
    for reference in ("Regulation (EU) 2023/1114", "uksi/2017/752", "COBS 4.12A.1", "FFFS 2017:2", "2017:630"):
        assert registry.detect(reference)[0].NAME != "guidance", reference


def test_esma_guidance_gateway_against_pdf(tmp_path, monkeypatch):
    import json
    from gateway import verbs
    from gateway.adapters import guidance
    data = _guidance_fixture('esma', 'esma35-43-3448', 'sources/esma/tests/fixtures/ESMA35-43-3448.pdf')
    path = tmp_path / 'esma' / 'esma35-43-3448.json'
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    assert guidance.documents() == ['esma35-43-3448']

    paragraph = verbs.get('ESMA35-43-3448, paragraph 19(b)')
    assert [p['label'] for p in paragraph['provisions']] == ['paragraph 19(b)']
    assert paragraph['provisions'][0]['text'].startswith('Knowledge and experience:')
    assert (paragraph['provisions'][0]['issuer'], paragraph['provisions'][0]['legal_weight']) == (
        'ESMA', 'comply_or_explain')
    # a paragraph returns its points; a bullet returns only itself
    assert [p['label'] for p in verbs.get('ESMA35-43-3448, paragraph 59')['provisions']] == [
        'paragraph 59', 'paragraph 59 bullet 1', 'paragraph 59 bullet 2']
    assert [p['label'] for p in verbs.get('ESMA35-43-3448, paragraph 59 bullet 2')['provisions']] == [
        'paragraph 59 bullet 2']
    # a table row is a unit with its own citation
    row = verbs.get('ESMA35-43-3448, section 2.3, row 4')
    assert row['status'] == 'ok' and [p['label'] for p in row['provisions']] == ['section 2.3, row 4']
    assert row['provisions'][0]['text'].startswith('distributor | a firm that offers, recommends or sells')
    # a whole-document read serves every paragraph, point and row
    everything = verbs.get('ESMA35-43-3448', limit=0)
    assert everything['status'] == 'ok'
    assert {p['id'] for p in everything['provisions']} >= {'p96', 's2.1.r1', 's2.2.r9', 's2.3.r4', 'p75.2'}
    assert verbs.validate('ESMA35-43-3448, paragraph 19(b)', quote='the knowledge that the target clients should have'
                          )['result']['quote_found']
    assert not verbs.validate('ESMA35-43-3448, paragraph 19(a)', quote='the knowledge that the target clients should have'
                              )['result']['quote_found']
    hits = verbs.search(['clustering approach'], source='guidance')
    assert hits['status'] == 'ok' and {'p27', 'p47'} <= {p['id'] for p in hits['provisions']}


def test_the_two_publishers_are_served_side_by_side(tmp_path, monkeypatch):
    import json
    from gateway import verbs
    from gateway.adapters import guidance
    for issuer, slug, pdf in (
        ('eba', 'eba-gl-2022-15', 'sources/eba/tests/fixtures/EBA-GL-2022-15.pdf'),
        ('esma', 'esma35-43-3448', 'sources/esma/tests/fixtures/ESMA35-43-3448.pdf'),
    ):
        data = _guidance_fixture(issuer, slug, pdf)
        (tmp_path / issuer).mkdir()
        (tmp_path / issuer / f'{slug}.json').write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    assert guidance.documents() == ['eba-gl-2022-15', 'esma35-43-3448']
    # a document is read from its own publisher's directory only
    (tmp_path / 'eba' / 'esma35-43-3448.json').write_text('{}')
    assert guidance.document('esma35-43-3448')['document']['issuer'] == 'ESMA'
    assert {p['issuer'] for p in verbs.search(['target market'], source='guidance')['provisions']} == {'ESMA'}
    assert {p['issuer'] for p in verbs.search(['remote customer onboarding'], source='guidance')['provisions']} == {'EBA'}


def test_ingest_dispatches_to_the_publisher_that_owns_the_reference(monkeypatch):
    import sources.esma.ingest as esma
    import sources.eba.ingest as eba
    from gateway.adapters import guidance
    calls = []
    monkeypatch.setattr(esma, 'ingest', lambda ref, force=False: calls.append(('esma', ref, force)) or {'status': 'ok'})
    monkeypatch.setattr(eba, 'ingest', lambda ref, force=False: calls.append(('eba', ref, force)) or {'status': 'ok'})
    guidance.ingest('esma35 43 3448, paragraph 5', force=True)
    guidance.ingest('EBA GL 2022 15')
    guidance.ingest('ESMA35-43-9999')  # nobody registers it: refused by a publisher, not guessed at
    assert calls == [('esma', 'ESMA35-43-3448', True), ('eba', 'EBA/GL/2022/15', False), ('eba', 'ESMA35-43-9999', False)]


def test_detect_returns_none_for_nonsense():
    assert registry.detect("what is the meaning of life") is None


def test_detect_never_raises_on_empty_input():
    assert registry.detect("") is None


def test_capabilities_reports_which_sources_cannot_define():
    caps = registry.capabilities()
    assert "define" in caps["eu"]
    assert "define" in caps["uk"]
    assert "define" in caps["fca"]  # its Glossary, once bulk-loaded
    # lagen.nu does not mark up defined terms, so Sweden cannot answer `define`.
    assert "define" not in caps["se"]
    assert "define" not in caps["nl"]


def test_capabilities_values_are_sorted_lists_not_sets():
    # This is serialised straight into a JSON envelope by list_sources.
    for verbs in registry.capabilities().values():
        assert isinstance(verbs, list)
        assert verbs == sorted(verbs)


def test_guidance_reference_detection():
    adapter, document_id, label = registry.detect('EBA/GL/2022/15, paragraph 14')
    assert (adapter.NAME, document_id, label) == ('guidance', 'eba-gl-2022-15', 'paragraph 14')


def test_guidance_gateway_against_pdf(tmp_path, monkeypatch):
    import json
    from gateway import verbs
    from gateway.adapters import guidance
    data = _guidance_fixture('eba', 'eba-gl-2022-15', 'sources/eba/tests/fixtures/EBA-GL-2022-15.pdf')
    path = tmp_path / 'eba' / 'eba-gl-2022-15.json'
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)

    result = verbs.get('EBA/GL/2022/15, paragraph 14')
    assert result['status'] == 'ok'
    assert [p['label'] for p in result['provisions']] == [
        'paragraph 14', 'paragraph 14(a)', 'paragraph 14(b)',
        'paragraph 14(c)', 'paragraph 14(d)', 'paragraph 14(e)']
    all_units = guidance.provisions('eba-gl-2022-15')
    for article in data['articles']:
        if article.get('title'):
            heading = next(p for p in all_units if p['id'] == article['id'] + '-title')
            assert heading['text'] == article['title']
    division_heading = next(p for p in all_units if 'Chapter II, Section 4' in p['text'])
    assert any(r.get('division') == 'Chapter II, Section 4' for r in division_heading['references'])
    point_a = next(p for p in all_units if p['label'] == 'paragraph 15(a)')
    point_b = next(p for p in all_units if p['label'] == 'paragraph 15(b)')
    assert not any(r['text'] == 'Regulation (EU) No 910/2014' for r in point_a['references'])
    assert any(r['text'] == 'Regulation (EU) No 910/2014' for r in point_b['references'])
    assert next(r for r in point_b['references'] if r['target_label'] ==
                'Article 24(1), subparagraph 2, point (b)')['celex'] == '32014R0910'
    para4 = next(p for p in all_units if p['label'] == 'paragraph 4')
    assert para4['references'][0]['status'] == 'known_not_cached'
    assert para4['references'][0]['celex'] == '32010R1093'
    parent = result['provisions'][0]
    assert (parent['issuer'], parent['doc_type'], parent['legal_weight'],
            parent['lifecycle_status']) == ('EBA', 'guideline', 'comply_or_explain', 'in_force')
    assert parent['title'] and isinstance(parent['references'], list)
    quote = 'an assessment of the adequacy of the solution'
    validation = verbs.validate('EBA/GL/2022/15, paragraph 14', quote=quote)
    assert validation['result'] == {'exists': True, 'quote_found': True, 'scope': 'provision'}
    assert not verbs.validate('EBA/GL/2022/15, paragraph 13', quote=quote)['result']['quote_found']
    hits = verbs.search(['remote customer onboarding'], source='guidance')
    assert hits['status'] == 'ok' and hits['provisions']
    assert all(p['legal_weight'] == 'comply_or_explain' for p in hits['provisions'])


def test_guidance_failed_ingest_is_not_reported_ok(monkeypatch):
    from gateway import verbs
    from gateway.adapters import guidance
    monkeypatch.setattr(guidance, 'ingest', lambda *args, **kwargs: {
        'status': 'incomplete', 'error': 'invariant failed'})
    result = verbs.ingest('EBA/GL/2022/15', source='guidance')
    assert result['status'] == 'error'
    assert result['error'] == 'invariant failed'


def test_served_reference_counts_from_pdf(tmp_path, monkeypatch):
    from collections import Counter
    import json
    from pathlib import Path
    from gateway.adapters import guidance
    from sources.eba.documents import DOCUMENTS
    from sources.eba.export import build
    labels = {'Article 13(1)', 'Article 13(1)(a)', 'Article 13(1)(b)',
              'Article 13(1)(c)', 'Article 29', 'Article 3(1)', 'Article 3(2)',
              'Article 40(1)(a)', 'Article 8', 'Article 8(1)', 'Article 8(3)', 'Article 8(4)(a)'}
    monkeypatch.setattr('gateway.xref.eu.resolve', lambda celex: (celex, None))
    monkeypatch.setattr('gateway.xref.eu.provisions', lambda doc: [
        {'label': label} for label in labels
    ] if doc == '02015L0849-20240709' else None)
    monkeypatch.setattr('gateway.xref.eu.document', lambda doc: {'articles': []})
    doc, _ = build(Path('sources/eba/tests/fixtures/EBA-GL-2022-15.pdf'),
                   DOCUMENTS['eba-gl-2022-15'])
    path = tmp_path / 'eba' / 'eba-gl-2022-15.json'
    path.parent.mkdir()
    path.write_text(json.dumps(doc), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    units = guidance.provisions('eba-gl-2022-15')
    assert Counter(r['status'] for u in units for r in u['references']) == {
        'resolved': 26, 'known_not_cached': 24, 'resolved_document': 2}  # 26: chapter 4's title unit ("... Article 13(1) of Directive (EU) 2015/849") now carries its reference
    para4 = next(u for u in units if u['label'] == 'paragraph 4')
    assert para4['references'][0]['celex'] == '32010R1093'


def test_unregistered_guidance_is_not_searchable(tmp_path, monkeypatch):
    import json
    from gateway import verbs
    from gateway.adapters import guidance
    data = _guidance_fixture('eba', 'eba-gl-2022-15', 'sources/eba/tests/fixtures/EBA-GL-2022-15.pdf')
    path = tmp_path / 'eba' / 'eba-gl-2099-99.json'  # a slug the registry does not list
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    assert guidance.documents() == []
    assert guidance.resolve('EBA/GL/2099/99') is None
    assert verbs.search(['remote customer onboarding'], source='guidance')['status'] == 'not_found'


def test_gateway_works_without_pypdf(tmp_path):
    import os
    from pathlib import Path
    import shutil
    import subprocess
    import sys

    # Real EU fixture and a populated guidance path exercise both get and
    # registry filtering while imports of pypdf are deliberately forbidden.
    output = tmp_path / 'output'
    eu_dir = output / 'ondemand'
    eu_dir.mkdir(parents=True)
    shutil.copyfile('sources/eu/tests/fixtures/consolidated_4mld.expected.json',
                    eu_dir / '02015L0849-20240709.json')
    guide_dir = output / 'guidance' / 'eba'
    guide_dir.mkdir(parents=True)
    (guide_dir / 'eba-gl-2022-15.json').write_text('{}')
    script = '''
import importlib.abc, sys
class BlockPdf(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'pypdf' or fullname.startswith('pypdf.'):
            raise ModuleNotFoundError('pypdf intentionally blocked')
sys.meta_path.insert(0, BlockPdf())
from gateway.verbs import get, list_sources
sources = list_sources()
assert sources['result']['sources']['guidance']['documents'] == 1
result = get('02015L0849-20240709')
assert result['status'] == 'ok' and result['provisions']
assert 'pypdf' not in sys.modules
'''
    env = dict(os.environ, LEXPARSER_OUTPUT_DIR=str(output))
    run = subprocess.run([sys.executable, '-c', script], cwd=Path.cwd(), env=env,
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_guidance_annex_references_resolve_and_do_not_collide_with_main_paragraphs(tmp_path, monkeypatch):
    """EBA/GL/2021/05's Annex I restarts at "1.": "paragraph 4" and "Annex I, paragraph 4" are two units."""
    import json
    from pathlib import Path
    from gateway import verbs
    from gateway.adapters import guidance
    from sources.eba.documents import DOCUMENTS
    from sources.eba.export import build

    adapter, document_id, label = registry.detect('EBA/GL/2021/05, annex i, Paragraph 4(a)(II)')
    assert (adapter.NAME, document_id, label) == ('guidance', 'eba-gl-2021-05', 'Annex I, paragraph 4(a)(ii)')
    assert guidance.resolve('EBA/GL/2021/05, Annex I, paragraph x') is None
    assert guidance.resolve('EBA/GL/2021/05, Annex I, section 4') is None

    data, _ = build(Path('sources/eba/tests/fixtures/EBA-GL-2021-05.pdf'), DOCUMENTS['eba-gl-2021-05'])
    path = tmp_path / 'eba' / 'eba-gl-2021-05.json'
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)

    main = verbs.get('EBA/GL/2021/05, paragraph 4')
    assert main['status'] == 'ok' and [p['label'] for p in main['provisions']] == ['paragraph 4']
    assert main['provisions'][0]['text'].startswith('Notifications will be published')

    annex = verbs.get('EBA/GL/2021/05, Annex I, paragraph 4')
    assert annex['status'] == 'ok'
    assert [p['id'] for p in annex['provisions']] == [
        'annex-I.p4', 'annex-I.p4.a', 'annex-I.p4.a.i', 'annex-I.p4.a.ii',
        'annex-I.p4.b', 'annex-I.p4.b.i', 'annex-I.p4.b.ii']
    assert annex['provisions'][0]['label'] == 'Annex I, paragraph 4'
    assert annex['provisions'][0]['text'].startswith('Governance structure and organisation chart')

    point = verbs.get('EBA/GL/2021/05, Annex I, paragraph 4(a)(ii)')
    assert [p['label'] for p in point['provisions']] == ['Annex I, paragraph 4(a)(ii)']
    assert point['provisions'][0]['text'] == 'functioning'

    assert verbs.get('EBA/GL/2021/05, Annex I, paragraph 11')['status'] == 'not_found'


def test_guidance_restart_citation_follows_the_scheme_not_a_roman_numeral():
    """The restart noun is the scheme's; its number is any token, and an unknown one is simply not served."""
    from gateway.adapters import guidance
    for text, label in (
        ('EBA/GL/2021/05, Annex 1, paragraph 3', 'Annex 1, paragraph 3'),
        ('EBA/GL/2021/05, annex l, paragraph 3(b)', 'Annex L, paragraph 3(b)'),
        ('EBA/GL/2021/05 , ANNEX II ,Paragraph 10', 'Annex II, paragraph 10'),
    ):
        assert guidance.resolve(text) == ('eba-gl-2021-05', label), text
    assert guidance.resolve('EBA/GL/2021/05, Schedule 1, paragraph 3') is None
    # a number-less Annex is a legal citation (EBA/GL/2021/02's); 2021/05 has no such unit, so it is just not found
    assert guidance.resolve('EBA/GL/2021/05, Annex, paragraph 3') == ('eba-gl-2021-05', 'Annex, paragraph 3')


def test_guidance_reference_letters_are_ascii_only():
    """Python's case-folding maps dotless ı, dotted İ and long ſ onto i/I/s, so "Annex ı" once resolved to Annex I."""
    from gateway.adapters import guidance
    assert guidance.resolve('EBA/GL/2021/05, Annex I, paragraph 4') == ('eba-gl-2021-05', 'Annex I, paragraph 4')
    assert guidance.resolve("EBA/GL/2021/05, Annex I, paragraph\xa04") == ("eba-gl-2021-05", "Annex I, paragraph 4")
    for text in ('EBA/GL/2021/05, Annex ı, paragraph 4', 'EBA/GL/2021/05, Annex I, paragraph 4(ı)',
                 'EBA/GL/2021/05, Annex I, ſection 4'):
        assert guidance.resolve(text) is None, text


def test_fca_guidance_is_served_through_the_gateway(tmp_path, monkeypatch):
    import json
    from pathlib import Path
    from gateway import verbs
    from gateway.adapters import guidance
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    for reference, label in (("fca-payments-approach", None), ("Payment Services and Electronic Money – Our Approach", None), ("fca payments approach, paragraph 8.12", "paragraph 8.12"),
                             ("fca-payments-approach, paragraph 5.32(b)", "paragraph 5.32(b)")):
        adapter, found, provision_label = registry.detect(reference)
        assert (adapter.NAME, found, provision_label) == ("guidance", "fca-payments-approach", label), reference
    for reference in ("FG17/7", "fca-payments-approach, paragraph x", "CP26/99"):
        assert registry.detect(reference) is None or registry.detect(reference)[0].NAME != "guidance", reference

    from common.licensed_fixtures import require

    data, _ = build(require(Path("sources/fca_guidance/tests/fixtures/PAYMENTS-APPROACH.pdf")), DOCUMENTS["fca-payments-approach"])
    path = tmp_path / "fca" / "fca-payments-approach.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    assert guidance.documents() == ["fca-payments-approach"]

    got = verbs.get("fca-payments-approach, paragraph 8.12")
    assert got["status"] == "ok" and [p["label"] for p in got["provisions"]] == ["paragraph 8.12"]
    want = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] == "8.12")["text"]
    assert got["provisions"][0]["text"] == want
    assert (got["provisions"][0]["issuer"], got["provisions"][0]["doc_type"], got["provisions"][0]["legal_weight"]) == (
        "FCA", "finalised_guidance", "non_binding_guidance")
    # a paragraph returns its points
    assert [p["label"] for p in verbs.get("fca-payments-approach, paragraph 5.32")["provisions"]] == [
        "paragraph 5.32", "paragraph 5.32(a)", "paragraph 5.32(b)", "paragraph 5.32(c)"]
    assert verbs.validate("fca-payments-approach, paragraph 17.174", quote="CA-RTS Article 33(3) requires ASPSPs")["result"]["quote_found"]
    assert not verbs.get("fca-payments-approach, paragraph 99.9")["status"] == "ok"
    hits = verbs.search(["safeguarding"], source="guidance")
    assert hits["status"] == "ok" and any(p["id"].startswith("p10.") for p in hits["provisions"])


def test_fcg_paragraphs_are_served_as_fcg_bare_or_comma_paragraph(tmp_path, monkeypatch):
    """The Financial Crime Guide cites "FCG 3.2.1". Both "FCG 3.2.1" and "FCG, paragraph 3.2.1"
    reach the PDF adapter (the Handbook adapter cannot ingest FCG) and return the provision labelled "FCG 3.2.1"."""
    import json
    from pathlib import Path
    from gateway import verbs
    from gateway.adapters import guidance
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    adapter, document_id, label = registry.detect("FCG, paragraph 3.2.1")
    assert (adapter.NAME, document_id, label) == ("guidance", "fca-fcg", "FCG 3.2.1")
    assert registry.detect("FCG 3.2.1")[0].NAME == "guidance" and registry.detect("FCG 3.2.1")[1:] == ("fca-fcg", "FCG 3.2.1")
    assert registry.detect("COBS 4.12A.1")[0].NAME == "fca"
    assert registry.detect("FCG, paragraph 7.2.-1")[2] == "FCG 7.2.-1"
    assert registry.detect("FCG, paragraph 3.2.5A")[2] == "FCG 3.2.5A"

    from common.licensed_fixtures import require

    data, _ = build(require(Path("sources/fca_guidance/tests/fixtures/FCG.pdf")), DOCUMENTS["fca-fcg"])
    out = tmp_path / "fca"
    out.mkdir()
    (out / "fca-fcg.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    got = verbs.get("FCG, paragraph 3.2.1")
    assert got["status"] == "ok" and [p["label"] for p in got["provisions"]] == ["FCG 3.2.1"]
    assert got["provisions"][0]["text"].startswith("The guidance in FCG 2.2.1G on governance")
    assert verbs.get("FCG 3.2.1")["provisions"] == got["provisions"]
    assert verbs.get("FCG, paragraph 7.2.-1")["status"] == "ok"
    # good gives ok, bad gives not_found (never a different source's answer)
    for bad in ("FCG, paragraph 7.1.3", "FCG, paragraph 99.9.9"):
        got_bad = verbs.get(bad)
        assert got_bad["status"] == "not_found" and got_bad["source"] == "guidance" and got_bad["provisions"] == [], bad
    assert verbs.validate("FCG, paragraph 3.2.1", quote="senior management to take responsibility")["result"]["quote_found"]


@pytest.fixture(scope="module")
def eba_json(tmp_path_factory):
    """The three EBA documents the pending_amendments tests need, built once."""
    import json
    from pathlib import Path
    from sources.eba.documents import DOCUMENTS
    from sources.eba.export import build
    built = {}
    for slug, fixture in (('eba-gl-2021-02', 'EBA-GL-2021-02'), ('eba-gl-2024-01', 'EBA-GL-2024-01'),
                          ('eba-gl-2022-15', 'EBA-GL-2022-15')):
        data, _ = build(Path(f'sources/eba/tests/fixtures/{fixture}.pdf'), DOCUMENTS[slug])
        built[slug] = json.dumps(data)
    return built


def _write_eba(path, built, *slugs):
    path.mkdir(exist_ok=True)
    for slug in slugs:
        (path / f'{slug}.json').write_text(built[slug], encoding='utf-8')


def test_pending_amendments_are_on_the_units_the_amending_guideline_names(tmp_path, monkeypatch, eba_json):
    """EBA/GL/2021/02 is the EBA's 2023 consolidation; EBA/GL/2024/01 applies but is NOT in its text.
    The units it changes say so; the rest say nothing (the real cross-reference path runs here)."""
    from gateway import verbs
    from gateway.adapters import guidance

    _write_eba(tmp_path / 'eba', eba_json, 'eba-gl-2021-02', 'eba-gl-2024-01', 'eba-gl-2022-15')
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    entry = {'reference': 'EBA/GL/2024/01', 'state': 'applicable_not_incorporated', 'applies_from': '2024-12-30',
             'scope': 'unit'}

    units = {u['id']: u for u in guidance.provisions('eba-gl-2021-02')}  # real xref path: must not raise
    assert units['p9.16']['pending_amendments'] == [entry]  # "Guideline 9.16 is replaced by the following"
    assert units['p4.60']['pending_amendments'] == [entry] and units['p12']['pending_amendments'] == [entry]
    assert units['p9.24']['pending_amendments'] == [entry]  # "Guidelines 9.20 to 9.23 ... heading of 9.20 to 9.24"
    assert units['p1.1']['pending_amendments'] == [] and units['p4.59']['pending_amendments'] == []
    assert units['p9.19']['pending_amendments'] == []
    assert all(u['pending_amendments'] == [] for u in units.values() if u['id'].endswith('-title'))
    # Guideline 2 has no printed numbers, and an instruction names its 2.4: its unnumbered units say so
    assert units['sguideline-2.u2']['pending_amendments'] == [entry]
    assert sum(1 for u in units.values() if u['pending_amendments']) < len(units) / 4  # not stamped everywhere
    got = verbs.get('EBA/GL/2021/02, paragraph 9.16')
    assert got['status'] == 'ok' and got['provisions'][0]['pending_amendments'] == [entry]
    assert guidance.resolve('EBA/GL/2021/02, annex, paragraph 1') == ('eba-gl-2021-02', 'Annex, paragraph 1')
    annex = verbs.get('EBA/GL/2021/02, Annex, paragraph 1')
    assert annex['status'] == 'ok' and annex['provisions'][0]['label'] == 'Annex, paragraph 1'
    # additive: a document with no amendments serves an empty list, and no existing key changed
    other = guidance.provisions('eba-gl-2022-15')
    assert all(u['pending_amendments'] == [] for u in other)
    assert {'source', 'document_id', 'id', 'label', 'text', 'url', 'issuer', 'doc_type',
            'legal_weight', 'lifecycle_status', 'title', 'references'} <= set(other[0])


def test_pending_amendments_say_unknown_when_the_amending_document_is_not_cached(tmp_path, monkeypatch, eba_json):
    from gateway.adapters import guidance

    _write_eba(tmp_path / 'eba', eba_json, 'eba-gl-2021-02')  # 2024/01 is not cached
    monkeypatch.setattr(guidance, 'GUIDANCE_DIR', tmp_path)
    units = guidance.provisions('eba-gl-2021-02')
    assert all(u['pending_amendments'] and u['pending_amendments'][0]['scope'] == 'unknown' for u in units)


def test_a_reference_the_resolver_cannot_read_never_fails_a_document():
    from gateway.xref import references
    from sources.eu.resolve import resolve
    assert resolve('Regulation (EU) 910/2014') == '32014R0910'  # no "No": number/year, not year/number
    assert resolve('Regulation (EU) 1093/2010') == '32010R1093' == resolve('Regulation (EU) No 1093/2010')
    assert resolve('Regulation (EU) 2023/1114') == '32023R1114'
    out = references('See Regulation (EU) 910/2014, Article 3 of Regulation (EU) 99/99 and Regulation (EU) 9999/9999.')
    assert [r['status'] for r in out][1:] == ['unresolved', 'unresolved']  # degraded, not raised


def test_every_document_has_a_declared_layer():
    """The layer of a document comes from its adapter; the mixed sources split it per document (#78)."""
    for name, adapter in registry.ADAPTERS.items():
        assert set(adapter.LAYERS) <= {"legislation", "rules", "guidance"}, name
    assert registry.layer_of("se", "fffs/2017:2") == "rules" and registry.layer_of("se", "2017:630") == "legislation"
    assert registry.layer_of("ie", "si/2025/81") == "rules" and registry.layer_of("ie", "si/2018/6") == "legislation"
    assert registry.layer_of("au", "F2026L00475") == "rules" and registry.layer_of("au", "C2004A00818") == "legislation"
    assert [registry.layer_of(s) for s in ("eu", "uk", "fca", "guidance")] == ["legislation", "legislation", "rules", "guidance"]
    assert registry.layer_of("nowhere") is None


def test_a_bad_layer_declaration_fails_loudly():
    import pytest

    class Good:
        LAYERS = ("rules",)

    class Missing:
        pass

    class Unknown:
        LAYERS = ("binding",)

    class Mixed:
        LAYERS = ("legislation", "rules")

    registry.check_layers({"good": Good})
    for name, bad in (("missing", Missing), ("unknown", Unknown), ("mixed", Mixed)):
        with pytest.raises(ValueError, match=name):
            registry.check_layers({name: bad})


def test_a_regulator_instrument_nobody_classified_is_refused():
    import pytest
    from gateway.adapters import au, ie, se
    for adapter, unknown in ((ie, "si/2099/1"), (au, "F2099L00001"), (se, "weird")):
        with pytest.raises(ValueError, match="layer"):
            adapter.layer_of(unknown)


def test_every_cached_ie_and_au_instrument_is_classified_explicitly():
    """A new instrument must be read and added to its adapter's lists (the enacting words are not in the parsed output)."""
    import pytest
    from gateway.adapters import au, ie
    cached = [(a, d) for a in (ie, au) for d in a.documents()]
    if not cached:
        pytest.skip("no ie/au output cached")
    for adapter, document_id in cached:
        assert adapter.layer_of(document_id) in ("legislation", "rules"), document_id  # raises if unclassified
        if document_id.startswith(("si/", "F")):
            lists = (ie.MINISTERIAL | ie.CENTRAL_BANK_RULES) if adapter is ie else (au.GOVERNMENT_INSTRUMENTS | au.REGULATOR_RULES)
            assert document_id in lists, document_id
