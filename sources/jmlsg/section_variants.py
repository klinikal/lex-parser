"""Where the PDF's outline words a top-level section differently from its printed heading, or does not list it.

common/sections.py compares the parse's top-level sections with the PDF's own outline (bookmarks). JMLSG's
bookmarks are written by hand: they shorten titles ("ANNEX 7-I - Frequently asked questions" for a heading that
prints a longer title), join several annexes into one entry, and omit some. Each pair is declared here, with the
reason, or it is a different section.

SECTION_TITLE_VARIANTS: outline title -> printed heading (the heading as the parse reads it).
UNLISTED: printed headings the outline has no entry for, so they cannot be compared (each one is still a
section the gate has read in full).
"""

SECTION_TITLE_VARIANTS = {
    "jmlsg-part-1": {
        "Preface/Executive Summary": "PREFACE",  # the PDF prints no Executive summary; the body is the Preface
        "ANNEX 5-I/1 - 5-II/2 - Pro-forma confirmations of identity":  # one outline entry for the six forms
            "ANNEX 5-I/1 CONFIRMATION OF VERIFICATION OF IDENTITY PRIVATE INDIVIDUAL INTRODUCTION BY A UK-REGULATED FIRM",
        "ANNEX 5-III - Risk factor guidelines (SDD)": "ANNEX 5-III RISK FACTOR GUIDELINES",
        "ANNEX 5-IV - Risk factor guidelines (EDD)": "ANNEX 5-IV RISK FACTOR GUIDELINES",
    },
    "jmlsg-part-2": {
        "6: FINANCIAL ADVISERS": "6: Financial advisers (including financial planners)",
        "ANNEX 1-II/III -  Pro-formas":  # one outline entry for the two pro-formas
            "ANNEX 1-II (To be typed on education institution letterhead) LETTER OF INTRODUCTION FOR UK BANKING FACILITIES",
        "ANNEX 7-I - Frequently asked questions":
            "ANNEX 7-I Life assurance and life-related protection, pension and investment products – Frequently asked questions",
        "ANNEX 11-I - FLA Industry standard":
            "ANNEX 11-I FLA INDUSTRY STANDARD FOR THE PREVENTION OF FINANCIAL CRIME AND TERRORIST FINANCING IN MOTOR FINANCE CREDIT APPLICATION PROCESSING",
        "ANNEX 15-IV  A non-exhaustive list of illustrative red flag risk factors":
            "ANNEX 15-IV A non-exhaustive list of illustrative red flag risk factors which may be identifiable during the normal course of business may include, but are not limited to:",
        "Annex II – Template Assurance Letter ": "Annex II – Template Assurance Letter (see paragraph 20.30).",
    },
}

UNLISTED = {
    "jmlsg-part-1": (
        "ANNEX 5-I/2 CONFIRMATION OF VERIFICATION OF IDENTITY PRIVATE INDIVIDUAL INTRODUCTION BY AN EQUIVALENTLY REGULATED THIRD COUNTRY FINANCIAL SERVICES FIRM",
        "ANNEX 5-I/3 CONFIRMATION OF VERIFICATION OF IDENTITY CORPORATE AND OTHER NON-PERSONAL ENTITY INTRODUCTION BY A UK-REGULATED FIRM",
        "ANNEX 5-I/4 CONFIRMATION OF VERIFICATION OF IDENTITY CORPORATE AND OTHER NON-PERSONAL ENTITY INTRODUCTION BY AN EQUIVALENTLY REGULATED THIRD COUNTRY FINANCIAL SERVICES FIRM",
        "ANNEX 5-II/1 CONFIRMATION OF VERIFICATION OF IDENTITY GROUP INTRODUCTION PRIVATE INDIVIDUAL",
        "ANNEX 5-II/2 CONFIRMATION OF VERIFICATION OF IDENTITY GROUP INTRODUCTION CORPORATE AND OTHER NON-PERSONAL ENTITY",
    ),
    "jmlsg-part-2": (
        "ANNEX I-III PERSONAL IDENTIFICATION DOCUMENT",  # the outline's "ANNEX 1-II/III" is both pro-formas
        "Appendix 1 ACCEPTABLE EVIDENCE OF IDENTITY FOR PRIVATE CUSTOMERS",
        "Appendix A Details of underlying funds, including Relevant Investors (where applicable);",
    ),
}
