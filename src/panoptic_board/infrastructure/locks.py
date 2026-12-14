"""The one place that knows how this operating system locks a file.

`exclusive` waits for the lock, boundedly (writers of one file take turns; a hung holder ends in `LockTimeout`); `try_exclusive` gives up at once with `LockBusy`
(a job that must run only once). The lock belongs to the open handle, so it is released when the process dies.
"""
from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path

try:  # POSIX
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None


class LockBusy(RuntimeError):
    """Another holder has the lock."""


class LockTimeout(LockBusy):
    """The holder did not let go within the wait: it is hung or very slow, and nobody is told to wait for ever."""


WAIT_SECONDS = 120.0                              # a write holds the lock for milliseconds: two minutes means a stuck holder


def _try_take(fh) -> bool:
    if fcntl is not None:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True
    if msvcrt is not None:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    return True  # pragma: no cover - no locking primitive: the write is still atomic


def _release(fh) -> None:
    if fcntl is not None:
        fcntl.flock(fh, fcntl.LOCK_UN)
    elif msvcrt is not None:
        fh.seek(0)
        with contextlib.suppress(OSError):
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def _held(path, wait: bool, poll: float = 0.02, timeout: float | None = None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o666)
    fh = os.fdopen(fd, "r+b")
    try:
        deadline = None if timeout is None else time.monotonic() + timeout
        while not _try_take(fh):
            if not wait:
                raise LockBusy(str(path))
            if deadline is not None and time.monotonic() >= deadline:
                raise LockTimeout(f"{path} is still held after {timeout:g} s; the process that has it is stuck")
            time.sleep(poll)
        try:
            yield
        finally:
            _release(fh)
    finally:
        fh.close()


def exclusive(path, timeout: float | None = WAIT_SECONDS):
    """Waits up to `timeout` seconds (`None`: for ever) for the lock on `path` and holds it for the `with` block."""
    return _held(path, wait=True, timeout=timeout)


def try_exclusive(path):
    """Takes the lock on `path` or raises `LockBusy` at once."""
    return _held(path, wait=False)
