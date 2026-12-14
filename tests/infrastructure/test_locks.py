"""One cross-platform file lock: blocking for the writers of a file, non-blocking for a single-instance job."""
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from panoptic_board.infrastructure import locks


def test_a_free_lock_is_taken_and_released(tmp_path):
    path = tmp_path / "x.lock"
    with locks.exclusive(path):
        pass
    with locks.exclusive(path):
        pass  # released: it can be taken again


def test_try_exclusive_refuses_while_another_holder_has_it(tmp_path):
    path = tmp_path / "x.lock"
    with locks.exclusive(path):
        with pytest.raises(locks.LockBusy):
            with locks.try_exclusive(path):
                pass
    with locks.try_exclusive(path):
        pass


def test_exclusive_waits_for_the_holder(tmp_path):
    path = tmp_path / "x.lock"
    order = []

    def second():
        with locks.exclusive(path):
            order.append("second")

    with locks.exclusive(path):
        t = threading.Thread(target=second)
        t.start()
        time.sleep(0.3)
        order.append("first")
    t.join(5)
    assert order == ["first", "second"]


def test_another_process_cannot_take_a_held_lock(tmp_path):
    path = tmp_path / "x.lock"
    probe = textwrap.dedent(f"""
        import sys
        from panoptic_board.infrastructure import locks
        try:
            with locks.try_exclusive({str(path)!r}):
                sys.exit(0)
        except locks.LockBusy:
            sys.exit(7)
    """)
    with locks.exclusive(path):
        busy = subprocess.run([sys.executable, "-c", probe], capture_output=True)
    free = subprocess.run([sys.executable, "-c", probe], capture_output=True)
    assert busy.returncode == 7 and free.returncode == 0


def test_the_lock_creates_its_directory(tmp_path):
    with locks.exclusive(tmp_path / "deep" / "er" / "x.lock"):
        assert (tmp_path / "deep" / "er").is_dir()
