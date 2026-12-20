"""Reference resolution, and — more importantly — what it must NOT claim.

gateway/registry.py's detect() asks each adapter in turn and takes the first that
claims a reference, so a Swedish resolver that over-claims would silently
hijack EU, UK or FCA lookups. Both directions are asserted here and again in
tests/test_lex_registry.py.
"""

import pytest

from sources.se.resolve import UnresolvableReference, pinpoint, resolve, slug


@pytest.mark.parametrize(
    "reference,expected",
    [
        ("2017:630", "2017:630"),
        ("SFS 2017:630", "2017:630"),
        ("sfs 2017:630", "2017:630"),
        ("Lag (2017:630) om åtgärder mot penningtvätt", "2017:630"),
        ("https://lagen.nu/2017:630", "2017:630"),
        ("FFFS 2017:2", "fffs/2017:2"),
        ("fffs 2017:2", "fffs/2017:2"),
        ("fffs/2017:2", "fffs/2017:2"),
        ("https://lagen.nu/fffs/2017:2", "fffs/2017:2"),
        ("3 kap. 5 § lagen (2004:297)", "2004:297"),
    ],
)
def test_resolves_swedish_references(reference, expected):
    assert resolve(reference)[0] == expected


@pytest.mark.parametrize(
    "reference",
    [
        "Regulation (EU) 2023/1114",
        "32023R1114",
        "Directive (EU) 2015/2366",
        "uksi/2017/752",
        "ukpga/2000/8",
        "https://www.legislation.gov.uk/uksi/2017/752",
        "COBS 4.12A.1",
        "SYSC 4.1.1",
        "MiCA",
        "",
        "   ",
    ],
)
def test_refuses_other_sources_references(reference):
    """A false claim here breaks another source, not this one."""
    with pytest.raises(UnresolvableReference):
        resolve(reference)


def test_year_is_bounded():
    """A bare colon-number that isn't a plausible year must not resolve --
    otherwise ratios and times start looking like statutes."""
    for reference in ("9999:1", "12:30", "1:2"):
        with pytest.raises(UnresolvableReference):
            resolve(reference)


@pytest.mark.parametrize(
    "reference,expected",
    [
        ("1 kap. 1 § lag (2017:630)", "1 kap. 1 §"),
        ("3 kap. 8 a § lagen (2017:630)", "3 kap. 8 a §"),
        ("3 kap. 8 A § lagen (2017:630)", "3 kap. 8 a §"),
        ("5 § lag (2004:297)", "5 §"),
        ("lag (2017:630)", None),
    ],
)
def test_pinpoint(reference, expected):
    assert pinpoint(reference) == expected


def test_slug_separates_the_two_series():
    """'2017:2' as a statute and 'fffs/2017:2' as a regulation are different
    documents and must never share an output filename."""
    assert slug("2017:630") == "sfs-2017-630"
    assert slug("fffs/2017:2") == "fffs-2017-2"
    assert slug("2017:2") != slug("fffs/2017:2")
