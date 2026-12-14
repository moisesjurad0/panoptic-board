"""The layer contracts, run through import-linter, plus proof that each can fail.

A gate that cannot fail is theatre, and the old one silently skipped itself on Windows (it looked for .venv/bin).
This one runs import-linter through the interpreter that runs the tests (no executable lookup, so no skip) and
plants an intruder in a copy of the package to show every kind of contract breaks when it should.
"""
import os
import shutil
import subprocess
import sys

import pytest

LINT = [sys.executable, "-c", "import sys; from importlinter.cli import lint_imports; sys.exit(lint_imports())"]


def run_lint(cwd, src):
    env = dict(os.environ, PYTHONPATH=str(src), PYTHONUTF8="1")
    return subprocess.run(LINT, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")


def test_the_real_package_keeps_every_contract(root):
    done = run_lint(root, root / "src")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Contracts: 6 kept, 0 broken" in done.stdout


@pytest.fixture
def copy(tmp_path, root):
    shutil.copy(root / "pyproject.toml", tmp_path / "pyproject.toml")
    shutil.copytree(root / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    return tmp_path


INTRUDERS = [
    ("application/intruder.py", "import fastapi\n", "application es pura"),
    ("domain/intruder.py", "import sqlalchemy\n", "domain no depende de nada"),
    ("domain/intruder.py", "from panoptic_board import application\n", "domain no depende de nada"),
    ("application/queries/intruder.py", "from panoptic_board.application import commands\n", "CQRS"),
    ("interface/intruder.py", "from panoptic_board import infrastructure\n", "hermanas"),
    ("application/intruder.py", "from panoptic_board import interface\n", "capas"),
]


@pytest.mark.parametrize("where,code,contract", INTRUDERS, ids=[f"{w}:{c.strip()}" for w, c, _ in INTRUDERS])
def test_each_contract_breaks_with_its_intruder(copy, where, code, contract):
    target = copy / "src" / "panoptic_board" / where
    target.write_text(code, encoding="utf-8")
    done = run_lint(copy, copy / "src")
    assert done.returncode != 0, "the intruder got through: " + done.stdout
    assert "BROKEN" in done.stdout and contract in done.stdout


def test_the_runner_finds_the_package_it_is_asked_to_check(copy):
    shutil.rmtree(copy / "src" / "panoptic_board" / "domain")
    assert run_lint(copy, copy / "src").returncode != 0
