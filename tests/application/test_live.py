"""What turns a change into an event: the board watch, the chats watch and the pace they keep (fast with a page open, slow without)."""
import threading
from types import SimpleNamespace

from panoptic_board.application.events import EventBus
from panoptic_board.application.live import BoardWatch, Cadence, ChatsWatch, run_loop


class FakeBoard:
    def __init__(self):
        self.version, self.fail = "v1", False

    def refresh(self):
        return None if self.fail else SimpleNamespace(version=self.version, stale=False)


def drain(sub):
    out = []
    while (e := sub.get(0.01)) is not None:
        out.append((e.kind, e.data))
    return out


def test_the_board_watch_announces_a_version_once_and_again_only_when_it_changes():
    bus, board = EventBus(), FakeBoard()
    sub = bus.subscribe()
    watch = BoardWatch(board, bus)
    watch.step(); watch.step()
    board.version = "v2"
    watch.step(); watch.step()
    assert drain(sub) == [("board", {"version": "v1"}), ("board", {"version": "v2"})]


def test_a_board_that_cannot_be_computed_announces_nothing():
    bus, board = EventBus(), FakeBoard()
    board.fail = True
    sub = bus.subscribe()
    BoardWatch(board, bus).step()
    assert drain(sub) == []


def test_the_chats_watch_announces_each_touched_day_with_the_last_id_and_stays_quiet_when_nothing_arrived():
    bus = EventBus()
    sub = bus.subscribe()
    reports = iter([SimpleNamespace(added=0, updated=0, days=[], watermark=5),
                    SimpleNamespace(added=2, updated=1, days=["2026-12-13", "2026-12-14"], watermark=9)])
    watch = ChatsWatch(lambda: next(reports), bus)
    watch.step(); watch.step()
    assert drain(sub) == [("chats", {"day": "2026-12-13", "last_id": 9}), ("chats", {"day": "2026-12-14", "last_id": 9})]


def test_a_busy_indexer_or_a_crash_is_not_an_event_and_does_not_stop_the_watch():
    bus = EventBus()
    sub = bus.subscribe()
    problems = []

    def boom():
        raise RuntimeError("disk")

    ChatsWatch(boom, bus, on_error=problems.append).step()
    ChatsWatch(lambda: None, bus).step()              # None = another indexer holds the lock
    assert drain(sub) == [] and len(problems) == 1


def test_the_chats_watch_does_not_open_the_indexer_while_nothing_new_is_there_but_looks_again_after_the_quiet_period():
    """A look at the indexer costs about 80 ms (it opens the database); the cheap question «is the next file there?» costs a stat."""
    bus, runs, now = EventBus(), [], {"t": 0.0}
    news = {"there": False}
    watch = ChatsWatch(lambda: runs.append(1) or SimpleNamespace(added=0, updated=0, days=[], watermark=1), bus,
                       quiet=lambda: not news["there"], max_quiet=30.0, clock=lambda: now["t"])
    watch.step()                                      # the first look always happens: nothing is known yet
    assert len(runs) == 1
    now["t"] = 10.0
    watch.step(); watch.step()
    assert len(runs) == 1                              # quiet: the indexer stays closed
    news["there"] = True
    watch.step()
    assert len(runs) == 2                              # the next file is there
    news["there"] = False
    now["t"] = 39.0
    watch.step()
    assert len(runs) == 2
    now["t"] = 41.0                                    # 30 s since the last look: the look-back and the young rows get their turn
    watch.step()
    assert len(runs) == 3


def test_the_pace_is_fast_with_a_listener_and_slow_without():
    cadence = Cadence(busy=1.0, idle=10.0)
    assert cadence.every(0) == 10.0 and cadence.every(1) == 1.0 and cadence.every(5) == 1.0


def test_the_loop_waits_the_pace_of_the_moment_in_short_slices_and_ends_on_stop():
    bus, waits = EventBus(), []
    stop = SimpleNamespace(wait=lambda s: (waits.append(s), len(waits) >= 5)[1])
    run_loop(lambda: None, Cadence(busy=0.5, idle=3.0), bus, stop, slice_s=1.0)
    assert waits == [1.0, 1.0, 1.0, 1.0, 1.0]            # idle: 3 s in slices of one second, then the next look, and so on


def test_a_page_that_connects_in_the_middle_of_a_slow_wait_does_not_wait_out_the_slow_pace():
    """The F4 gate caught this: a page that opened right after a 10 s wait began saw its first change ten seconds late."""
    bus, waits, steps = EventBus(), [], []
    keep = []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == 1:
            keep.append(bus.subscribe())                 # the page connects during the first slice
        return len(steps) >= 2

    run_loop(lambda: steps.append(1), Cadence(busy=1.0, idle=10.0), bus, SimpleNamespace(wait=wait), slice_s=1.0)
    assert len(steps) == 2 and waits == [1.0, 1.0]       # one slice, then the look; not ten seconds


def test_a_step_that_raises_does_not_end_the_loop():
    bus, calls = EventBus(), []
    stop = SimpleNamespace(wait=lambda s: len(calls) >= 3)

    def step():
        calls.append(1)
        raise RuntimeError("x")

    run_loop(step, Cadence(), bus, stop, on_error=lambda e: None)
    assert len(calls) == 3
