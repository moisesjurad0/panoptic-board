"""A profile says where a board's data lives and how to read it; the public package knows only the generic one."""
from pathlib import Path

import pytest

from panoptic_board import profiles
from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource


def test_the_generic_profile_reads_a_folder_of_feeds(tmp_path):
    p = profiles.load("generic", feeds=tmp_path, db=tmp_path / "d.sqlite")
    assert isinstance(p.message_source, MarkdownFeedSource) and p.db_path == tmp_path / "d.sqlite" and p.name == "generic"
    assert p.pending is None and p.cards is None


def test_the_generic_profile_needs_feeds(tmp_path):
    with pytest.raises(profiles.ProfileError, match="--feeds"):
        profiles.load("generic")


def test_a_board_file_adds_pending_rows_and_cards(tmp_path):
    from panoptic_board import model, store
    b = model.new_board("T")
    store.save(tmp_path / "board.json", b, "2026-03-02 10:00")
    p = profiles.load("generic", feeds=tmp_path, board=tmp_path / "board.json", db=tmp_path / "d.sqlite")
    assert p.pending is not None and p.cards is not None


def test_the_default_database_lives_in_the_user_data_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("PANOPTIC_BOARD_DATA", str(tmp_path / "data"))
    p = profiles.load("generic", feeds=tmp_path)
    assert p.db_path == tmp_path / "data" / "generic.sqlite"


def test_an_unknown_profile_lists_the_known_ones(monkeypatch):
    monkeypatch.setattr(profiles, "_entry_points", lambda: {})
    with pytest.raises(profiles.ProfileError) as err:
        profiles.load("warroom")
    assert "generic" in str(err.value) and "warroom" in str(err.value)


def test_a_profile_from_an_installed_package_is_found_by_entry_point(monkeypatch, tmp_path):
    seen = {}

    def factory(repo, **options):
        seen.update(repo=repo, **options)
        return profiles.Profile(name="extra", db_path=tmp_path / "e.sqlite", message_source=object())

    monkeypatch.setattr(profiles, "_entry_points", lambda: {"extra": lambda: factory})
    p = profiles.load("extra", repo=tmp_path, db=tmp_path / "e.sqlite")
    assert p.name == "extra" and seen["repo"] == tmp_path and seen["db"] == tmp_path / "e.sqlite"


def test_the_public_package_has_no_dependency_on_a_private_profile():
    import panoptic_board.profiles as module
    assert "warroom" not in Path(module.__file__).read_text(encoding="utf-8").lower().replace("warroom\"", "")
