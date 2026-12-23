"""The gateway serves the `figures` entry on the unit that holds the diagram, and on no other."""

from gateway.adapters import guidance

NOTE = "Diagram not reproduced here; description written by lex-parser, not the FCA. See the PDF."
ENTRY = {"caption": "Figure 1: a chart", "pdf_page": 3, "reproduced": False, "description": "A chart.", "note": NOTE,
         "source_url": "https://example.test/x.pdf#page=3"}


def test_a_unit_with_a_figures_entry_carries_it_and_the_others_have_no_such_key(monkeypatch):
    data = {
        "document": {"issuer": "FCA", "reference": "X1", "doc_type": "finalised_guidance", "legal_weight": "non_binding_guidance",
                     "lifecycle": {"status": "published"}, "source_url": "https://example.test/x.pdf"},
        "articles": [{"id": "s1", "title": "", "label": "Chapter 1", "paragraphs": [
            {"id": "p1.1", "label": "paragraph 1.1", "text": "See the figure. Figure 1: a chart", "figures": [ENTRY]},
            {"id": "p1.2", "label": "paragraph 1.2", "text": "Next."}]}],
    }
    monkeypatch.setattr(guidance, "document", lambda document_id: data)
    units = {u["id"]: u for u in guidance.provisions("fca-x1")}
    assert units["p1.1"]["figures"] == [ENTRY] and "figures" not in units["p1.2"]
    assert "A chart." not in units["p1.1"]["text"]
