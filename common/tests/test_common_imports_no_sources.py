"""common/ is jurisdiction-neutral: importing its gate module must not pull in sources/."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_common_invariants_imports_no_source_package_and_old_names_resolve():
    code = "import sys, common.invariants; print([m for m in sys.modules if m == 'sources' or m.startswith('sources.')])"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]", result.stdout
    # The old names still resolve, lazily, to the per-source gates.
    from common.invariants import check_ca_document, check_nl_document, check_se_document, check_uk_document
    from sources.ca.invariants import check_ca_document as ca
    from sources.nl.invariants import check_nl_document as nl
    from sources.se.invariants import check_se_document as se
    from sources.uk.invariants import check_uk_document as uk

    assert (check_uk_document, check_se_document, check_ca_document, check_nl_document) == (uk, se, ca, nl)
