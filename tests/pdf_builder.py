"""Tiny synthetic PDFs for testing positional extraction (common/narrative_pdf.py).

Hand-built content streams, no publisher text: the structural and error-path
behaviour of the extractor is tested here, the real-document behaviour against
the committed fixture PDFs. Every page is Helvetica text placed with an absolute
text matrix, so what a test asserts is exactly what the stream says.
"""

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def text(x, y, size, string, *, tj=False):
    """One text object. `tj=True` shows it through a TJ array (with a kern
    value between the characters) instead of a plain Tj."""
    shown = ("[" + " -5 ".join(f"({c})" for c in string) + "] TJ") if tj else f"({string}) Tj"
    return f"BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm {shown} ET\n"


def artifact_page_number(number, size=8):
    return (
        "/Artifact <</Type /Pagination /Subtype /Footer>> BDC\n"
        f"BT /F1 {size} Tf 1 0 0 1 300 40 Tm ({number}) Tj ET\nEMC\n"
    )


def page(body=(), footer=(), number="1", scale=1.0, artifact=True, leading=""):
    """The content stream of one page.

    body    [(y, string)] body lines at body size, or (y, string, "marker N") —
            see `marker`.
    footer  [(y, string)] footnote lines at footnote size.
    """
    out = [leading]
    for item in body:
        y, string = item[0], item[1]
        out.append(text(72, y, 12 * scale, string))
    for item in footer:
        y, string = item[0], item[1]
        out.append(text(79, y, 8 * scale, string))
    if artifact:
        out.append(artifact_page_number(number, 8 * scale))
    return "".join(out)


def marker(x, y, n, scale=1.0, tj=False):
    """A superscript-sized number (5pt), body-side or footer-side by its y."""
    return text(x, y, 5 * scale, str(n), tj=tj)


def make_pdf(path, pages):
    writer = PdfWriter()
    for content in pages:
        pg = writer.add_blank_page(612, 792)
        font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }))
        pg[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        stream = DecodedStreamObject()
        stream.set_data(content.encode("latin-1"))
        pg[NameObject("/Contents")] = writer._add_object(stream)
    with open(path, "wb") as handle:
        writer.write(handle)
    return path
