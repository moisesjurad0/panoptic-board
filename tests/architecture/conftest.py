"""Shared paths for the architecture gates."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "panoptic_board"


@pytest.fixture
def root():
    return ROOT


@pytest.fixture
def package():
    return PACKAGE
