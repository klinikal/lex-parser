# Onboarding

Step-by-step setup for lex-parser. It is written so that a person can
follow it, or an AI coding agent (Claude Code, Codex or similar) can be
pointed at it: "follow ONBOARDING.md, then get and parse MiCA".

lex-parser contains no law. These steps install it, get the legal text
you choose, parse it, and check you can query it. Run every command from
the repo root.

## 1. Prerequisites

You need:

| Dependency | Why | Check |
|---|---|---|
| git | To download this repo | `git --version` |
| Python 3.12 or later | lex-parser is Python (CI runs 3.14) | `python3 --version` |
| poppler (`pdftotext`, `pdftohtml`) | Reading guidance PDFs (EBA, ESMA, FCA, JMLSG). Not needed for legislation or the FCA Handbook. The FCA guidance tests need version 26 or later. | `pdftotext -v` |
| curl | Downloading the Swedish corpus | `curl --version` |

**macOS.** The simplest route is [Homebrew](https://brew.sh). If
`brew --version` fails, install Homebrew first with the one-line command
on brew.sh, then:

```bash
brew install git python poppler
```

**Debian or Ubuntu:**

```bash
sudo apt-get install git python3 python3-venv poppler-utils curl
```

Ubuntu's poppler may be older than 26. That only matters for the FCA
guidance tests; if you need them, install poppler from conda-forge.

**Windows.** Not tested. Use WSL (Ubuntu) and follow the Ubuntu steps.

## 2. Install lex-parser

```bash
git clone https://github.com/klinikal/lex-parser.git
cd lex-parser
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium    # a browser for fetching EU legislation; skip if you don't need EU law
```

`.venv` is a private Python environment inside the repo folder, so
nothing is installed system-wide apart from the prerequisites above.
Every command below runs from the repo folder.

Check it works:

```bash
.venv/bin/python -m gateway.cli sources
```

This prints one JSON envelope listing each source and how many documents
are cached (zero at this point).

## 3. Decide what you need

Ask (or decide) which documents are needed, and turn each into a
reference the commands below accept:

| You want | Reference to use |
|---|---|
| An EU regulation or directive | Its name (`"Regulation (EU) 2023/1114"`), CELEX number or EUR-Lex URL |
| A UK statutory instrument or Act | Its legislation.gov.uk id or URL (`uksi/2017/752`, `ukpga/2000/8`) |
| FCA Handbook rules | The chapter (`cobs4`) or a citation (`"COBS 4.12A.1"`) |
| EBA, ESMA or FCA guidance | Its reference (`EBA/GL/2022/15`, `ESMA35-43-3448`, `PS25/12`). Only documents listed in that source's README are supported. |
| JMLSG guidance | Part I, II or III |
| Swedish law | The whole lagen.nu corpus (one download covers everything) |

An agent should confirm the list with the user before fetching. If the
user describes a topic rather than a document ("the EU crypto rules"),
propose the documents and references and let the user confirm them.

## 4. Get and parse each document

**EU legislation** (fetched from EUR-Lex, in English):

```bash
.venv/bin/python -m gateway.cli ingest "Regulation (EU) 2023/1114"
```

**UK legislation** (fetched from legislation.gov.uk):

```bash
.venv/bin/python -m gateway.cli ingest "uksi/2017/752"
```

**FCA Handbook.** The user needs a free API key from
https://handbook.fca.org.uk/handbook-api. Copy `.env.example` to `.env`
and have the user put the key in `FCA_HANDBOOK_API_TOKEN` themselves. An
agent should not ask for the key to be pasted into the chat. Then:

```bash
.venv/bin/python sources/fca/scripts/ingest.py cobs4    # any one chapter: cobs4, prin2, sysc6 ...
.venv/bin/python sources/fca/scripts/sync.py            # a starter set (COBS 4 and CASS), set in sources/fca/scope.py
```

**EBA, ESMA and FCA guidance** (fetched from the publisher):

```bash
.venv/bin/python scripts/ingest_guidance.py "EBA/GL/2022/15"
```

FCA guidance may be fetched for your own use but not redistributed.
Don't commit or share the PDFs or the output.

**JMLSG guidance.** The JMLSG site blocks scripted downloads, so the user
downloads the PDFs in a browser from the URLs in
[`sources/jmlsg/tests/fixtures/README.md`](sources/jmlsg/tests/fixtures/README.md)
and places them as described in
[`sources/jmlsg/README.md`](sources/jmlsg/README.md). JMLSG's terms allow
personal or internal business use only.

**Swedish law** (a third-party, non-official corpus; read
[`sources/se/README.md`](sources/se/README.md) before relying on it):

```bash
mkdir -p source_documents/se
curl -L -C - -o source_documents/se/sfs.ndjson.gz https://lagen.nu/dumps/sfs.ndjson.gz
curl -L -C - -o source_documents/se/foreskrift.ndjson.gz https://lagen.nu/dumps/foreskrift.ndjson.gz
.venv/bin/python -m sources.se.scripts.convert
```

Each ingest prints a JSON envelope. `status: "ok"` means the document was
parsed, passed its checks and was written. Any other status comes with
an `error` and a `hint`; report them rather than working around them. A
document the parser has never seen may stop on purpose instead of
dropping content. That needs parser work (see `CLAUDE.md`), not a retry.

## 5. Check you can query it

```bash
.venv/bin/python -m gateway.cli sources                     # document counts per source
.venv/bin/python -m gateway.cli get "Regulation (EU) 2023/1114" --limit 5
.venv/bin/python -m gateway.cli search safeguarding --limit 5
```

## 6. Optional: connect an agent over MCP

```bash
claude mcp add --transport stdio --scope project lex -- "$PWD/.venv/bin/python" -m gateway.mcp
```

Codex setup and the environment variable that enables `ingest` over MCP:
[`gateway/README.md`](gateway/README.md#mcp).

## Done

Report back which documents were ingested, the status of each, and
anything the user still has to do themselves (an API key, JMLSG PDFs).
For everyday querying after this, see the gateway section of the README
and [`gateway/README.md`](gateway/README.md).
