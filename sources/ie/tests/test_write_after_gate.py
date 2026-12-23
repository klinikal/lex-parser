"""An Irish parse that fails its gate is not served: it goes to output/ie/_failed/ and never replaces a good file."""

import pytest

from sources.ie import fetch as fetch_module
from sources.ie import ingest as ingest_module
from sources.ie.tests.conftest import ACT_ENACTED, ACT_REVISED


def test_a_truncated_download_is_never_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    xml = ACT_ENACTED.read_bytes()
    monkeypatch.setattr(fetch_module, "_download", lambda url: xml[: len(xml) // 2])
    with pytest.raises(fetch_module.FetchFailed, match="not well-formed"):
        fetch_module.fetch("act/2021/3@enacted")
    assert not list(tmp_path.iterdir())


def test_a_cached_file_that_fails_validation_is_reported_with_a_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    xml = ACT_REVISED.read_bytes()
    (tmp_path / "act-2010-6.revised.xml").write_bytes(xml[: len(xml) // 2])
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("no network without force"))
    with pytest.raises(fetch_module.FetchFailed, match="re-fetch with force"):
        fetch_module.fetch("act/2010/6")
