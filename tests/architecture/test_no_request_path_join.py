"""Nothing in interface/http may build a file path out of something the request carries."""
import ast

import re

PATHISH = re.compile(r"(dir|root|base|path|folder)", re.I)


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _is_pathish(node):
    if isinstance(node, ast.Call):
        return _dotted(node.func).rsplit(".", 1)[-1] in {"Path", "PurePath", "PurePosixPath", "PureWindowsPath"}
    return bool(PATHISH.search(_dotted(node)))


def _dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _dotted(node.value) + "." + node.attr
    return ""


def joins_request_data(tree, request_names=None):
    """Lines where a file path is built with a value that came in through a handler parameter (or `request_names`).

    Heuristic, on purpose conservative: `<path-looking thing> / x`, `Path(a, x)` and `os.path.join(a, x)`, where `x`
    is a parameter of the enclosing function. Constants and values the server computed itself are fine.
    """
    hits = []

    def visit(node, params):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = params | {a.arg for a in node.args.args + node.args.kwonlyargs} - {"self", "cls"}
        tainted = request_names if request_names is not None else params
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            if _is_pathish(node.left) and _names(node.right) & tainted:
                hits.append(node.lineno)
        elif isinstance(node, ast.Call):
            fn = _dotted(node.func)
            tail = fn.rsplit(".", 1)[-1]
            joins = fn in {"os.path.join", "posixpath.join", "ntpath.join"} or tail in {"Path", "PurePath", "joinpath"}
            if joins and any(_names(a) & tainted for a in node.args):
                hits.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, params)

    visit(tree, frozenset())
    return hits


def flagged(code):
    return joins_request_data(ast.parse(code), request_names={"name", "day", "path"})


def test_path_division_with_a_request_value_is_flagged():
    assert flagged("def get(name):\n    return BASE / name\n")


def test_path_constructor_with_a_request_value_is_flagged():
    assert flagged("def get(day):\n    return Path(BASE, day)\n")


def test_os_path_join_with_a_request_value_is_flagged():
    assert flagged("def get(path):\n    return os.path.join(BASE, path)\n")


def test_joining_constants_and_values_the_server_made_is_fine():
    assert not flagged("def get(name):\n    return BASE / 'static' / 'index.html'\n")
    assert not flagged("def get(name):\n    return os.path.join(BASE, 'a', 'b')\n")


def test_the_real_http_layer_never_joins_request_data(package):
    http = package / "interface" / "http"
    assert http.is_dir(), "interface/http must exist: an absent folder would make this gate pass by default"
    for py in http.rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        assert not joins_request_data(tree), py
