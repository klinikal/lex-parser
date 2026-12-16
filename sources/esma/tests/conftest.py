from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "ESMA35-43-3448.pdf"


@pytest.fixture(scope="session")
def built():
    from sources.esma.documents import DOCUMENTS
    from sources.esma.export import build

    doc = DOCUMENTS["esma35-43-3448"]
    data, body = build(FIXTURE, doc)
    return doc, data, body


@pytest.fixture
def fresh(built):
    """A deep copy of the output the gate can be shown a corrupted version of."""
    import copy

    doc, data, body = built
    return doc, copy.deepcopy(data), body
