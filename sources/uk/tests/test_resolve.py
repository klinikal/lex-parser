"""Pure string logic — no network. This is the agent-facing front door:
hand it whatever a human copied out of a browser and get a fetchable URL."""

import pytest

from sources.uk.resolve import UnresolvableReference, resolve

DATA_URL = "https://www.legislation.gov.uk/uksi/2017/752/data.xml"
SLUG = "uksi-2017-752"


@pytest.mark.parametrize("ref", [
    "https://www.legislation.gov.uk/uksi/2017/752",
    "http://www.legislation.gov.uk/uksi/2017/752",
    "https://legislation.gov.uk/uksi/2017/752",
    "www.legislation.gov.uk/uksi/2017/752",
    "www.legislation.gov.uk/uksi/2017/752#https://eur-lex.europa.eu/",
    "https://www.legislation.gov.uk/uksi/2017/752/",
    "uksi/2017/752",
])
def test_accepts_every_shape_a_human_might_paste(ref):
    assert resolve(ref) == (DATA_URL, SLUG)


@pytest.mark.parametrize("ref", [
    "https://www.legislation.gov.uk/uksi/2017/752/regulation/2",
    "https://www.legislation.gov.uk/uksi/2017/752/regulation/2/1",
    "https://www.legislation.gov.uk/uksi/2017/752/schedule/1",
])
def test_fragment_paths_resolve_to_the_whole_instrument(ref):
    """An agent that lands on a single regulation should still get the whole
    document — partial fetches would silently produce incomplete JSON."""
    assert resolve(ref) == (DATA_URL, SLUG)


def test_already_a_data_url():
    assert resolve(DATA_URL) == (DATA_URL, SLUG)


@pytest.mark.parametrize("ref,expected_slug", [
    ("ukpga/2000/8", "ukpga-2000-8"),
    ("uksi/2011/99", "uksi-2011-99"),
    ("asp/2010/8", "asp-2010-8"),
    ("nisr/2016/3", "nisr-2016-3"),
])
def test_other_document_classes(ref, expected_slug):
    url, slug = resolve(ref)
    assert slug == expected_slug
    assert url.endswith("/data.xml")


@pytest.mark.parametrize("ref", [
    "",
    "not a reference",
    "https://eur-lex.europa.eu/eli/reg/2023/1114/oj",
    "uksi/752",
    "https://[invalid",
    "https://legislation.gov.uk:bad/uksi/2017/752",
    "https://legislation.gov.uk/search?q=/uksi/2017/752",
    "https://legislation.gov.uk/#/uksi/2017/752/2020-01-01",
    "https://www.legislation.gov.uk/",
])
def test_rejects_what_it_cannot_resolve(ref):
    with pytest.raises(UnresolvableReference):
        resolve(ref)


@pytest.mark.parametrize("ref", [
    "https://amazon.co.uk/product/uksi/2017/752/reviews",
    "https://github.com/foo/nia/2016/3",
    "https://legislation.gov.uk.evil.com/uksi/2017/752",
    "ftp://www.legislation.gov.uk/uksi/2017/752",
    "//evil.com/uksi/2017/752",
])
def test_rejects_a_lookalike_url_from_another_host(ref):
    """The type/year/number pattern appearing inside an unrelated URL must not
    be treated as a legislation reference — resolving it would fetch a real
    instrument the caller never asked for."""
    with pytest.raises(UnresolvableReference):
        resolve(ref)


def test_accepts_a_protocol_relative_url_on_the_right_host():
    """A leading // is URL-shaped input, so it gets the same host check —
    but the host is legislation.gov.uk here, so it must still resolve."""
    assert resolve("//www.legislation.gov.uk/uksi/2017/752") == (DATA_URL, SLUG)


DATED_URL = "https://www.legislation.gov.uk/uksi/2017/752/2020-01-01/data.xml"
DATED_SLUG = "uksi-2017-752@2020-01-01"


@pytest.mark.parametrize("ref", [
    "https://www.legislation.gov.uk/uksi/2017/752/2020-01-01",
    "https://www.legislation.gov.uk/uksi/2017/752/2020-01-01/data.xml",
    "https://www.legislation.gov.uk/uksi/2017/752/regulation/2/2020-01-01",
    "https://legislation.gov.uk/uksi/2017/752/2020-01-01?view=plain#anchor",
    "uksi/2017/752@2020-01-01",
])
def test_a_date_in_the_reference_selects_that_version(ref):
    assert resolve(ref) == (DATED_URL, DATED_SLUG)


def test_date_argument_selects_that_version():
    assert resolve("uksi/2017/752", date="2020-01-01") == (DATED_URL, DATED_SLUG)


def test_matching_url_and_argument_dates_agree():
    assert resolve("uksi/2017/752@2020-01-01", date="2020-01-01") == (DATED_URL, DATED_SLUG)


def test_conflicting_dates_fail_loudly():
    with pytest.raises(UnresolvableReference):
        resolve("uksi/2017/752@2020-01-01", date="2021-01-01")


@pytest.mark.parametrize("bad", ["2020-13-01", "2020-02-30", "yesterday", "2020/01/01", "2099-01-01"])
def test_bad_or_future_dates_fail_loudly(bad):
    with pytest.raises(UnresolvableReference):
        resolve("uksi/2017/752", date=bad)


def test_undated_slug_has_no_at_sign():
    assert "@" not in resolve("uksi/2017/752")[1]


BASE_URL = "https://www.legislation.gov.uk/uksi/2017/752"


@pytest.mark.parametrize("tail", [
    "/regulation",
    "/regulation//5",
    "/regulation/5//",
    "/section/data.xml",
    "/section/1/section/2",
    "/article/2020-01-01",
    "/schedule/paragraph/1",
    "/schedule/1/paragraph",
    "/contents/1",
    "/introduction/regulation/5",
    "/regulation/5/2020-1-1",
    "/regulation/5/20200101",
    "/regulation/5/prospective",
    "/prospective",
    "/regulation/5/2020-01-01/2021-01-01",
    "/2020-01-01/2021-01-01",
    "/2020-01-01/regulation/5",
    "/nonsense",
    "/data.xml/2020-01-01",
    "/data.xml?version=enacted",
    "/regulation/5?version=enacted",
    "/?view=plain&version=enacted",
    "?unknown=value",
    "/2020-01-01;version=enacted",
])
def test_anything_after_the_id_that_is_not_a_known_shape_is_refused(tail):
    with pytest.raises(UnresolvableReference):
        resolve(BASE_URL + tail)


@pytest.mark.parametrize("tail", [
    "", "/", "/data.xml", "/contents", "/introduction", "/regulation/2",
    "/regulation/2/1", "/regulation/2A", "/schedule/1", "/schedule/1/paragraph/2",
    "?view=plain", "/?view=plain", "#/uksi/2011/99/2020-01-01",
    "/part/3/chapter/1/", "/regulation/2/1/a", "/contents/data.xml",
    "/regulation/2#anchor", "/regulation/2/data.xml",
])
def test_undated_shapes_resolve_to_the_current_instrument(tail):
    assert resolve(BASE_URL + tail) == (DATA_URL, SLUG)


@pytest.mark.parametrize("tail", ["/2020-01-01", "/2020-01-01/data.xml", "/regulation/5/2020-01-01"])
def test_one_trailing_date_selects_that_version(tail):
    assert resolve(BASE_URL + tail)[1] == f"{SLUG}@2020-01-01"
