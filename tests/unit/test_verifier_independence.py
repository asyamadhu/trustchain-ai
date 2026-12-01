"""The verifier must not import the engine (or anything that does)."""
import ast
from pathlib import Path

VERIFIER = Path(__file__).parents[2] / "trustchain" / "verifier"
FORBIDDEN = ("trustchain.engine", "trustchain.sim", "trustchain.learning", "trustchain.api",
             "trustchain.attribution", "trustchain.probes", "trustchain.models")


def imports(path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom):
            yield (node.module or "")


def test_no_forbidden_imports():
    for f in VERIFIER.glob("*.py"):
        for mod in imports(f):
            assert not mod.startswith(FORBIDDEN), f"{f.name} imports {mod}"


def test_verifier_runs_in_a_clean_interpreter_without_engine():
    import subprocess
    import sys
    code = ("import sys, trustchain.verifier.report as r;"
            "bad=[m for m in sys.modules if m.startswith('trustchain.engine')];"
            "sys.exit(1 if bad else 0)")
    assert subprocess.run([sys.executable, "-c", code], cwd=VERIFIER.parents[1]).returncode == 0
