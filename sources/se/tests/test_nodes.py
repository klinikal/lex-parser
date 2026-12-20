"""Text extraction from lagen.nu nodes."""

from sources.se.nodes import node_text


def test_stray_tamil_sign_is_read_back_as_the_en_dash():
    # lagen.nu's PDF extraction put U+0BC5 where FFFS 2015:10 has "3\u20138 \u00a7\u00a7".
    node = {"text": ["Bestammelserna i 3\u0bc58 \u00a7\u00a7", {"text": "andra\u0bc5fjarde"}]}
    assert node_text(node) == "Bestammelserna i 3\u20138 \u00a7\u00a7 andra\u2013fjarde"
