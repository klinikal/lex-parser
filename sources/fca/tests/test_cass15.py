"""Against the real output/fca/cass/cass15.json cache (CASS 15, payment and
e-money safeguarding). Skips if CASS hasn't been synced."""

import re

from sources.fca.lookup import lookup
from sources.fca.tests.conftest import require_fca_chapter


def test_cass_15_2_1_is_the_core_safeguarding_rule():
    require_fca_chapter("cass15")
    provision = lookup("CASS 15.2.1")
    assert provision["ProvisionName"] == "CASS 15.2.1"
    assert provision["ProvisionType"] == "Rules"
    text = re.sub(r"<[^>]+>|&nbsp;", " ", provision["Content"])
    assert " ".join(text.split()).startswith("A safeguarding institution must, when holding relevant funds")
