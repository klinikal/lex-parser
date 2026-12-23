"""common/ is jurisdiction-neutral: importing its gate module must not pull in sources/."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_common_invariants_loads_no_source_package():
    code = "import sys, common.invariants; print([m for m in sys.modules if m == 'sources' or m.startswith('sources.')])"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]", result.stdout
