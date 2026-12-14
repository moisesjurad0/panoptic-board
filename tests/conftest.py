"""Fixtures for the sqlite tests."""
import pytest

from feedkit import Feeds


@pytest.fixture
def feeds(tmp_path):
    folder = tmp_path / "feeds"
    folder.mkdir()
    return Feeds(folder)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "data" / "board.sqlite"
