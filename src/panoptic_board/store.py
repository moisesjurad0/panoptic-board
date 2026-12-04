"""The only write path to the board file.

Every write takes a lock, applies one change, bumps the version, proves that no other row moved and
replaces the file atomically. Committing to git is opt-in and touches only the board file.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .model import BoardError, validate

try:  # POSIX advisory lock; on other systems the write is still atomic
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None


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
    board["version"] = int(board.get("version", 0)) + 1
    board["stamp"] = now
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".board-", dir=path.parent)
    try:
        os.chmod(tmp, _mode_for(path))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(dumps(board))
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def snapshot(board: dict) -> dict[str, str]:
    """A fingerprint of every identifiable item, keyed by section and id."""
    out = {}
    for section in ("decisions", "actions", "inbox", "docs", "cards"):
        for item in board.get(section, []):
            blob = json.dumps(item, sort_keys=True, ensure_ascii=False).encode()
            out[f"{section}/{item.get('id')}"] = hashlib.sha256(blob).hexdigest()
    out["title"] = board.get("title", "")
    return out


def verify(before: dict, after: dict, target: str, added: bool = False) -> None:
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    allowed = {k for k in changed if k.split("/", 1)[-1] == target}
    if added and not any(k not in before for k in allowed):
        raise BoardError(f"expected {target} to be added, but it was not")
    stray = sorted(changed - allowed)
    if stray:
        names = ", ".join(k.split("/", 1)[-1] for k in stray)
        raise BoardError(f"refusing to write: the change to {target} also touched {names}")


@contextlib.contextmanager
def _locked(path: Path):
    lock = path.with_name(path.name + ".lock")
    with open(lock, "w") as fh:
        if fcntl:
            fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(fh, fcntl.LOCK_UN)


def mutate(path, change: Callable[[dict], object], *, target: str, now: str, added: bool = False) -> dict:
    path = Path(path)
    with _locked(path):
        board = load(path)
        before = snapshot(board)
        change(board)
        verify(before, snapshot(board), target, added)
        save(path, board, now)
    return board


def git_commit(path, message: str) -> None:
    """Commits the board file alone, leaving anything else that is staged where it was."""
    path = Path(path).resolve()
    repo = path.parent
    run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True)
    run("add", "--", path.name)
    run("commit", "-q", "-m", message, "--", path.name)
