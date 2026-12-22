"""The package metadata must be installable, and the runtime dependencies must resolve and import with uv."""
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ("fastapi", "uvicorn", "sqlalchemy", "mcp")


def _project() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_extras_hold_only_requirements():
    """A `keywords`/`classifiers` key that slips under [project.optional-dependencies] makes the whole package unbuildable."""
    from packaging.requirements import Requirement

    for extra, reqs in _project().get("optional-dependencies", {}).items():
        assert isinstance(reqs, list), f"extra {extra!r} is not a list"
        for req in reqs:
            Requirement(req)  # raises on anything that is not PEP 508


def test_metadata_lives_under_project():
    project = _project()
    assert project["keywords"] and project["classifiers"]
    assert set(project.get("optional-dependencies", {})) <= {"dev"}


def _python_floor() -> str:
    from packaging.specifiers import SpecifierSet

    floors = [s.version for s in SpecifierSet(_project()["requires-python"]) if s.operator == ">="]
    assert len(floors) == 1, "requires-python must declare one lower bound"
    return floors[0]


def test_every_runtime_dependency_supports_the_declared_python_floor():
    """A dependency that needs a newer Python than we promise makes `pip install` fail on the version we advertise."""
    from importlib.metadata import metadata

    from packaging.specifiers import SpecifierSet

    floor = _python_floor()
    too_new = {name: metadata(name)["Requires-Python"] for name in RUNTIME
               if not SpecifierSet(metadata(name)["Requires-Python"] or "").contains(f"{floor}.99")}
    assert not too_new, f"requires-python says {floor}, but: {too_new}"


def test_the_ci_and_the_readmes_announce_the_declared_python_floor():
    floor = _python_floor()
    workflow = (ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    matrix = re.search(r"python: \[(.+)\]", workflow).group(1).replace('"', "").split(", ")
    assert matrix[0] == floor
    for readme in ("README.md", "README.es.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        assert f"[![Python {floor}+](https://img.shields.io/badge/python-{floor}%2B-" in text, readme


def test_the_four_runtime_dependencies_import():
    for name in RUNTIME:
        __import__(name)


def _uv():
    return shutil.which("uv")


@pytest.mark.e2e
@pytest.mark.skipif(_uv() is None, reason="uv is not installed")
@pytest.mark.parametrize("resolution", ["lowest-direct", "highest"])
def test_the_resolved_set_installs_and_imports(tmp_path, resolution):
    """The declared lower bounds are real: a clean environment resolves them with uv and imports the four libraries."""
    uv = _uv()
    env = tmp_path / "venv"
    subprocess.run([uv, "venv", str(env), "--python", f"{sys.version_info.major}.{sys.version_info.minor}"],
                   check=True, capture_output=True)
    py = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run([uv, "pip", "install", "--python", str(py), "--resolution", resolution, str(ROOT)],
                   check=True, capture_output=True, text=True)
    probe = subprocess.run([str(py), "-c", "; ".join(f"import {m}" for m in RUNTIME)],
                           capture_output=True, text=True)
    assert probe.returncode == 0, probe.stderr
