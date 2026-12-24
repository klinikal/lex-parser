from pathlib import Path

import pytest

from common.licensed_fixtures import require, skip_if_module_pdfs_missing

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _skip_without_licensed_pdfs(request):
    skip_if_module_pdfs_missing(request.module, FIXTURES_DIR)

FIXTURE = Path(__file__).parent / "fixtures" / "PAYMENTS-APPROACH.pdf"


@pytest.fixture(scope="session")
def parsed():
    """(body, narrative-as-data, doc): the real PDF through the real adapter."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-payments-approach"]
    data, body = build(require(FIXTURE), doc)
    return body, data, doc


FCG_FIXTURE = Path(__file__).parent / "fixtures" / "FCG.pdf"


@pytest.fixture(scope="session")
def fcg():
    """(body, data, doc) for the Financial Crime Guide."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-fcg"]
    data, body = build(require(FCG_FIXTURE), doc)
    return body, data, doc


CP_FIXTURE = Path(__file__).parent / "fixtures" / "CP26-38.pdf"


@pytest.fixture(scope="session")
def cp():
    """(body, data, doc) for CP26/38."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-cp26-38"]
    data, body = build(require(CP_FIXTURE), doc)
    return body, data, doc


FG24_FIXTURE = Path(__file__).parent / "fixtures" / "FG24-6.pdf"


@pytest.fixture(scope="session")
def fg24():
    """(body, data, doc) for FG24/6."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-fg24-6"]
    data, body = build(require(FG24_FIXTURE), doc)
    return body, data, doc


FG25_FIXTURE = Path(__file__).parent / "fixtures" / "FG25-3.pdf"


@pytest.fixture(scope="session")
def fg25():
    """(body, data, doc) for FG25/3."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-fg25-3"]
    data, body = build(require(FG25_FIXTURE), doc)
    return body, data, doc


PS12_FIXTURE = Path(__file__).parent / "fixtures" / "PS26-12.pdf"


@pytest.fixture(scope="session")
def ps12():
    """(body, data, doc) for PS26/12."""
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.export import build

    doc = DOCUMENTS["fca-ps26-12"]
    data, body = build(require(PS12_FIXTURE), doc)
    return body, data, doc


def fixture_pdf(slug):
    """The committed fixture PDF of a registered document: `fca-payments-approach` -> fixtures/PAYMENTS-APPROACH.pdf (one naming rule, so a new
    document needs no entry in any per-test list)."""
    return Path(__file__).parent / "fixtures" / f"{slug[len('fca-'):].upper()}.pdf"


_BUILT: dict = {}


def built(slug):
    """(body, data, doc) for any registered document, built once per session from its fixture."""
    if slug not in _BUILT:
        from sources.fca_guidance.documents import DOCUMENTS
        from sources.fca_guidance.export import build

        doc = DOCUMENTS[slug]
        data, body = build(require(fixture_pdf(slug)), doc)
        _BUILT[slug] = (body, data, doc)
    return _BUILT[slug]


def doc_attr(slug, name, default=None):
    """A per-document test declaration kept in the document's own module (`documents/<slug>.py`): LANDING,
    NO_INDEPENDENT_SOURCE, KNOWN_BLIND (SECTION_VARIANTS is read by section_variants.py itself). New documents declare these there, so adding a document never
    edits a shared test file (each shared table used to be one more merge conflict per FCA PR)."""
    import importlib
    return getattr(importlib.import_module(f"sources.fca_guidance.documents.{slug.replace('-', '_')}"), name, default)

