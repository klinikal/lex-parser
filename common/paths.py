"""Where source documents come from and where converted JSON goes.

Defaults to source_documents/ and output/ inside this repo. Override either
by setting LEXPARSER_SOURCE_DIR / LEXPARSER_OUTPUT_DIR as environment variables,
or by copying .env.example to .env and editing it — e.g. if you want your
converted output to live outside this repo entirely. No new dependency: a
.env file is just KEY=VALUE lines, loaded below without overwriting
anything already set in the real environment.
"""

import os
import warnings
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env_path = _ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _setting(name, legacy_name, default):
    """Read a renamed setting, retaining a visible legacy migration path."""
    value = os.environ.get(name)
    if value:
        return value
    legacy_value = os.environ.get(legacy_name)
    if legacy_value:
        warnings.warn(
            f"{legacy_name} is deprecated; rename it to {name}.",
            UserWarning,
            stacklevel=2,
        )
        return legacy_value
    return default


SOURCE_DIR = Path(
    _setting("LEXPARSER_SOURCE_DIR", "EURLEX_SOURCE_DIR", _ROOT / "source_documents")
)
OUTPUT_DIR = Path(
    _setting("LEXPARSER_OUTPUT_DIR", "EURLEX_OUTPUT_DIR", _ROOT / "output")
)
CONVERSION_INDEX_PATH = Path(
    _setting(
        "LEXPARSER_CONVERSION_INDEX",
        "EURLEX_CONVERSION_INDEX",
        _ROOT.parent / "conversion-index.json",
    )
)
