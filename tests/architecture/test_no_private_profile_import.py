"""The public package must never import the private war-room profile (`panoptic_warroom`), nor reach into a warroom profile."""
import ast


def imports_private_profile(code):
    hits = []
    for node in ast.walk(ast.parse(code)):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
        hits += [n for n in names if n.split(".")[0] == "panoptic_warroom" or ".profiles.warroom" in n or n.endswith("profiles.warroom")]
    return hits


def test_the_private_profile_is_detected_in_every_import_form():
    assert imports_private_profile("import panoptic_warroom")
    assert imports_private_profile("from panoptic_warroom.locks import x")
    assert imports_private_profile("from panoptic_board.profiles.warroom import x")


def test_ordinary_imports_are_fine():
    assert not imports_private_profile("import json\nfrom panoptic_board import model\nfrom panoptic_board.profiles import demo")


def test_no_file_of_the_package_imports_the_private_profile(package):
    files = list(package.rglob("*.py"))
    assert files
    bad = {str(f.relative_to(package)): imports_private_profile(f.read_text(encoding="utf-8")) for f in files}
    assert not {k: v for k, v in bad.items() if v}
