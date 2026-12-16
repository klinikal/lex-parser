from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2022-15.pdf"


@pytest.fixture(scope="session")
def parsed():
    from sources.eba.parse import parse, to_json

    body, narrative = parse(FIXTURE)
    return body, narrative, to_json(FIXTURE)
