"""common/sections.py: a running "Page N of M" footer is page furniture, not a contents entry."""

from common import sections


class _Page:
    def __init__(self, text):
        self._t = text

    def extract_text(self):
        return self._t


class _Reader:
    def __init__(self, pages):
        self.pages = [_Page(p) for p in pages]


def test_footer_lines_ending_in_a_page_number_are_not_contents_entries():
    contents = ("Contents\n1 Introduction 3\n2 Background 4\n3 Scope 5\n"
                "Financial Conduct Authority   Page 2 of 27")
    body = "1 Introduction\n1.1 Some text.\nFinancial Conduct Authority   Page 3 of 27"
    entries = sections._contents(_Reader(["Cover", contents, body]), 3)
    assert [t for _, t in entries] == ["1 Introduction 3", "2 Background 4", "3 Scope 5"]


def test_a_real_entry_that_merely_ends_in_a_number_is_still_an_entry():
    entries = sections._contents(_Reader(["Contents\nAnnex 1 Questions 41\nSchedule 2 Part 12"]), 2)
    assert [t for _, t in entries] == ["Annex 1 Questions 41", "Schedule 2 Part 12"]
