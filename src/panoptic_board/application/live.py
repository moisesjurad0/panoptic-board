"""What turns a change into an event, and how often to look.

Two watches feed the bus: the board (its version moved) and the chats (the indexer added or rewrote messages). Each is a
`step()` that does one look and never raises out of the loop, so a bad file or a busy lock costs one tick, not the server.
The pace is fast while a page listens (the page is waiting for the change) and slow when nobody does.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from .events import EventBus


@dataclass(frozen=True)
class Cadence:
    busy: float = 1.0          # seconds between looks while a page is listening
    idle: float = 10.0         # and while nobody is

    def every(self, clients: int) -> float:
        return self.busy if clients > 0 else self.idle


class BoardWatch:
    """Announces the board version when it changes. `board.refresh()` follows a change (and never raises)."""

    def __init__(self, board, bus: EventBus):
        self._board, self._bus, self._last = board, bus, None

    def step(self) -> None:
        snapshot = self._board.refresh()
        if snapshot is not None and snapshot.version != self._last:
            self._last = snapshot.version
            self._bus.publish("board", {"version": snapshot.version})


class ChatsWatch:
    """Announces each day the indexer touched, with the last message id. `run` returns the indexer's report, or None when busy.

    A look at the indexer is costly (it opens the database), so when `quiet()` says the next file is not there the look is
    skipped, except every `max_quiet` seconds: the indexer also re-reads feeds that were half written and looks below its
    watermark for feeds that landed late, and neither shows in the cheap question."""

    def __init__(self, run: Callable[[], object | None], bus: EventBus, on_error: Callable[[Exception], None] | None = None,
                 quiet: Callable[[], bool] | None = None, max_quiet: float = 30.0, clock: Callable[[], float] = time.monotonic):
        self._run, self._bus, self._on_error = run, bus, on_error
        self._quiet, self._max_quiet, self._clock, self._last = quiet, max_quiet, clock, None

    def step(self) -> None:
        now = self._clock()
        if self._quiet is not None and self._last is not None and now - self._last < self._max_quiet and self._quiet():
            return
        self._last = now
        try:
            report = self._run()
        except Exception as exc:  # noqa: BLE001 - a bad file must not end the watch
            if self._on_error:
                self._on_error(exc)
            return
        if report is not None and (report.added or report.updated):
            for day in report.days:
                self._bus.publish("chats", {"day": day, "last_id": report.watermark})


def run_loop(step: Callable[[], None], cadence: Cadence, bus: EventBus, stop, on_error: Callable[[Exception], None] | None = None,
             slice_s: float = 1.0) -> None:
    """Look, then wait the pace of the moment; `stop.wait(seconds)` is true when the server is going down.

    The wait is cut in slices and the pace is asked again after each one, so a page that connects while the loop sleeps its slow
    pace is served at the fast one from the next slice, not after the whole slow wait."""
    while True:
        try:
            step()
        except Exception as exc:  # noqa: BLE001
            if on_error:
                on_error(exc)
        waited = 0.0
        while True:
            remaining = cadence.every(bus.clients()) - waited
            if remaining <= 1e-9:
                break
            part = min(slice_s, remaining)
            if stop.wait(part):
                return
            waited += part
