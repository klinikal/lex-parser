# Sources and acknowledgements

The legal text this project structures comes from the bodies that
publish it, and — for Sweden — from a third party who had already done
the hard part. Named here because provenance matters more than usual
when the output is law.

**Primary publishers.** [EUR-Lex](https://eur-lex.europa.eu/) (EU
legislation, ELI HTML and the Official Journal PDFs used as
ground truth), [legislation.gov.uk](https://www.legislation.gov.uk/)
(UK legislation, CLML XML) under the Open Government Licence, and the
[FCA Handbook API](https://api.handbook.fca.org.uk) (FCA rules, which
needs your own free API key). Guidance comes from the [EBA](https://www.eba.europa.eu/), [ESMA](https://www.esma.europa.eu/), the FCA and JMLSG, each under its own terms (see "Licence of the data" below).

**Sweden — [lagen.nu](https://lagen.nu/), with thanks.** Sweden
publishes no machine-readable structure at all: statutes arrive as an
untagged text blob and Finansinspektionen's FFFS regulations as PDF
only. lagen.nu — a non-profit legal-information service running since
2004, built on Staffan Malmgren's open-source
[`ferenda`](https://github.com/staffanm/ferenda) engine (BSD-2) — has
already derived provision-level structure from both, including parsing
FI's PDFs, and publishes the whole corpus openly with no key or
registration. `sources/se/` maps that corpus into this repo's schema
rather than writing a bespoke parser, and cross-checks it against the
regulator's own PDFs. The underlying text originates from
Regeringskansliet's consolidated database; Swedish open legislative
data is sourced from [Sveriges riksdag](https://data.riksdagen.se/).

Under Swedish law, state legal text and agency decisions carry no
copyright and reuse is explicitly encouraged. lagen.nu's own
volunteer-written editorial commentary is *not* used here — only
primary text.

**lagen.nu is not an official source**, and this repo does not treat it
as one: its text is consolidated but not authentic, its structure is
machine-derived by a parser its maintainers say can introduce errors,
and every Swedish document emitted carries an `authority` block saying
exactly that. It is mirrored locally rather than called at runtime, and
verified against source PDFs rather than trusted. See
[`sources/se/README.md`](sources/se/README.md) for the full account.

**None of these bodies endorse this project.** For anything that
matters legally, go to the authentic text — the Official Journal, the
printed SFS, or the publisher's own site.

**Licence of the data.** The MIT licence covers the code only. The
legal text and guidance this code reads keeps its publisher's terms:
legislation.gov.uk material is under the Open Government Licence,
EUR-Lex texts under the EU's reuse policy, EBA guidelines under the
EBA's legal notice and ESMA documents under ESMA's (the ESMA
disclaimer travels with every ESMA output). FCA and JMLSG documents are
under their own terms and are not included. You are responsible for
complying with the terms of whatever you fetch.
