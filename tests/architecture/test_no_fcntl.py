"""`fcntl` does not exist on Windows: only infrastructure/locks.py may import it (guarded)."""
import ast

ALLOWED = {"infrastructure/locks.py"}


def imports_fcntl(tree) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "fcntl" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "fcntl":
            return True
    return False


def test_the_detector_sees_both_import_forms():
    assert imports_fcntl(ast.parse("import fcntl"))
    assert imports_fcntl(ast.parse("try:\n    import fcntl\nexcept ImportError:\n    fcntl = None"))
    assert imports_fcntl(ast.parse("from fcntl import flock"))
    assert not imports_fcntl(ast.parse("import os"))


def test_only_the_lock_adapter_imports_fcntl(package):
    offenders = []
    for path in sorted(package.rglob("*.py")):
        rel = path.relative_to(package).as_posix()
        if rel not in ALLOWED and imports_fcntl(ast.parse(path.read_text(encoding="utf-8"))):
            offenders.append(rel)
    assert offenders == [], f"import fcntl outside infrastructure/locks.py: {offenders}"
