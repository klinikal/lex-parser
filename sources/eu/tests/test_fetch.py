"""fetch.py tests use a fake Playwright harness - no real browser launch,
no live network. The one live-network smoke test is opt-in (see bottom).
"""

import os

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

import sources.eu.fetch as fetch_module
from sources.eu.fetch import HTML_URL, PDF_URL, FetchBlocked, FetchNotFound, FetchUnavailable, fetch


DOC_HTML = b'<html><div id="art_1"><p>Article 1</p></div></html>'


class FakeResponse:
    def __init__(self, url, status, body):
        self.url = url
        self.status = status
        self._body = body

    def body(self):
        return self._body


class FakeDownload:
    """Stand-in for Playwright's Download object, returned via a "download"
    event when Chromium intercepts a response (e.g. a PDF) as a browser
    download instead of an in-page navigation."""

    def __init__(self, body):
        self._body = body

    def save_as(self, path):
        path.write_bytes(self._body)


class FakePage:
    def __init__(self, responses_by_url, downloads_by_url=None):
        self._responses_by_url = responses_by_url
        self._downloads_by_url = downloads_by_url or {}
        self._listeners = []
        self._pending_download_url = None

    def on(self, event, handler):
        if event == "response":
            self._listeners.append(handler)
        # deliberately ignore "download" listeners here: this fake models
        # the real race we hit live, where the download event did not reach
        # a plain page.on("download", ...) listener by the time goto()'s
        # exception propagated - forcing reliance on wait_for_event() below.

    def goto(self, url, timeout=None, wait_until=None):
        if url in self._downloads_by_url:
            self._pending_download_url = url
            raise PlaywrightError("Page.goto: Download is starting")
        for response in self._responses_by_url.get(url, []):
            for handler in self._listeners:
                handler(response)

    def wait_for_event(self, event, timeout=None):
        if event == "download" and self._pending_download_url in self._downloads_by_url:
            return self._downloads_by_url[self._pending_download_url]
        raise PlaywrightTimeoutError(f'Timeout waiting for event "{event}"')


class FakeBrowser:
    def __init__(self, page):
        self._page = page

    def new_page(self):
        return self._page

    def close(self):
        pass


class FakeChromium:
    def __init__(self, browser):
        self._browser = browser

    def launch(self):
        return self._browser


class FakePlaywright:
    def __init__(self, browser):
        self.chromium = FakeChromium(browser)


class FakePlaywrightContext:
    def __init__(self, browser):
        self._browser = browser

    def __enter__(self):
        return FakePlaywright(self._browser)

    def __exit__(self, *args):
        return False


def make_fake_sync_playwright(responses_by_url, downloads_by_url=None):
    page = FakePage(responses_by_url, downloads_by_url)
    browser = FakeBrowser(page)

    def fake_sync_playwright():
        return FakePlaywrightContext(browser)

    return fake_sync_playwright


class FakePageRaisingOnGoto:
    def on(self, event, handler):
        pass

    def goto(self, url, timeout=None, wait_until=None):
        raise PlaywrightTimeoutError("Timeout 30000ms exceeded waiting for networkidle")

    def wait_for_event(self, event, timeout=None):
        raise PlaywrightTimeoutError(f'Timeout waiting for event "{event}"')


def make_fake_sync_playwright_raising_on_goto():
    page = FakePageRaisingOnGoto()
    browser = FakeBrowser(page)

    def fake_sync_playwright():
        return FakePlaywrightContext(browser)

    return fake_sync_playwright


def test_fetch_writes_html_and_pdf_after_challenge_resolves(tmp_path, monkeypatch):
    celex = "39999R9999"
    html_url = HTML_URL.format(celex=celex)
    pdf_url = PDF_URL.format(celex=celex)
    responses = {
        html_url: [FakeResponse(html_url, 202, b""), FakeResponse(html_url, 200, DOC_HTML)],
        pdf_url: [FakeResponse(pdf_url, 200, b"%PDF-1.4 fake %%EOF")],
    }
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    html_path, pdf_path = fetch(celex)

    assert html_path == tmp_path / f"{celex}.html"
    assert html_path.read_bytes() == DOC_HTML
    assert pdf_path.read_bytes() == b"%PDF-1.4 fake %%EOF"


def test_fetch_raises_blocked_when_challenge_never_resolves(tmp_path, monkeypatch):
    celex = "39999R9998"
    html_url = HTML_URL.format(celex=celex)
    responses = {html_url: [FakeResponse(html_url, 202, b"")]}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchBlocked):
        fetch(celex)


def test_fetch_raises_not_found_on_404(tmp_path, monkeypatch):
    celex = "39999R9997"
    html_url = HTML_URL.format(celex=celex)
    responses = {html_url: [FakeResponse(html_url, 404, b"")]}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchNotFound):
        fetch(celex)


def test_fetch_writes_pdf_via_download_when_chromium_intercepts_it(tmp_path, monkeypatch):
    # Chromium sometimes treats a PDF response as a browser download rather
    # than an in-page navigation - page.goto() raises "Download is starting"
    # even though the fetch succeeded. That must be treated as success, not
    # FetchBlocked (confirmed live against CELEX 32015L2366's PDF).
    celex = "39999R9993"
    html_url = HTML_URL.format(celex=celex)
    pdf_url = PDF_URL.format(celex=celex)
    responses = {html_url: [FakeResponse(html_url, 200, DOC_HTML)]}
    downloads = {pdf_url: FakeDownload(b"%PDF-1.4 real-download %%EOF")}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses, downloads))

    html_path, pdf_path = fetch(celex)

    assert html_path.read_bytes() == DOC_HTML
    assert pdf_path.read_bytes() == b"%PDF-1.4 real-download %%EOF"


def test_fetch_raises_blocked_when_goto_raises_playwright_error(tmp_path, monkeypatch):
    celex = "39999R9995"
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright_raising_on_goto())

    with pytest.raises(FetchBlocked):
        fetch(celex)


def test_fetch_skips_download_if_files_already_exist(tmp_path, monkeypatch):
    celex = "39999R9996"
    (tmp_path / f"{celex}.html").write_bytes(DOC_HTML)
    (tmp_path / f"{celex}.pdf").write_bytes(b"%PDF-1.4 cached %%EOF")
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)

    def boom():
        raise AssertionError("sync_playwright must not be called when both files are cached")

    monkeypatch.setattr(fetch_module, "sync_playwright", boom)

    html_path, pdf_path = fetch(celex)

    assert html_path.read_bytes() == DOC_HTML
    assert pdf_path.read_bytes() == b"%PDF-1.4 cached %%EOF"


def test_a_truncated_cached_pair_is_refused_not_trusted(tmp_path, monkeypatch):
    celex = "39999R9995"
    (tmp_path / f"{celex}.html").write_bytes(b'<html><div id="art_1"><p>cut off here')
    (tmp_path / f"{celex}.pdf").write_bytes(b"%PDF-1.4 cached %%EOF")
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", lambda: pytest.fail("a cached pair is never re-fetched silently"))
    with pytest.raises(FetchUnavailable, match="not trusted.*delete it"):
        fetch(celex)


@pytest.mark.skipif(
    not os.environ.get("LEXPARSER_LIVE_FETCH_TEST"),
    reason="live network + real browser test, opt-in via LEXPARSER_LIVE_FETCH_TEST=1",
)
def test_fetch_live_against_real_eurlex(tmp_path, monkeypatch):
    # Guards against the WAF changing again silently, the way issue #1 arose.
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    html_path, pdf_path = fetch("32023R1114")  # MiCA
    assert html_path.stat().st_size > 100_000
    assert pdf_path.stat().st_size > 100_000


# --- outage / non-document pages: EUR-Lex answers 200 with its home page ---


def test_fetch_raises_unavailable_on_outage_banner_and_writes_nothing(tmp_path, monkeypatch):
    celex = "39999R9990"
    html_url = HTML_URL.format(celex=celex)
    home = b"<html><body>EUR-Lex is temporarily not fully available.</body></html>"
    responses = {html_url: [FakeResponse(html_url, 200, home)]}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchUnavailable, match="outage"):
        fetch(celex)
    assert list(tmp_path.iterdir()) == []


def test_fetch_raises_unavailable_on_page_without_article_divs(tmp_path, monkeypatch):
    celex = "39999R9989"
    html_url = HTML_URL.format(celex=celex)
    responses = {html_url: [FakeResponse(html_url, 200, b"<html><body>some other page</body></html>")]}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchUnavailable, match="art_"):
        fetch(celex)
    assert list(tmp_path.iterdir()) == []


def test_fetch_removes_the_html_when_the_pdf_fails(tmp_path, monkeypatch):
    celex = "39999R9988"
    html_url, pdf_url = HTML_URL.format(celex=celex), PDF_URL.format(celex=celex)
    responses = {
        html_url: [FakeResponse(html_url, 200, DOC_HTML)],
        pdf_url: [FakeResponse(pdf_url, 200, b"<html>not a pdf</html>")],
    }
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchUnavailable, match="not a PDF"):
        fetch(celex)
    assert list(tmp_path.iterdir()) == []


def test_fetch_unavailable_is_retryable_blocked():
    assert issubclass(FetchUnavailable, FetchBlocked)


def test_fetch_raises_unavailable_when_pdf_is_not_a_pdf(tmp_path, monkeypatch):
    celex = "39999R9988"
    html_url = HTML_URL.format(celex=celex)
    pdf_url = PDF_URL.format(celex=celex)
    responses = {
        html_url: [FakeResponse(html_url, 200, DOC_HTML)],
        pdf_url: [FakeResponse(pdf_url, 200, b"<html>home page</html>")],
    }
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses))

    with pytest.raises(FetchUnavailable):
        fetch(celex)
    assert not (tmp_path / f"{celex}.pdf").exists()


def test_fetch_rejects_downloaded_non_pdf_and_removes_partial(tmp_path, monkeypatch):
    celex = "39999R9987"
    html_url = HTML_URL.format(celex=celex)
    pdf_url = PDF_URL.format(celex=celex)
    responses = {html_url: [FakeResponse(html_url, 200, DOC_HTML)]}
    downloads = {pdf_url: FakeDownload(b"<html>home page</html>")}
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    monkeypatch.setattr(fetch_module, "sync_playwright", make_fake_sync_playwright(responses, downloads))

    with pytest.raises(FetchUnavailable):
        fetch(celex)
    assert not (tmp_path / f"{celex}.pdf").exists()
    assert not (tmp_path / f"{celex}.pdf.part").exists()


def test_a_blocked_fetch_is_retried_once_and_a_404_is_not(tmp_path, monkeypatch):
    from sources.eu.fetch import FetchBlocked, FetchNotFound

    celex = "39999R9990"
    monkeypatch.setattr(fetch_module, "SOURCE_DIR", tmp_path)
    naps = []
    monkeypatch.setattr("common.fetching.time.sleep", naps.append)
    attempts = []

    def pair(celex_, html_path, pdf_path):
        attempts.append(1)
        if len(attempts) == 1:
            raise FetchBlocked("challenge unresolved")
        html_path.write_bytes(DOC_HTML)
        pdf_path.write_bytes(b"%PDF-1.4 x %%EOF")

    monkeypatch.setattr(fetch_module, "_fetch_pair", pair)
    html_path, _pdf = fetch(celex)
    assert len(attempts) == 2 and naps == [fetch_module._RETRY_DELAY_S] and html_path.read_bytes() == DOC_HTML

    attempts.clear()
    naps.clear()
    (tmp_path / f"{celex}.html").unlink()
    (tmp_path / f"{celex}.pdf").unlink()

    def not_found(celex_, html_path, pdf_path):
        attempts.append(1)
        raise FetchNotFound("404")

    monkeypatch.setattr(fetch_module, "_fetch_pair", not_found)
    with pytest.raises(FetchNotFound):
        fetch(celex)
    assert len(attempts) == 1 and naps == []


def test_a_truncated_html_is_refused_before_it_is_written():
    from sources.eu.fetch import check_html_is_document

    with pytest.raises(FetchUnavailable, match="truncated"):
        check_html_is_document(b'<html><div id="art_1"><p>cut off')
    with pytest.raises(FetchUnavailable, match="truncated"):
        fetch_module.check_pdf_is_pdf(b"%PDF-1.4 cut off")
