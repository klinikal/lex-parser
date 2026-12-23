"""Download a EUR-Lex document (HTML + PDF) by CELEX number.

EUR-Lex's AWS WAF issues a JS challenge (HTTP 202, x-amzn-waf-action:
challenge, empty body) that a spoofed User-Agent no longer solves as of
2026-09-04 - see GitHub issue #1. Only a real browser engine solves it:
Playwright drives headless Chromium, which resolves the challenge
automatically and gets a 200 on the second request to the same URL -
confirmed live against MiCA on 2026-09-04.
"""

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from common.atomic import write_bytes_atomic
from common.fetching import BadPayload, check_html, check_pdf, with_retry
from common.paths import SOURCE_DIR

HTML_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{celex}"
PDF_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:{celex}"
NAV_TIMEOUT_MS = 30_000
DOWNLOAD_TIMEOUT_MS = 5_000
_RETRY_DELAY_S = 5.0


class FetchBlocked(Exception):
    """The WAF challenge never resolved to a 200 within the timeout.
    Retryable - must never be treated as "document doesn't exist"."""


class FetchUnavailable(FetchBlocked):
    """EUR-Lex answered 200 but with something other than the document (its
    "temporarily not fully available" home page during an outage, or a
    consolidated version that does not exist). Retryable like FetchBlocked;
    kept distinct so the cause is legible. Nothing is written to disk."""


class FetchNotFound(Exception):
    """EUR-Lex returned 404 - bad CELEX, or no English-language OJ text."""


_OUTAGE_MARKER = "temporarily not fully available"


def check_html_is_document(body: bytes, url: str = ""):
    """Raise FetchUnavailable unless body is a EUR-Lex document page.

    A real legislative HTML text always carries `id="art_N"` article divs.
    During an outage EUR-Lex serves its 6 MB home page with HTTP 200 for every
    URL, which would otherwise be saved as the "source document" and parsed
    into an empty result.
    """
    text = body.decode("utf-8", errors="replace")
    if _OUTAGE_MARKER in text:
        raise FetchUnavailable(f"EUR-Lex outage banner served instead of the document for {url}")
    if 'id="art_' not in text:
        raise FetchUnavailable(f"no article divs (id=\"art_...\") in the page served for {url}")
    try:
        check_html(body, url)  # a page cut off before its closing tag
    except BadPayload as error:
        raise FetchUnavailable(str(error)) from error


def check_pdf_is_pdf(body: bytes, url: str = ""):
    try:
        check_pdf(body, url)  # %PDF header and an %%EOF trailer: a cut-off download has neither
    except BadPayload as error:
        raise FetchUnavailable(str(error)) from error


def _fetch_url(page, url, dest_path, validate=None):
    """Fetch url and write its bytes to dest_path.

    A PDF response often gets intercepted by Chromium as a browser download
    (no in-page PDF viewer) rather than an in-page navigation - page.goto()
    then raises "Download is starting" even though the fetch succeeded.
    That's a success path, not a failure. The "download" event can arrive a
    moment after goto()'s exception (confirmed live against CELEX
    32015L2366's PDF on 2026-09-04: a plain page.on("download", ...)
    listener registered before goto() did NOT see the event by the time the
    exception propagated), so on the error path we give it a short bounded
    wait via wait_for_event() rather than assuming it already fired. Only
    when goto() raises AND no download shows up within that wait is it a
    genuine FetchBlocked. wait_for_event() is only reached on the error
    path, so a normal successful navigation (e.g. the HTML fetch) never
    pays this extra wait.
    """
    responses = []
    downloads = []
    page.on("response", lambda r: responses.append(r) if r.url == url else None)
    page.on("download", lambda d: downloads.append(d))

    try:
        page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="networkidle")
        goto_error = None
    except PlaywrightError as e:
        goto_error = e

    if goto_error is not None:
        if not downloads:
            try:
                downloads.append(page.wait_for_event("download", timeout=DOWNLOAD_TIMEOUT_MS))
            except PlaywrightError:
                raise FetchBlocked(f"navigation error for {url}: {goto_error}") from goto_error
        if validate is None:
            downloads[-1].save_as(dest_path)
            return
        tmp = dest_path.with_name(dest_path.name + ".part")
        try:
            downloads[-1].save_as(tmp)
            validate(tmp.read_bytes(), url)
            tmp.replace(dest_path)
        finally:
            tmp.unlink(missing_ok=True)  # whatever went wrong, no .part is left behind
        return

    matching = [r for r in responses if r.url == url]
    if not matching:
        raise FetchBlocked(f"no response captured for {url}")

    final = matching[-1]
    if final.status == 404:
        raise FetchNotFound(f"404 for {url}")
    if final.status != 200:
        raise FetchBlocked(f"final status {final.status} for {url}, expected 200 (WAF challenge unresolved)")
    body = final.body()
    if validate is not None:
        validate(body, url)
    write_bytes_atomic(dest_path, body)


def _validate_cached(path, check):
    try:
        check(path.read_bytes(), path.name)
    except FetchUnavailable as error:
        raise FetchUnavailable(f"cached {path.name} is not trusted: {error}; delete it to download it again") from error


def _fetch_pair(celex, html_path, pdf_path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            _fetch_url(page, HTML_URL.format(celex=celex), html_path, check_html_is_document)
            try:
                _fetch_url(page, PDF_URL.format(celex=celex), pdf_path, check_pdf_is_pdf)
            except Exception:
                # The pair is all-or-nothing: an HTML left without its PDF
                # would be a half-fetched document sitting in the source dir.
                html_path.unlink(missing_ok=True)
                raise
        finally:
            browser.close()


def fetch(celex: str) -> tuple:
    """Return the cached (html, pdf) pair, downloading it first if absent.

    A WAF challenge that does not clear or an outage page (FetchBlocked, documented as retryable) is tried
    again once after a pause; a 404 never is. A cached file that fails its check is refused, not trusted."""
    html_path = SOURCE_DIR / f"{celex}.html"
    pdf_path = SOURCE_DIR / f"{celex}.pdf"
    if html_path.exists() and pdf_path.exists():
        _validate_cached(html_path, check_html_is_document)
        _validate_cached(pdf_path, check_pdf_is_pdf)
        return html_path, pdf_path

    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    with_retry(
        lambda: _fetch_pair(celex, html_path, pdf_path),
        attempts=2,
        base_delay=_RETRY_DELAY_S,
        retry_on=lambda error: isinstance(error, FetchBlocked),
    )
    return html_path, pdf_path
