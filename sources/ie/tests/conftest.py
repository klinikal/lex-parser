"""Fixtures for the Irish source: real-text slices committed under fixtures/.

The slices are trimmed copies of the Statute Book / Law Reform Commission files (see
fixtures/README.md), so they are present in a fresh clone. The full instruments live in the
gitignored source_documents/ie/ and are exercised by the `documents` tier.
"""

import copy
from pathlib import Path

import pytest

from common.paths import SOURCE_DIR
from sources.ie.export import to_json
from sources.ie.invariants import check_ie_document

FIXTURES = Path(__file__).resolve().parent / "fixtures"
IE_SOURCE_DIR = SOURCE_DIR / "ie"

ACT_REVISED = FIXTURES / "act-2010-6.revised.xml"
ACT_ENACTED = FIXTURES / "act-2021-3.enacted.xml"
SI = FIXTURES / "si-2025-80.made.html"
SI_PDF_TEXT = (FIXTURES / "si-2025-80.made.pdf-text.txt").read_text(encoding="utf-8")


def gate(path, data):
    """The gate's blocking problems, the way ingest runs it."""
    return check_ie_document(path, data, pdf_text=SI_PDF_TEXT if path.suffix == ".html" else None)


@pytest.fixture(scope="session")
def act():
    return to_json(ACT_REVISED)


@pytest.fixture(scope="session")
def enacted():
    return to_json(ACT_ENACTED)


@pytest.fixture(scope="session")
def si():
    return to_json(SI, pdf_text=SI_PDF_TEXT)


@pytest.fixture
def mutable(request):
    """A deep copy of the named parsed fixture, to be damaged by a test."""
    return copy.deepcopy(request.getfixturevalue(request.param))
