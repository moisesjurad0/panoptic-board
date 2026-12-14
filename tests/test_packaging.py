"""The package metadata must be installable, and the runtime dependencies must resolve and import with uv."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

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
