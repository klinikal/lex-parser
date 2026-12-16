"""The envelope and provision shapes — pure data, no I/O."""

from gateway.schema import response


def test_response_always_has_all_seven_keys():
    result = response("ok")
    assert set(result) == {
        "status", "source", "provisions", "document", "result", "error", "hint"
    }


def test_provisions_is_always_a_list_so_a_consumer_can_iterate_it():
    assert response("not_found")["provisions"] == []
    assert response("ok", provisions=[{"id": "x"}], document={"a": 1}, result={"n": 1}, hint="h")["provisions"] == [{"id": "x"}]


def test_a_provision_has_the_six_universal_fields_and_keeps_extras():
    from gateway.schema import provision

    p = provision("eu", "mica", "006.001", "Article 6(1)", "Some text.")
    assert p == {"source": "eu", "document_id": "mica", "id": "006.001", "label": "Article 6(1)", "text": "Some text.", "url": None}
    assert provision("uk", "d", "i", "l", "t", snippet="**t**")["snippet"] == "**t**"  # search adds a snippet
