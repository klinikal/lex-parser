"""common/ is jurisdiction-neutral: importing its gate module must not pull in sources/, and no
module in common/ may import from sources or gateway, at module level or inside a function."""

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common"
UPWARD = ("sources", "gateway")

# module (relative to common/) -> (exactly what it may import, reason). Known debt, not a licence: the fix is to
# move the module or invert the dependency. A further import fails, and so does an entry no longer needed.
ALLOWED = {
    "guidance_tags.py": (
        {"sources.eba.documents", "sources.esma.documents", "sources.fca_guidance.documents", "sources.jmlsg.documents"},
        "registries() reads each guidance publisher's DOCUMENTS to validate tags",
    ),
    "query.py": ({"gateway.adapters"}, "the EU query command reads through gateway.adapters.eu"),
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
    found = {}
    for path in sorted(COMMON.rglob("*.py")):
        rel = path.relative_to(COMMON)
        if "tests" not in rel.parts and (names := {name for _, name in _upward_imports(path)}):
            found[rel.as_posix()] = names
    assert found == {module: names for module, (names, _) in ALLOWED.items()}


def test_the_check_sees_a_function_level_upward_import(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("def f():\n    from gateway.adapters import eu\n    import sources.eu\n")
    assert [n for _, n in _upward_imports(f)] == ["gateway.adapters", "sources.eu"]
