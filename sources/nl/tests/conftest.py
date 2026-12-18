from pathlib import Path

import pytest

from gateway.adapters import nl as nl_adapter
from sources.nl import bwb, export

FIXTURE = Path(__file__).parent / "fixtures" / "wft_slice.xml"


@pytest.fixture(scope="session")
def slice_xml():
    return bwb.load(FIXTURE)


@pytest.fixture(scope="session")
def slice_data():
    return export.to_json(FIXTURE)


@pytest.fixture(scope="session")
def slice_units(slice_data):
    return nl_adapter._build(slice_data, slice_data["document"]["id"])
