"""common/ is jurisdiction-neutral: importing its gate module must not pull in sources/, and no
module in common/ may import from sources or gateway, at module level or inside a function."""

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common"
UPWARD = ("sources", "gateway")

# module (relative to common/) -> reason it may import upward. Known debt, not a licence: a new
# entry needs a reason, and the fix is to move the module or invert the dependency.
ALLOWED = {
    "guidance_tags.py": "registries() imports each guidance publisher's DOCUMENTS (function-level) to validate tags",
    "query.py": "the EU query CLI imports gateway.adapters.eu (module level)",
}


def test_common_invariants_loads_no_source_package():
    code = "import sys, common.invariants; print([m for m in sys.modules if m == 'sources' or m.startswith('sources.')])"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]", result.stdout


def _upward_imports(path):
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        found += [(node.lineno, n) for n in names if n.split(".")[0] in UPWARD]
    return found


def test_no_common_module_imports_sources_or_gateway():
    offenders = []
    for path in sorted(COMMON.rglob("*.py")):
        rel = path.relative_to(COMMON)
        if "tests" in rel.parts or rel.as_posix() in ALLOWED:
            continue
        offenders += [f"common/{rel.as_posix()}:{line} imports {name}" for line, name in _upward_imports(path)]
    assert not offenders, "\n".join(offenders)


def test_the_check_sees_a_function_level_upward_import(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("def f():\n    from gateway.adapters import eu\n    import sources.eu\n")
    assert [n for _, n in _upward_imports(f)] == ["gateway.adapters", "sources.eu"]
