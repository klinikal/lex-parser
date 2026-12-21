"""Retained EU law (`eur/` ids, e.g. UK GDPR eur/2016/679): the body is <EUBody> and the
printed number carries its noun ("Article 6"). Both were once silently dropped or doubled."""

from sources.uk.export import to_json
from sources.uk.resolve import resolve

# Real UK GDPR Article 6(1)(a) markup, trimmed.
XML = """<?xml version="1.0" encoding="utf-8"?>
<Legislation xmlns="http://www.legislation.gov.uk/namespaces/legislation" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dct="http://purl.org/dc/terms/" xmlns:ukm="http://www.legislation.gov.uk/namespaces/metadata" DocumentURI="http://www.legislation.gov.uk/eur/2016/679" IdURI="http://www.legislation.gov.uk/id/eur/2016/679">
<ukm:Metadata><dc:identifier>http://www.legislation.gov.uk/eur/2016/679</dc:identifier><dc:title>UK GDPR</dc:title><dct:valid>2026-01-01</dct:valid></ukm:Metadata>
<EURetained><EUBody><EUChapter><EUSection><P1group><Title>Lawfulness of processing</Title>
<P1 DocumentURI="http://www.legislation.gov.uk/eur/2016/679/article/6" IdURI="http://www.legislation.gov.uk/id/eur/2016/679/article/6" id="article-6"><Pnumber>Article 6</Pnumber><P1para>
<P2 DocumentURI="http://www.legislation.gov.uk/eur/2016/679/article/6/1" IdURI="http://www.legislation.gov.uk/id/eur/2016/679/article/6/1" id="article-6-1"><Pnumber PuncAfter=".">1</Pnumber><P2para><Text>Processing shall be lawful only if:</Text>
<P3 DocumentURI="http://www.legislation.gov.uk/eur/2016/679/article/6/1/a" IdURI="http://www.legislation.gov.uk/id/eur/2016/679/article/6/1/a" id="article-6-1-a"><Pnumber PuncBefore="(" PuncAfter=")">a</Pnumber><P3para><Text>the data subject has given consent;</Text></P3para></P3>
</P2para></P2></P1para></P1></P1group></EUSection></EUChapter></EUBody></EURetained></Legislation>"""


def test_eur_ids_resolve_to_the_uk_source():
    assert resolve("eur/2016/679") == ("https://www.legislation.gov.uk/eur/2016/679/data.xml", "eur-2016-679")
    assert resolve("https://www.legislation.gov.uk/eur/2016/679/article/6")[1] == "eur-2016-679"


def test_eubody_articles_keep_the_printed_label_and_a_bare_number(tmp_path):
    path = tmp_path / "eur-2016-679.xml"
    path.write_text(XML, encoding="utf-8")
    article = to_json(path)["articles"][0]
    assert (article["number"], article["label"]) == ("6", "Article 6")
    assert article["paragraphs"][0]["label"] == "Article 6(1)"
    assert article["paragraphs"][0]["points"][0]["label"] == "Article 6(1)(a)"
