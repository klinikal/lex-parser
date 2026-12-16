"""Titles an ESMA document's contents page words differently from its printed heading (independent title -> printed title).

common/sections.py compares titles exactly; a pair is declared here, with the reason, or it is a different section.
Read by scripts/ingest_guidance.py and by the document's committed test, so the CLI and the test cannot disagree."""

SECTION_TITLE_VARIANTS = {
    "esma75-453128700-1263": {
        # the contents page's 6.4 entry reads, in pypdf, with a wrapped fragment in front ("experience in the regulated fina
        # nce industry."), which is not part of the printed heading (it is the end of the line above it)
        "experience in the regulated fina nce industry. F&P assessment where criminal proceedings are on-going":
        "F&P assessment where criminal proceedings are on-going",
    },
}
