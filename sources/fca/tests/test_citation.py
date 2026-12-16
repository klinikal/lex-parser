"""Citation -> chapter_id derivation, table-driven against citations
confirmed live 2026-09-08, plus edge cases."""

import pytest

from sources.fca.citation import UnparsableCitation, derive_chapter_id, sourcebook_of


@pytest.mark.parametrize(
    "citation,expected_chapter_id,expected_provision_name",
    [
        ("COBS 4.12A.1", "cobs4", "COBS 4.12A.1"),
        ("PRIN 1.1.1", "prin1", "PRIN 1.1.1"),
        ("SYSC 4.1.1", "sysc4", "SYSC 4.1.1"),
        ("COBS 9A.2.1", "cobs9a", "COBS 9A.2.1"),
        ("cobs 4.12a.1", "cobs4", "COBS 4.12A.1"),  # lowercase input normalizes
        ("PRIN 1", "prin1", "PRIN 1"),  # chapter only, no section/paragraph
    ],
)
def test_derive_chapter_id(citation, expected_chapter_id, expected_provision_name):
    chapter_id, provision_name = derive_chapter_id(citation)
    assert chapter_id == expected_chapter_id
    assert provision_name == expected_provision_name


def test_derive_chapter_id_rejects_unparsable():
    with pytest.raises(UnparsableCitation):
        derive_chapter_id("not a citation")


def test_sourcebook_of():
    assert sourcebook_of("cobs4") == "cobs"
    assert sourcebook_of("cobs9a") == "cobs"
    assert sourcebook_of("prin1") == "prin"
