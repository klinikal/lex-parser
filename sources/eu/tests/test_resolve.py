"""Pure resolution logic - no network, no fixtures needed."""

import pytest

from sources.eu.resolve import UnresolvableReference, resolve


@pytest.mark.parametrize(
    "reference_or_url, expected_celex",
    [
        # Bare CELEX, returned as-is.
        ("32023R1114", "32023R1114"),
        # ELI URLs: reg / dir / dec type segments.
        ("https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng", "32023R1114"),
        ("https://eur-lex.europa.eu/eli/dir/2015/2366/oj/eng", "32015L2366"),
        ("https://eur-lex.europa.eu/eli/dec/2015/2366/oj/eng", "32015D2366"),
        # legal-content URL with uri=CELEX:... query param.
        ("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32022R2554", "32022R2554"),
        ("https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A32016R0679", "32016R0679"),
        # Consolidated versions: sector 0, "-YYYYMMDD" suffix.
        ("02015L0849-20240709", "02015L0849-20240709"),
        ("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02015L0849-20240709", "02015L0849-20240709"),
        ("https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02015L0849-20240709&from=EN", "02015L0849-20240709"),
        ("https://eur-lex.europa.eu/eli/dir/2015/849/2024-07-09/eng", "02015L0849-20240709"),
        ("https://eur-lex.europa.eu/eli/reg/2023/1114/2024-12-30", "02023R1114-20241230"),
        # The original reference still means the original text.
        ("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32015L0849&from=EN", "32015L0849"),
        ("Directive (EU) 2015/849", "32015L0849"),
        # Statutory reference, new style: year/number, no "No".
        ("Regulation (EU) 2023/1114", "32023R1114"),
        ("Directive (EU) 2015/2366", "32015L2366"),
        # Statutory reference, old style: "No" + number/year.
        ("Regulation (EU) No 575/2013", "32013R0575"),
        ("Regulation (EC) No 575/2013", "32013R0575"),
        # Statutory reference, trailing-suffix style: year/number/origin,
        # with the origin AFTER the number rather than a leading
        # parenthetical — how essentially every directive up to ~2015 is
        # actually cited (GitHub issue #5). Not just pre-Lisbon: MiFID II
        # (2014/65/EU) uses this same trailing form.
        ("Directive 2009/110/EC", "32009L0110"),  # EMD2
        ("Directive 2014/65/EU", "32014L0065"),  # MiFID II
        ("Directive 2007/64/EC", "32007L0064"),  # PSD1
        ("Directive 2000/31/EC", "32000L0031"),  # E-Commerce Directive
    ],
)
def test_resolve_known_shapes(reference_or_url, expected_celex):
    assert resolve(reference_or_url) == expected_celex


def test_resolve_raises_on_garbage_input():
    with pytest.raises(UnresolvableReference):
        resolve("this is not a EUR-Lex reference at all")


def test_resolve_error_message_lists_supported_formats():
    with pytest.raises(UnresolvableReference, match="CELEX"):
        resolve("nonsense")
