"""The board on demand: one answer per fingerprint, one computation however many ask, and the last good answer when it fails.

The model is costly (seconds in a cold start) and everything that asks for it asks the same thing, so the service keeps
the finished response, already serialised and compressed, under the fingerprint it was made for. A request that finds the
same fingerprint is a hit. Ten requests that find a new one share a single computation (single-flight). A computation
that fails is never stored: the last good answer goes out marked `stale`, and the broken build is not retried until
`retry_after` seconds have passed, so a failing disk does not become a hammer.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from ..ports import BoardSource

SCHEMA = "board/1"


class BoardUnavailable(RuntimeError):
    """There is no good answer to give: the first computation failed and nothing was ever stored."""


@dataclass(frozen=True)
class BoardSnapshot:
    version: str
    stale: bool
    generated_at: str
    data: bytes                    # the model, serialised once
    body: bytes = b""              # the whole envelope
    gzipped: bytes = b""
    etag: str = ""


def _envelope(version: str, generated_at: str, stale: bool, data: bytes) -> bytes:
    head = json.dumps({"schema": SCHEMA, "version": version, "generated_at": generated_at, "stale": stale}, ensure_ascii=False)
    return head[:-1].encode("utf-8") + b',"data":' + data + b"}"


def _snapshot(version: str, generated_at: str, stale: bool, data: bytes) -> BoardSnapshot:
    body = _envelope(version, generated_at, stale, data)
    # mtime=0 keeps the compressed bytes identical for identical content
    return BoardSnapshot(version, stale, generated_at, data, body, gzip.compress(body, compresslevel=6, mtime=0),
                         f'"{version}"' if not stale else f'"{version}.stale"')


def _content_hash(model: dict) -> str:
    """The model without its `now`: two computations a minute apart that found nothing new have the same hash."""
    rest = {k: v for k, v in model.items() if k != "now"} if isinstance(model, dict) else model
    return hashlib.sha1(json.dumps(rest, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()


@dataclass
class _Failure:
    fingerprint: str
    at: float
    error: str


class BoardService:
    def __init__(self, source: BoardSource, *, now: Callable[[], str] | None = None, clock: Callable[[], float] = time.monotonic,
                 retry_after: float = 30.0, full_every: float = 600.0):
        self.source = source
        self._now = now or (lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
        self._clock = clock
        self._retry_after = retry_after
        self._full_every = full_every
        self._seen: tuple[str, float] | None = None       # (stable fingerprint, when) of the last full look: what `refresh` compares with
        self._lock = threading.RLock()
        self._good: BoardSnapshot | None = None
        self._good_fp: str | None = None          # the fingerprint `_good` was last confirmed for (its version may be an older one)
        self._good_content = ""                   # hash of the model without its clock: what «the same content» means
        self._stale: BoardSnapshot | None = None
        self._inflight: Future | None = None
        self._failure: _Failure | None = None
        self._hits = self._misses = 0
        self._last_ms: int | None = None
        self._last_error = ""

    # ---- what the health route reports
    def stats(self) -> dict:
        total = self._hits + self._misses
        return {"hits": self._hits, "misses": self._misses, "hit_ratio": (self._hits / total) if total else None,
                "last_ms": self._last_ms, "last_error": self._last_error,
                "version": self._good.version if self._good else None}

    # ---- the one entry point
    def get(self) -> BoardSnapshot:
        try:
            fingerprint = self.source.fingerprint()
        except Exception as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
            return self._serve_stale()
        with self._lock:
            good = self._good
            if good is not None and self._good_fp == fingerprint:
                self._hits += 1
                return good
            failure = self._failure
            if good is not None and failure is not None and failure.fingerprint == fingerprint \
                    and self._clock() - failure.at < self._retry_after:
                self._hits += 1
                return self._staled(good)
            if self._inflight is not None:
                flight, leader = self._inflight, False
            else:
                flight, leader = Future(), True
                self._inflight = flight
            self._misses += 1
        if leader:
            self._lead(flight, fingerprint)
        try:
            return flight.result()
        except BoardUnavailable:
            raise
        except Exception:
            return self._serve_stale()

    def refresh(self) -> BoardSnapshot | None:
        """Warm the cache (or follow a change) without a request. Never raises.

        A source may also answer `stable_fingerprint()`: its inputs without the clock. Following the board with that costs a few
        file stats and recomputes only when an input moved; the clock-dependent parts catch up on the next request (which asks for
        the full fingerprint) or at the next full look, `full_every` seconds after the last."""
        stable = getattr(self.source, "stable_fingerprint", None)
        try:
            if stable is not None:
                now, current = self._clock(), stable()
                with self._lock:
                    good, seen = self._good, self._seen
                if good is not None and seen is not None and seen[0] == current and now - seen[1] < self._full_every:
                    return good
                snapshot = self.get()
                with self._lock:
                    if self._failure is None and not snapshot.stale:          # a failed look is retried at the pace of `retry_after`
                        self._seen = (current, now)
                return snapshot
            return self.get()
        except Exception:
            return None

    # ---- internals
    def _lead(self, flight: Future, fingerprint: str) -> None:
        started = self._clock()
        try:
            model = self.source.compute(self._now())
            data = json.dumps(model, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            content = _content_hash(model)
            refreshing = bool(getattr(self.source, "refreshing", lambda: False)())
            with self._lock:
                same = self._good if (self._good is not None and not self._good.stale and not refreshing
                                      and content == self._good_content) else None
            if same is not None:
                # only the clock (and so the fingerprint) moved: the version, and with it the ETag, stays
                with self._lock:
                    self._good_fp, self._failure, self._last_error = fingerprint, None, ""
                    self._last_ms = int((self._clock() - started) * 1000)
                    self._inflight = None
                flight.set_result(same)
                return
            made = _snapshot(fingerprint, datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), refreshing, data)
        except Exception as exc:
            with self._lock:
                self._failure = _Failure(fingerprint, self._clock(), f"{type(exc).__name__}: {exc}")
                self._last_error = self._failure.error
                self._inflight = None
                good = self._good
            if good is None:
                flight.set_exception(BoardUnavailable("the board could not be computed and there is no earlier one"))
            else:
                flight.set_result(self._staled(good))
            return
        with self._lock:
            self._good, self._good_fp, self._good_content = made, fingerprint, content
            self._stale, self._failure, self._last_error = None, None, ""
            self._last_ms = int((self._clock() - started) * 1000)
            self._inflight = None
        flight.set_result(made)

    def _staled(self, good: BoardSnapshot) -> BoardSnapshot:
        with self._lock:
            if self._stale is None or self._stale.version != good.version:
                self._stale = _snapshot(good.version, good.generated_at, True, good.data)
            return self._stale

    def _serve_stale(self) -> BoardSnapshot:
        with self._lock:
            good = self._good
        if good is None:
            raise BoardUnavailable("the board could not be computed and there is no earlier one")
        return self._staled(good)
