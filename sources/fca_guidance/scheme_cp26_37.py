"""How CP26/37 (Senior Managers & Certification Regime Review: Phase 2, October 2026) prints its structure.

A tagged InDesign consultation paper in the CP26/36 template (heading colours `#691547` / `#8d5575`): no running head
(only a page number), a margin marker "1.1" per chapter-scoped paragraph. Body region: Chapters 1-7, PDF pages 3-40.
Not in the region, by declaration: the cover and contents (pp 1-2); Annex 1 (pp 41-42, the questions again, which are
served in chapters 3-5 as text); Annex 2, the cost benefit analysis (pp 43-59); Annex 3, the analytical tables (pp
60-66); Annex 4, the compatibility statement (pp 67-71); Annex 5, the abbreviations (pp 72-73); and Appendix 1, the
draft Handbook text (pp 74-429, its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figures 1-3 (pp 9, 14, 15) are timelines and a process chain: their text is left out and described. p9 is landscape.
    figures=(
        Figure(
            page=9,
            caption="Figure 1: SM&CR Review Timeline",
            area=(0.0, 100.0, 842.0, 545.0), lines=147,
            description=(
                "A timeline of eight stages in two rows of four, with a line joining the end of the first row to the start of "
                "the second. The stages are dated 2016 to 2021 (Application of SM&CR), December 2022 (SM&CR Review), March 2023 "
                "(Discussion Paper and Call for Evidence publications), July 2025 (Phase 1 Consultation Paper publications), "
                "April 2026 (Phase 1 Policy Statement publications), April 2026 (the Treasury's consultation response "
                "publication), May 2026 (FSM Bill introduced into Parliament) and October 2026 (Phase 2 Consultation Paper). "
                "Under each stage a box of bullets says what was published or done then, naming DP23/3, CP25/21, CP18/25, "
                "PS26/6, PS12/26, CP26/37 and CP14/26."),
        ),
        Figure(
            page=14,
            caption="Figure 2: Notification Process",
            area=(0.0, 562.0, 595.0, 648.0), lines=26,
            description=(
                "A row of five boxes joined by arrows, left to right: the firm assesses the SMF candidate's fitness and "
                "propriety and makes a suitability decision; the firm submits an SMF notification to the regulators via the FS "
                "Gateway; limited automated validations are conducted to prevent invalid submissions, for example of "
                "prohibited individuals; the notification becomes effective on the later of acknowledgement of receipt or the "
                "future effective date (this box is in bold); and the FS Register is automatically updated."),
        ),
        Figure(
            page=15,
            caption="Figure 3: Early Commencement Timeline",
            area=(0.0, 600.0, 595.0, 775.0), lines=17,
            description=(
                "A timeline in two columns under a calendar icon, headed \"1 month before commencement\" and \"Commencement\". "
                "The first column has one bullet: notifications future dated for post commencement can be submitted. "
                "The second has four: future dated notifications can take effect from this date; immediate notifications can "
                "be submitted and take effect; applications for notification functions can no longer be submitted; and in "
                "flight applications will continue to be determined."),
        ),
    ),
    first_page=3,
    last_page=40,
    # the tables (Table 3, the reporting thresholds, Table 4), read cell by cell; the figures (pp 9, 14, 15) are left as they were: another change describes them
    cell_order_pages=(5, 7, 19, 37,),
    header_patterns=(),
    has_running_head=False,
    footnote_first=1,
    footnote_count=0,
    block_starts=True,
    # reviewed against the PDF (1 candidate): "PR A" is two real tokens (a prescribed responsibility and its letter), not a kerning split
    not_splits=frozenset({"PR A"}),
    # p4: Table 1's left cell ("Senior Managers" / "Regime") is a vertically-centred label beside a tall bullet cell; read by
    # row its second line is spliced into the middle of the first row, so it is read in poppler's own block order
    # p15 holds Figure 3 (left out, see `figures`): the page was read as a table when its text was served, which kept
    # the closing line "Question 2" in paragraph 3.31; declared so that the page still reads that way, and no id moves
    block_order_pages=(4,),
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5},
    heading_colours=frozenset({"#691547", "#8d5575"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    title_unit_levels=(1, 3, 4, 5),
    closing_blocks=True,
)
