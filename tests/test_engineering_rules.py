"""Mechanical checks for four rules in docs/engineering-rules.md (6, 9, 12 and 16).

Each check reads source files only (`ast` and text): no fetched data, no network, never skips. Every
failure names the rule, the file and line, and what to do instead. The allowlists are data, and each
is itself checked (rule 8): an entry that matches nothing fails, so an exception cannot outlive its cause.
Rule 12 is a CI step, not a test here: `scripts/check_new_skips.py` (see its own tests).

Each check is a function taking the file list (or allowlist) as arguments, so the planted-violation
tests at the bottom can prove it fails on a bad file written to `tmp_path`.
"""

import ast
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = "docs/engineering-rules.md"

# ---------------------------------------------------------------------------------------------------
# Rule 9: no module under sources/ or gateway/adapters/ writes an output or cache file except
# through common/atomic.py.
# ---------------------------------------------------------------------------------------------------

_WRITE_MODES = set("wax+")
_SHUTIL_WRITES = {"copy", "copy2", "copyfile", "copyfileobj", "copytree", "move"}

# (file, enclosing function or "<module>", call) -> reason. A scanned hit not listed here fails; a
# listed entry that no longer matches a hit fails too.
RULE9_ALLOW = {
    ("sources/fca_guidance/fetch.py", "fetch", "write_bytes"): "tracked in the guidance work",
    ("sources/fca_guidance/fetch.py", "fetch", "write_text"): "tracked in the guidance work",
    ("sources/jmlsg/fetch.py", "fetch", "write_bytes"): "tracked in the guidance work",
    ("sources/jmlsg/fetch.py", "fetch", "write_text"): "tracked in the guidance work",
    ("sources/jmlsg/fetch.py", "place", "write_bytes"): "tracked in the guidance work",
    ("sources/jmlsg/fetch.py", "place", "write_text"): "tracked in the guidance work",
}


def _is_test_file(path: Path) -> bool:
    return "tests" in path.parts or path.name.startswith("test_") or path.name == "conftest.py"


def rule9_files(root: Path = ROOT) -> list[Path]:
    files = [*(root / "sources").rglob("*.py"), *(root / "gateway" / "adapters").rglob("*.py")]
    return sorted(p for p in files if not _is_test_file(p.relative_to(root)))


def _enclosing(tree: ast.AST) -> dict[int, str]:
    """Map every node id to the name of its nearest enclosing function ("<module>" at top level)."""
    owner: dict[int, str] = {}

    def visit(node, name):
        for child in ast.iter_child_nodes(node):
            child_name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else name
            owner[id(child)] = child_name
            visit(child, child_name)

    visit(tree, "<module>")
    return owner


def _mode_is_write(call: ast.Call) -> bool:
    modes = [a for a in call.args[1:2]] + [k.value for k in call.keywords if k.arg == "mode"]
    return any(isinstance(m, ast.Constant) and isinstance(m.value, str) and _WRITE_MODES & set(m.value) for m in modes)


def direct_writes(path: Path, root: Path) -> list[tuple[str, int, str, str]]:
    """(relative file, line, function, call) for each direct write in one file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    owner = _enclosing(tree)
    rel = path.relative_to(root).as_posix()
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        base = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else None
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name in ("write_text", "write_bytes"):
            call = name
        elif name == "open" and _mode_is_write(node):
            call = "open(write)"
        elif name == "dump" and base == "json":
            call = "json.dump"
        elif base == "shutil" and name in _SHUTIL_WRITES:
            call = f"shutil.{name}"
        elif base == "os" and name in ("replace", "rename"):
            call = f"os.{name}"
        else:
            continue
        hits.append((rel, node.lineno, owner.get(id(node), "<module>"), call))
    return hits


def check_rule9(files: list[Path], root: Path, allow: dict) -> list[str]:
    problems, used = [], set()
    for path in files:
        for rel, line, func, call in direct_writes(path, root):
            key = (rel, func, call)
            if key in allow:
                used.add(key)
                continue
            problems.append(
                f"Rule 9 ({RULES}): {rel}:{line} `{call}` in {func}() writes a file directly. "
                "Write through common/atomic.py (write_text_atomic / write_bytes_atomic / write_json_atomic / "
                "write_gated_json) so a reader never sees half a file, and gate before writing."
            )
    for key in sorted(set(allow) - used):
        problems.append(
            f"Rule 8 ({RULES}): RULE9_ALLOW entry {key} matches no direct write any more. "
            "Delete it from tests/test_engineering_rules.py."
        )
    return problems


def test_rule9_no_direct_writes_outside_the_shared_writer():
    problems = check_rule9(rule9_files(), ROOT, RULE9_ALLOW)
    assert not problems, "\n" + "\n".join(problems)


# ---------------------------------------------------------------------------------------------------
# Rule 6: a gate (sources/<name>/invariants.py) does not reuse its own parser.
# ---------------------------------------------------------------------------------------------------

# The parser or walker modules of each source: what turns the source text into the served units.
PARSER_MODULES = {
    "au": {"opc", "apra", "docx"},
    "ca": {"laws"},
    "eu": {"core", "points", "annexes", "consolidated"},
    "ie": {"sihtml", "xmlact", "levels"},
    "nl": {"bwb"},
    "se": {"artifact"},
    "uk": {"clml", "export"},
}

_UK_KEPT = (
    "imported when the UK gate was written and not yet justified on its own: reading the CLML tree "
    "with the parser's own helpers is the sharing rule 6 warns about. Do not add to this list; "
    "replace the import with the gate's own reader when the symbol is next touched."
)
_UK_SPLICE = (
    "the parser's container splice, reused deliberately (a comment at the import says so) so the "
    "gate and the parser read a provision's children the same way. Same warning as above."
)

# (source, parser module, imported symbol or "<module>") -> reason.
RULE6_ALLOW = {
    # AU: the gate counts blocks in the same .docx package reader the parser uses. Its own counting
    # logic is separate; the shared part is the package-to-paragraph reader, not a walker of provisions.
    **{
        ("au", "docx", name): "the .docx package reader (paragraph/table model) is shared; the gate's counting is its own"
        for name in ("Docx", "Para", "Table", "body_formulas", "norm", "total_drawings")
    },
    ("ie", "xmlact", "<module>"): "xmlact.load() opens the cached act XML; the gate walks the tree itself",
    ("ie", "sihtml", "pdf_text_for"): "locates the S.I.'s companion PDF text; not a provision walker",
    ("nl", "bwb", "<module>"): (
        "the gate calls bwb.Walker.term_of / derived_number and reads bwb._ENTRY and bwb.HEADING_LABEL, "
        "which is shared parser logic. Do not extend; replace with the gate's own versions when next touched."
    ),
    ("nl", "bwb", "point_key"): "orders list points the way the parser does; shared on purpose, same warning as above",
    **{("uk", "clml", name): _UK_KEPT for name in (
        "UNRESOLVED_CHARACTER_ATTR", "is_definition_list", "_child_provisions", "_para_container_tag",
        "_schedule_number", "_stray_prose", "_text", "dup_id", "provision_wrappers", "source_id_of", "source_ids",
    )},
    ("uk", "clml", "_para_children"): _UK_SPLICE,
}


def gate_files(root: Path = ROOT) -> dict[str, Path]:
    return {p.parent.name: p for p in sorted((root / "sources").glob("*/invariants.py"))}


def parser_imports(path: Path, source: str, parsers: set[str]) -> list[tuple[int, str, str]]:
    """(line, module, symbol) for every import in a gate (lazy ones inside functions too) of a parser module."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = f"sources.{source}"
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == package:
                hits += [(node.lineno, a.name, "<module>") for a in node.names if a.name in parsers]
            elif node.module.startswith(package + "."):
                module = node.module[len(package) + 1:].split(".")[0]
                if module in parsers:
                    hits += [(node.lineno, module, a.name) for a in node.names]
        elif isinstance(node, ast.Import):
            for a in node.names:
                parts = a.name.split(".")
                if a.name.startswith(package + ".") and parts[2] in parsers:
                    hits.append((node.lineno, parts[2], "<module>"))
    return hits


def check_rule6(gates: dict[str, Path], parser_modules: dict, allow: dict) -> list[str]:
    problems, used = [], set()
    for source, path in gates.items():
        for line, module, symbol in parser_imports(path, source, parser_modules.get(source, set())):
            key = (source, module, symbol)
            if key in allow:
                used.add(key)
                continue
            problems.append(
                f"Rule 6 ({RULES}): sources/{source}/invariants.py:{line} imports {symbol!r} from parser module "
                f"sources.{source}.{module}. A gate must read the source with its own reader: write the "
                "check against the raw source, or if the share is truly needed, add an allowlist entry "
                "(with the reason) to RULE6_ALLOW in tests/test_engineering_rules.py."
            )
    for key in sorted(set(allow) - used):
        problems.append(
            f"Rule 8 ({RULES}): RULE6_ALLOW entry {key} matches no import any more. "
            "Delete it from tests/test_engineering_rules.py."
        )
    return problems


def test_rule6_gates_do_not_import_their_parsers():
    problems = check_rule6(gate_files(), PARSER_MODULES, RULE6_ALLOW)
    assert not problems, "\n" + "\n".join(problems)


def test_rule6_every_source_with_a_gate_has_its_parser_modules_declared():
    # A new gate must say which modules are its parser, or the check above reads nothing.
    gates, declared = set(gate_files()), set(PARSER_MODULES)
    assert gates == declared, (
        f"Rule 6 ({RULES}): gates without declared parser modules: {sorted(gates - declared)}; "
        f"declared parsers without a gate: {sorted(declared - gates)}. Update PARSER_MODULES in tests/test_engineering_rules.py."
    )
    for source, modules in PARSER_MODULES.items():
        missing = [m for m in modules if not (ROOT / "sources" / source / f"{m}.py").exists()]
        assert not missing, f"Rule 6 ({RULES}): PARSER_MODULES[{source!r}] names missing modules {missing}."


# ---------------------------------------------------------------------------------------------------
# Rule 16: scripts parse arguments before doing any work.
# ---------------------------------------------------------------------------------------------------


def rule16_scripts(root: Path = ROOT) -> list[Path]:
    scripts = root / "scripts"
    found = {*scripts.glob("regen_*_outputs.py"), *scripts.glob("ingest_*_cli.py"),
             scripts / "ingest_cli.py", scripts / "batch_parse_secondary.py"}
    return sorted(p for p in found if p.exists())


def _is_path_bootstrap(node: ast.stmt) -> bool:
    """`sys.path.insert(0, ...)`: the one statement a script runs at import so `scripts._runner` resolves."""
    return (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func) == "sys.path.insert")


def script_problems(path: Path, root: Path) -> list[str]:
    rel = path.relative_to(root).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    problems = []
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in ("scripts._runner", "_runner"):
            imported |= {a.asname or a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module == "scripts":
            imported |= {a.asname or a.name for a in node.names if a.name == "_runner"}
        elif isinstance(node, ast.Import):
            imported |= {a.asname or a.name for a in node.names if a.name.endswith("_runner")}
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    if not imported or not imported & used:
        problems.append(
            f"Rule 16 ({RULES}): {rel} does not import and use scripts/_runner.py. Build the script on "
            "regen_main / ingest_main so --help, unknown arguments and exit codes behave like the others."
        )
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                             ast.Assign, ast.AnnAssign)) or _is_path_bootstrap(node):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):  # docstring
            continue
        if isinstance(node, ast.If) and ast.unparse(node.test).replace("'", '"') == '__name__ == "__main__"':
            continue
        problems.append(
            f"Rule 16 ({RULES}): {rel}:{node.lineno} runs `{ast.unparse(node)[:50]}` at import time. "
            "Move it into a function called under `if __name__ == \"__main__\":` so `--help` does no work."
        )
    return problems


def check_rule16(scripts: list[Path], root: Path) -> list[str]:
    return [p for path in scripts for p in script_problems(path, root)]


def test_rule16_scripts_use_the_runner_and_do_no_work_at_import():
    scripts = rule16_scripts()
    assert len(scripts) >= 14, f"Rule 16 ({RULES}): found only {len(scripts)} scripts; the glob has stopped matching."
    problems = check_rule16(scripts, ROOT)
    assert not problems, "\n" + "\n".join(problems)


def _help(script: Path, sandbox: Path):
    env = {**os.environ, "LEXPARSER_OUTPUT_DIR": str(sandbox / "output"), "LEXPARSER_SOURCE_DIR": str(sandbox / "source_documents"),
           "EURLEX_OUTPUT_DIR": str(sandbox / "output"), "EURLEX_SOURCE_DIR": str(sandbox / "source_documents"),
           "QB_HOOK": "off"}
    return subprocess.run([sys.executable, str(script), "--help"], cwd=sandbox, env=env, capture_output=True,
                          text=True, timeout=10)


def test_rule16_help_exits_zero_and_writes_nothing(tmp_path):
    repo_output = ROOT / "output"
    before = repo_output.stat().st_mtime_ns if repo_output.exists() else None
    scripts = rule16_scripts()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda s: _help(s, tmp_path), scripts))
    for script, result in zip(scripts, results):
        assert result.returncode == 0, (
            f"Rule 16 ({RULES}): `{script.name} --help` exited {result.returncode}: {result.stderr[-300:]}. "
            "Arguments must be parsed before any work."
        )
    made = sorted(p.name for p in tmp_path.rglob("*"))
    assert not made, f"Rule 16 ({RULES}): --help created {made} in the sandbox output/source directories."
    after = repo_output.stat().st_mtime_ns if repo_output.exists() else None
    assert before == after, f"Rule 16 ({RULES}): --help modified the repository's output/ directory."


# ---------------------------------------------------------------------------------------------------
# Planted violations: each check must fail on a bad file (written in tmp_path, never in the repo).
# ---------------------------------------------------------------------------------------------------


def test_rule9_fails_on_a_planted_direct_write(tmp_path):
    bad = tmp_path / "sources" / "x" / "export.py"
    bad.parent.mkdir(parents=True)
    bad.write_text("from pathlib import Path\n\ndef save(p, t):\n    Path(p).write_text(t)\n    open(p, 'w').write(t)\n"
                   "    import json, shutil\n    json.dump({}, open(p))\n    shutil.copyfile(p, p)\n")
    problems = check_rule9([bad], tmp_path, {})
    text = "\n".join(problems)
    assert len(problems) == 4 and "Rule 9" in text and "sources/x/export.py:4" in text and "common/atomic.py" in text


def test_rule9_fails_on_a_stale_allowlist_entry(tmp_path):
    good = tmp_path / "sources" / "x" / "ok.py"
    good.parent.mkdir(parents=True)
    good.write_text("def f():\n    return 1\n")
    problems = check_rule9([good], tmp_path, {("sources/x/ok.py", "f", "write_text"): "gone"})
    assert len(problems) == 1 and "Rule 8" in problems[0] and "matches no direct write" in problems[0]


def test_rule9_allows_a_listed_hit(tmp_path):
    bad = tmp_path / "sources" / "x" / "fetch.py"
    bad.parent.mkdir(parents=True)
    bad.write_text("def f(p):\n    p.write_bytes(b'')\n")
    assert check_rule9([bad], tmp_path, {("sources/x/fetch.py", "f", "write_bytes"): "reason"}) == []


def test_rule6_fails_on_a_planted_parser_import(tmp_path):
    gate = tmp_path / "invariants.py"
    gate.write_text("from sources.zz.walker import walk, helper\nfrom sources.zz import walker\n"
                    "def f():\n    from sources.zz.other import x\n")
    problems = check_rule6({"zz": gate}, {"zz": {"walker"}}, {})
    text = "\n".join(problems)
    assert len(problems) == 3 and "Rule 6" in text and "invariants.py:1" in text and "'walk'" in text
    assert "sources.zz.other" not in text  # a module that is not the parser is fine


def test_rule6_fails_on_a_stale_allowlist_entry(tmp_path):
    gate = tmp_path / "invariants.py"
    gate.write_text("import re\n")
    problems = check_rule6({"zz": gate}, {"zz": {"walker"}}, {("zz", "walker", "walk"): "gone"})
    assert len(problems) == 1 and "Rule 8" in problems[0]


def test_rule16_fails_on_a_planted_import_time_statement_and_a_missing_runner(tmp_path):
    bad = tmp_path / "scripts" / "regen_zz_outputs.py"
    bad.parent.mkdir()
    bad.write_text("import sys\nfrom pathlib import Path\n\nsys.path.insert(0, '.')\nprint('working')\n\n"
                   "def main():\n    pass\n\nif __name__ == '__main__':\n    main()\n")
    problems = check_rule16([bad], tmp_path)
    text = "\n".join(problems)
    assert len(problems) == 2 and "Rule 16" in text and "regen_zz_outputs.py:5" in text and "_runner" in text


def test_rule16_accepts_the_runner_shape(tmp_path):
    good = tmp_path / "scripts" / "regen_zz_outputs.py"
    good.parent.mkdir()
    good.write_text('"""doc"""\nimport sys\nsys.path.insert(0, ".")\nfrom scripts._runner import regen_main\n\n'
                    "def main(argv=None):\n    return regen_main(argv)\n\nif __name__ == '__main__':\n    sys.exit(main())\n")
    assert check_rule16([good], tmp_path) == []
