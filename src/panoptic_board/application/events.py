"""The in-process bus behind the live stream: one writer side (the watches), any number of readers (open pages).

A reader is a bounded queue. When a page stops reading (a sleeping laptop, a frozen tab) its queue drops its oldest events,
so a slow page can neither grow memory nor make a publisher wait. A reader that joins is first told the latest event of
each kind, so a page that reconnects after a gap learns the current board version without replaying history.
"""
from __future__ import annotations

import ipaddress
import threading
from collections import deque
from dataclasses import dataclass


class TooManyClients(RuntimeError):
    """More pages are listening than the cap allows, or the bus is closed."""


@dataclass(frozen=True)
class Event:
    id: int
    kind: str
    data: dict


class Subscription:
    def __init__(self, bus: "EventBus", backlog: int, primed: list[Event], peer: str = ""):
        self._bus = bus
        self.peer = peer
        self._queue: deque[Event] = deque(primed, maxlen=backlog)
        self._cond = threading.Condition()
        self.closed = False

    def _push(self, event: Event) -> None:
        with self._cond:
            self._queue.append(event)              # a full deque drops its oldest
            self._cond.notify()

    def get(self, timeout: float) -> Event | None:
        """The next event, or None when `timeout` seconds pass (or the bus closed) with nothing to say."""
        with self._cond:
            if not self._queue and not self.closed:
                self._cond.wait(timeout)
            return self._queue.popleft() if self._queue else None

    def close(self) -> None:
        self._bus._forget(self)
        with self._cond:
            self.closed = True
            self._cond.notify_all()


def _is_loopback(peer: str) -> bool:
    try:
        return ipaddress.ip_address(peer).is_loopback
    except ValueError:
        return False


class EventBus:
    def __init__(self, *, max_clients: int = 16, max_per_peer: int = 4, loopback_per_peer: int = 12, backlog: int = 32):
        """`max_clients` is the ceiling for the whole server; `max_per_peer` keeps one remote address from using all of it.

        Every tab on the machine itself (a browser, the editor's Simple Browser) arrives from the same loopback address, so that
        address gets the roomier `loopback_per_peer`: it is the owner's own tabs, still under the global ceiling."""
        self._max, self._max_per_peer, self._backlog = max_clients, max_per_peer, backlog
        self._loopback_per_peer = max(loopback_per_peer, max_per_peer)
        self._lock = threading.Lock()
        self._subs: list[Subscription] = []
        self._latest: dict[str, Event] = {}
        self._next = 1
        self._closed = False

    def clients(self) -> int:
        with self._lock:
            return len(self._subs)

    def subscribe(self, peer: str = "") -> Subscription:
        with self._lock:
            if self._closed or len(self._subs) >= self._max:
                raise TooManyClients("no room for another listener")
            cap = self._loopback_per_peer if _is_loopback(peer) else self._max_per_peer
            if sum(1 for s in self._subs if s.peer == peer) >= cap:
                raise TooManyClients("this address already has its share of listeners")
            sub = Subscription(self, self._backlog, sorted(self._latest.values(), key=lambda e: e.id), peer)
            self._subs.append(sub)
            return sub

    def publish(self, kind: str, data: dict) -> Event:
        with self._lock:
            event = Event(self._next, kind, dict(data))
            self._next += 1
            self._latest[kind] = event
            subs = list(self._subs)
        for sub in subs:
            sub._push(event)
        return event

    def close(self) -> None:
        with self._lock:
            self._closed = True
            subs, self._subs = self._subs, []
        for sub in subs:
            with sub._cond:
                sub.closed = True
                sub._cond.notify_all()

    def _forget(self, sub: Subscription) -> None:
        with self._lock:
            if sub in self._subs:
                self._subs.remove(sub)
