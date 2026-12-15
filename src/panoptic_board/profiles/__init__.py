"""Profiles: where a board's data lives and how to read it.

The public package ships one, `generic` (a folder of `feed-N.md` files and, optionally, a `board.json`). A private
profile is a separate package that registers a factory under the entry-point group `panoptic_board.profiles`; this
package never imports one by name.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

from ..application.ports import AnswerTray, AssetSource, BoardSource, CardSource, EditorOpener, MessagePresenter, MessageSource, PageShell, PendingSource, UsageLog, VisibilityPolicy

GROUP = "panoptic_board.profiles"


class ProfileError(RuntimeError):
    pass


@dataclass(frozen=True)
class Profile:
    name: str
    db_path: Path
    message_source: MessageSource
    policy: VisibilityPolicy | None = None
    pending: PendingSource | None = None
    cards: CardSource | None = None
    board: BoardSource | None = None          # the model of the page, computed on demand
    tray: AnswerTray | None = None            # where the page's answers go
    page: PageShell | None = None             # the page the server itself serves at `/<secret>/` (none: only the API)
    usage: UsageLog | None = None             # where the page's usage events go and its summary comes from
    presenter: MessagePresenter | None = None  # who a message is, its title and text on the history page (none: user or assistant)
    assets: AssetSource | None = None         # the files that page asks for beside itself (history days, previews, usage)
    opener: EditorOpener | None = None        # opens a document the board links in the editor (none: the page cannot ask for it)


def data_dir() -> Path:
    """Where the read model lives: outside any repository, so no git, no scan and no cloud sync picks it up."""
    override = os.environ.get("PANOPTIC_BOARD_DATA")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "panoptic-board"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "panoptic-board"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "panoptic-board"


def _generic(repo=None, *, feeds=None, board=None, db=None, **_: Any) -> Profile:
    from ..infrastructure.files.board_file_sources import BoardFileCards, BoardFilePending
    from ..infrastructure.files.markdown_feed_source import MarkdownFeedSource
    if feeds is None:
        raise ProfileError("the generic profile needs --feeds <folder of feed-N.md files>")
    from ..tray import FileAnswerTray, path_for
    has_board = board is not None and Path(board).is_file()
    return Profile(name="generic", db_path=Path(db) if db else data_dir() / "generic.sqlite",
                   message_source=MarkdownFeedSource(feeds),
                   pending=BoardFilePending(board) if has_board else None, cards=BoardFileCards(board) if has_board else None,
                   tray=FileAnswerTray(path_for(board)) if has_board else None)


def _entry_points() -> dict[str, Any]:
    return {ep.name: ep.load for ep in metadata.entry_points(group=GROUP)}


def load(name: str, *, repo=None, **options: Any) -> Profile:
    if name == "generic":
        return _generic(repo, **options)
    found = _entry_points()
    if name not in found:
        known = ", ".join(sorted({"generic", *found}))
        raise ProfileError(f"unknown profile {name!r}; known profiles: {known}")
    factory = found[name]()
    return factory(Path(repo) if repo else None, **options)
