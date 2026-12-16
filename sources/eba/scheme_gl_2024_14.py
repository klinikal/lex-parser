"""How EBA/GL/2024/14 (restrictive measures, all institutions) prints its structure.

Body region: pages 10-21 of the Final Report that holds both guidelines (chapters 1-4). Pages 1-9 are
the cover, summary, background and the title page; from page 22 on is the cost-benefit analysis and
consultation feedback, and from page 26 the second guideline (EBA/GL/2024/15).
"""

from common.narrative_pdf import PdfLayout
from sources.eba import scheme_restrictive_measures as shared

# Notes for EBA/GL/2024/14 and /15. One PDF holds both guidelines, so two registry entries read it over
# their own page ranges (one committed fixture, EBA-GL-2024-14-15.pdf; the fetch caches it once per slug).
# Chapters 1-3 number their paragraphs 1-8 and chapter 4 starts again at 1: chapter 4 is a restart heading
# and its numbered sections ("4.1", "4.1.1", "4.1.3.1") sit under it
# (NumberingScheme.numbered_under_restart), so paragraph ids are "chapter-4.p17". Lists are "a.", "a)",
# "(i)", "i)", "i." and the bullet that pypdf keeps; paragraph 17(a) of /15 prints an "a." list inside an
# "a." item (PointRule.nested_in). Footnote numbers in /14 start at 7 and /15's at 1.
#
# Footnote 4 of /15 is the last digit of "2022/25544." on a page that also says "Section 4.2.2". The
# unhinted extractor removes the wrong digit without failing, which only the second engine (poppler) saw, so
# it is a reviewed hint. A word wrapped inside brackets ("(whitelist-" / "ing)") is joined by a reviewed
# repair. The two definitions tables are served in print order inside the Definition(s) unit (flattened, as
# in GL/2019/02). Sections that open with a sub-section and hold no paragraph (/14 4.1.3; /15 4.2 and 4.3)
# are served as units named by their printed title (title_unit_levels=(2, 3)). Each document declares its
# printed headings (declared_sections, checked against poppler by a test) because the Final Report's
# contents page lists only the report's chapters.
LAYOUT = PdfLayout(
    first_page=10,
    last_page=21,
    header_patterns=shared.HEADER,
    header_lines_per_page=2,
    footnote_first=7,
    footnote_count=6,  # 7-12
    wrapped_hyphens=True,
    word_repairs=shared.WORD_REPAIRS,
)

SCHEME = shared.scheme(4, {"Definition": 2})
