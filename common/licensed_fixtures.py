"""Skip helpers for tests that need publisher PDFs this repository does not ship (FCA guidance, JMLSG).

The PDFs are fetched by the user and placed in the fixtures folder (see its README.md for the list, URLs and hashes).
A test that needs one calls `require`; a test module that holds module-level paths gets the same check from
`skip_if_module_pdfs_missing`, which the two conftests run for every test.
"""

import functools
import re
import subprocess
from pathlib import Path

# Oldest poppler the FCA guidance readings are verified against. 24.02 (Ubuntu 24.04's package) reads some FCA
# pages differently (a split "U nplanned" in the Approach Document, lost words in CP26/37 and PS26/13), so the pinned readings
# fail; a test that reads an FCA PDF on an older poppler fails with this reason instead.
MIN_POPPLER = (26, 0)


@functools.cache
def poppler_version():
    try:
        out = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True).stderr
    except FileNotFoundError:
        return None
    m = re.search(r"version (\d+)\.(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _check_poppler(p):
    import pytest

    if "fca_guidance" not in p.parts:
        return
    v = poppler_version()
    if v is not None and v < MIN_POPPLER:
        pytest.fail(f"poppler {v[0]}.{v[1]} is older than {MIN_POPPLER[0]}.{MIN_POPPLER[1]}: the FCA readings are "
                    "verified against a current poppler (brew install poppler, or conda-forge)")


def require(*paths):
    """Skip the running test (naming the file) when any of `paths` is absent; else return the first path."""
    import pytest

    for p in paths:
        p = Path(p)
        if not p.exists():
            pytest.skip(f"licensed fixture {p.name} not present; fetch it into {p.parent}/ (see its README.md)")
        _check_poppler(p)
    return Path(paths[0]) if paths else None


def skip_if_module_pdfs_missing(module, fixtures_dir):
    """Skip when the test module holds a module-level `Path` to a .pdf inside `fixtures_dir` that is absent."""
    fixtures_dir = Path(fixtures_dir)
    for value in vars(module).values():
        if isinstance(value, Path) and value.suffix == ".pdf" and fixtures_dir in value.parents:
            require(value)
