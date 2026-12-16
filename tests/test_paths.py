"""Configuration-path compatibility during the lex-parser rename."""

import importlib
import warnings

import common.paths as paths


_NAMES = (
    "LEXPARSER_SOURCE_DIR",
    "LEXPARSER_OUTPUT_DIR",
    "LEXPARSER_CONVERSION_INDEX",
    "EURLEX_SOURCE_DIR",
    "EURLEX_OUTPUT_DIR",
    "EURLEX_CONVERSION_INDEX",
)


def _reload_paths(monkeypatch, values):
    for name in _NAMES:
        monkeypatch.setenv(name, values.get(name, ""))
    return importlib.reload(paths)


def test_lexparser_path_variables_take_precedence_over_legacy_names(tmp_path, monkeypatch):
    with monkeypatch.context() as env:
        configured = _reload_paths(
            env,
            {
                "LEXPARSER_SOURCE_DIR": str(tmp_path / "new-source"),
                "LEXPARSER_OUTPUT_DIR": str(tmp_path / "new-output"),
                "LEXPARSER_CONVERSION_INDEX": str(tmp_path / "new-index.json"),
                "EURLEX_SOURCE_DIR": str(tmp_path / "old-source"),
                "EURLEX_OUTPUT_DIR": str(tmp_path / "old-output"),
                "EURLEX_CONVERSION_INDEX": str(tmp_path / "old-index.json"),
            },
        )

        assert configured.SOURCE_DIR == tmp_path / "new-source"
        assert configured.OUTPUT_DIR == tmp_path / "new-output"
        assert configured.CONVERSION_INDEX_PATH == tmp_path / "new-index.json"
    importlib.reload(paths)


def test_legacy_path_variables_work_with_a_visible_migration_warning(tmp_path, monkeypatch):
    with monkeypatch.context() as env:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            configured = _reload_paths(
                env,
                {
                    "EURLEX_SOURCE_DIR": str(tmp_path / "old-source"),
                    "EURLEX_OUTPUT_DIR": str(tmp_path / "old-output"),
                    "EURLEX_CONVERSION_INDEX": str(tmp_path / "old-index.json"),
                },
            )

        assert configured.SOURCE_DIR == tmp_path / "old-source"
        assert configured.OUTPUT_DIR == tmp_path / "old-output"
        assert configured.CONVERSION_INDEX_PATH == tmp_path / "old-index.json"
        messages = [str(w.message) for w in caught]
        assert messages == [
            "EURLEX_SOURCE_DIR is deprecated; rename it to LEXPARSER_SOURCE_DIR.",
            "EURLEX_OUTPUT_DIR is deprecated; rename it to LEXPARSER_OUTPUT_DIR.",
            "EURLEX_CONVERSION_INDEX is deprecated; rename it to LEXPARSER_CONVERSION_INDEX.",
        ]
    importlib.reload(paths)
