from pathlib import Path

import pytest

from common.licensed_fixtures import require, skip_if_module_pdfs_missing

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _skip_without_licensed_pdfs(request):
    skip_if_module_pdfs_missing(request.module, FIXTURES_DIR)

FIXTURE = Path(__file__).parent / "fixtures" / "JMLSG-Part-I.pdf"
FIXTURE_2 = Path(__file__).parent / "fixtures" / "JMLSG-Part-II.pdf"
FIXTURE_3 = Path(__file__).parent / "fixtures" / "JMLSG-Part-III.pdf"


def _build(slug, pdf):
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.export import build

    doc = DOCUMENTS[slug]
    data, body = build(require(pdf), doc)
    return body, data, doc


@pytest.fixture(scope="session")
def parsed():
    """(body, data, doc): the real PDF through the real adapter."""
    return _build("jmlsg-part-1", FIXTURE)


@pytest.fixture(scope="session")
def parsed_2():
    return _build("jmlsg-part-2", FIXTURE_2)


@pytest.fixture(scope="session")
def parsed_3():
    return _build("jmlsg-part-3", FIXTURE_3)
