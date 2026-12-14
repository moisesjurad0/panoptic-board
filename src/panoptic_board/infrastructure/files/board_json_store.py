"""The only write path to the board file.

Every write takes a lock, applies one change, bumps the version, proves that no other row moved and
replaces the file atomically. Committing to git is opt-in and touches only the board file.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

from .. import locks
from ...domain.board import write_rules
from ...domain.board.model import SECTIONS, BoardError, validate


# Windows refuses to replace a file that somebody has open (a reader's `open`, an antivirus scan): wait for it, boundedly.
REPLACE_BACKOFF = (0.0005,) * 400 + (0.01,) * 100 + (0.1,) * 40        # ≈ 0.2 s of tight tries, then ≈ 1 s, then ≈ 4 s: ≈ 5 s at most


def replace_waiting(src, dst) -> None:
    """`os.replace`, retried while the destination is held; past the backoff the error is raised, never swallowed."""
    for delay in REPLACE_BACKOFF:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(delay)
    os.replace(src, dst)


def load(path) -> dict:
    path = Path(path)
    if not path.exists():
        raise BoardError(f"board file not found: {path} (create one with `panoptic-board init`)")
    try:
        board = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BoardError(f"{path} is not valid JSON: {exc}") from exc
    validate(board)
    return board


def dumps(board: dict) -> str:
    return json.dumps(board, ensure_ascii=False, indent=2) + "\n"


def _mode_for(path: Path) -> int:
    """The existing file's mode, or what a plain new file gets under the current umask (mkstemp alone gives 0600)."""
    if path.exists():
        return path.stat().st_mode & 0o777
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def save(path, board: dict, now: str) -> None:
    validate(board)
    board["version"] = write_rules.next_version(board.get("version", 0))
    board["stamp"] = now
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".board-", dir=path.parent)
    try:
        os.chmod(tmp, _mode_for(path))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(dumps(board))
        replace_waiting(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def snapshot(board: dict) -> dict[str, str]:
    """A fingerprint of every identifiable item, keyed by section and id."""
    return write_rules.snapshot({section: board.get(section, []) for section in SECTIONS}, title=board.get("title", ""))


def verify(before: dict, after: dict, target: str, added: bool = False, removed: bool = False,
           upsert: bool = False) -> None:
    write_rules.assert_single_row_changed(before, after, target, added=added, removed=removed, upsert=upsert)


def _locked(path: Path):
    return locks.exclusive(path.with_name(path.name + ".lock"))


def mutate(path, change: Callable[[dict], object], *, target: str, now: str, added: bool = False, removed: bool = False,
           upsert: bool = False) -> dict:
    path = Path(path)
    with _locked(path):
        board = load(path)
        before = snapshot(board)
        change(board)
        verify(before, snapshot(board), target, added, removed, upsert)
        save(path, board, now)
    return board


def git_commit(path, message: str) -> None:
    """Commits the board file alone, leaving anything else that is staged where it was."""
    path = Path(path).resolve()
    repo = path.parent
    run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True)
    run("add", "--", path.name)
    run("commit", "-q", "-m", message, "--", path.name)


class FileBoardStore:
    """The `BoardStore` port over a board file: the same lock, the same proof, the same atomic replace for every writer."""

    def __init__(self, path):
        self.path = Path(path)

    def mutate(self, change, *, target: str, now: str, added: bool = False, removed: bool = False,
               upsert: bool = False) -> dict:
        return mutate(self.path, change, target=target, now=now, added=added, removed=removed, upsert=upsert)

    def load(self) -> dict:
        return load(self.path)
