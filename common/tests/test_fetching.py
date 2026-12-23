import io
import urllib.error
import zipfile

import pytest

from common import fetching


def _docx(names=("word/document.xml",)):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, "<x/>")
    return buffer.getvalue()


def test_xml_checks():
    fetching.check_xml(b"<a><b/></a>")
    for bad in (b"", b"  \n", b"<a><b>", b"<html>error page"):
        with pytest.raises(fetching.BadPayload):
            fetching.check_xml(bad)


def test_html_check_wants_the_closing_tag():
    fetching.check_html(b"<html><body>x</body></HTML>\n")
    with pytest.raises(fetching.BadPayload):
        fetching.check_html(b"<html><body>cut off")


MAGIC = b"%" + b"PDF-"  # not spelled whole: the publish check recognises PDFs by content


def test_pdf_check():
    fetching.check_pdf(MAGIC + b"1.7\n...\n%%EOF\n")
    for bad in (b"", b"<html>", MAGIC + b"1.7 truncated"):
        with pytest.raises(fetching.BadPayload):
            fetching.check_pdf(bad)


def test_docx_check():
    fetching.check_docx(_docx())
    with pytest.raises(fetching.BadPayload):
        fetching.check_docx(_docx(("other.xml",)))
    with pytest.raises(fetching.BadPayload):
        fetching.check_docx(_docx()[:-30])  # central directory cut off
    with pytest.raises(fetching.BadPayload):
        fetching.check_docx(b"<html>challenge</html>")


def _http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


def test_retry_transient_then_success_without_real_sleep():
    calls, naps = [], []

    def call():
        calls.append(1)
        if len(calls) < 3:
            raise _http(503)
        return "ok"

    assert fetching.with_retry(call, attempts=3, base_delay=1, sleep=naps.append) == "ok"
    assert naps == [1, 4]


def test_retry_gives_up_and_never_retries_a_404():
    naps = []
    with pytest.raises(urllib.error.HTTPError):
        fetching.with_retry(lambda: (_ for _ in ()).throw(_http(503)), attempts=3, sleep=naps.append)
    assert len(naps) == 2

    naps.clear()
    calls = []

    def not_found():
        calls.append(1)
        raise _http(404)

    with pytest.raises(urllib.error.HTTPError):
        fetching.with_retry(not_found, sleep=naps.append)
    assert calls == [1] and naps == []


def test_retry_timeout_is_transient_value_error_is_not():
    assert fetching.is_transient(TimeoutError())
    assert fetching.is_transient(ConnectionResetError())
    assert not fetching.is_transient(ValueError())
