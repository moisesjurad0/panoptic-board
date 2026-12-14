"""The board cache: one answer per fingerprint, one computation however many ask, and a failure that keeps the last good one."""
import threading
import time

import pytest

from panoptic_board.application.queries.board import BoardService, BoardUnavailable


class Source:
    def __init__(self):
        self.fp = "a"
        self.calls = 0
        self.fail = False
        self.gate = None          # a threading.Event the computation waits for
        self.entered = threading.Event()

    def fingerprint(self):
        return self.fp

    def compute(self, now):
        self.calls += 1
        self.entered.set()
        if self.gate is not None:
            assert self.gate.wait(10), "the test never released the computation"
        if self.fail:
            raise RuntimeError("boom")
        return {"fp": self.fp, "now": now, "texto": "ñandú"}


def service(source, **kw):
    clock = kw.pop("clock", None) or {"t": 100.0}
    return BoardService(source, now=lambda: "2026-12-14 10:00", clock=lambda: clock["t"], retry_after=30, **kw), clock


def test_the_first_request_computes_and_the_second_is_a_hit():
    src = Source()
    svc, _ = service(src)
    first = svc.get()
    assert first.version == "a" and first.stale is False and src.calls == 1
    assert svc.get().version == "a" and src.calls == 1
    assert svc.stats()["hits"] == 1 and svc.stats()["misses"] == 1


def test_the_envelope_has_the_contract_shape_and_keeps_the_model_untouched():
    import json
    src = Source()
    svc, _ = service(src)
    body = json.loads(svc.get().body)
    assert body["schema"] == "board/1" and body["version"] == "a" and body["stale"] is False
    assert body["data"] == {"fp": "a", "now": "2026-12-14 10:00", "texto": "ñandú"}
    assert body["generated_at"]


def test_a_new_fingerprint_recomputes_and_changes_the_etag():
    src = Source()
    svc, _ = service(src)
    first = svc.get()
    src.fp = "b"
    second = svc.get()
    assert src.calls == 2 and second.version == "b" and second.etag != first.etag


def test_the_etag_is_the_fingerprint_and_the_stale_one_differs():
    src = Source()
    svc, _ = service(src)
    fresh = svc.get()
    assert fresh.etag == '"a"'
    src.fp, src.fail = "b", True
    stale = svc.get()
    assert stale.stale is True and stale.etag != fresh.etag


def test_ten_simultaneous_requests_on_a_cold_cache_compute_once():
    src = Source()
    src.gate = threading.Event()
    svc, _ = service(src)
    results, errors = [], []

    def ask():
        try:
            results.append(svc.get())
        except Exception as exc:       # pragma: no cover - the assertion below names it
            errors.append(exc)

    threads = [threading.Thread(target=ask) for _ in range(10)]
    for t in threads:
        t.start()
    assert src.entered.wait(10)
    time.sleep(0.2)                    # let the other nine reach the waiting room
    src.gate.set()
    for t in threads:
        t.join(10)
    assert not errors and len(results) == 10 and src.calls == 1
    assert {r.etag for r in results} == {'"a"'}


def test_a_failed_computation_is_not_stored_and_the_last_good_is_served_as_stale():
    src = Source()
    svc, clock = service(src)
    good = svc.get()
    src.fp, src.fail = "b", True
    stale = svc.get()
    assert stale.stale is True and stale.version == "a" and stale.data == good.data
    assert svc.stats()["last_error"].startswith("RuntimeError")
    src.fail = False
    clock["t"] += 31
    assert svc.get().version == "b" and svc.get().stale is False


def test_after_a_failure_the_retry_waits_so_a_broken_build_is_not_hammered():
    src = Source()
    svc, clock = service(src)
    svc.get()
    src.fp, src.fail = "b", True
    svc.get()
    calls = src.calls
    for _ in range(5):
        assert svc.get().stale is True
    assert src.calls == calls
    clock["t"] += 31
    svc.get()
    assert src.calls == calls + 1


def test_with_nothing_good_to_serve_a_failure_is_unavailable():
    src = Source()
    src.fail = True
    svc, _ = service(src)
    with pytest.raises(BoardUnavailable):
        svc.get()


def test_followers_of_a_failed_leader_also_get_the_last_good():
    src = Source()
    svc, _ = service(src)
    svc.get()
    src.fp, src.fail, src.gate = "b", True, threading.Event()
    src.entered.clear()
    results = []
    threads = [threading.Thread(target=lambda: results.append(svc.get())) for _ in range(5)]
    for t in threads:
        t.start()
    assert src.entered.wait(10)
    time.sleep(0.2)
    src.gate.set()
    for t in threads:
        t.join(10)
    assert len(results) == 5 and all(r.stale and r.version == "a" for r in results) and src.calls == 2


def test_a_fingerprint_that_cannot_be_read_serves_the_last_good_as_stale():
    src = Source()
    svc, _ = service(src)
    svc.get()

    def broken():
        raise OSError("the data folder is gone")
    src.fingerprint = broken
    assert svc.get().stale is True


def test_an_unchanged_fingerprint_with_gzip_ready_serves_the_same_bytes():
    src = Source()
    svc, _ = service(src)
    a, b = svc.get(), svc.get()
    assert a.body is b.body and a.gzipped is b.gzipped
    import gzip
    assert gzip.decompress(a.gzipped) == a.body


def test_refresh_warms_the_cache_without_a_request():
    src = Source()
    svc, _ = service(src)
    svc.refresh()
    assert src.calls == 1 and svc.get().version == "a" and src.calls == 1


def test_the_model_is_json_serialisable_or_the_computation_fails_cleanly():
    class Weird(Source):
        def compute(self, now):
            return {"x": object()}
    svc, _ = service(Weird())
    with pytest.raises(BoardUnavailable):
        svc.get()


# ---------------------------------------------------------------- F3: the version follows the content, not the minute
class Ticking(Source):
    """A source whose fingerprint moves every minute (the agents window) while the data stays the same."""

    def compute(self, now):
        self.calls += 1
        return {"agents": 3, "now": now}


def ticking_service(source):
    clock = {"t": 100.0, "now": "2026-12-14 10:00"}
    return BoardService(source, now=lambda: clock["now"], clock=lambda: clock["t"], retry_after=30), clock


def test_a_new_fingerprint_with_the_same_content_keeps_the_version_so_the_page_gets_a_304():
    src = Ticking()
    svc, clock = ticking_service(src)
    first = svc.get()
    src.fp, clock["now"] = "b", "2026-12-14 10:01"
    second = svc.get()
    assert src.calls == 2                               # it was recomputed to find out...
    assert second.version == first.version == "a" and second.etag == first.etag    # ...and nothing moved
    assert svc.get().etag == first.etag and src.calls == 2                         # and the new fingerprint is now a hit


def test_a_new_fingerprint_with_other_content_is_a_new_version():
    src = Ticking()
    svc, clock = ticking_service(src)
    first = svc.get()
    src.fp = "b"
    src.compute = lambda now: {"agents": 4, "now": now}
    second = svc.get()
    assert second.version == "b" and second.etag != first.etag


def test_a_source_that_is_refreshing_its_library_is_served_marked_stale_until_it_finishes():
    src = Ticking()
    src.refreshing = lambda: True
    svc, _ = ticking_service(src)
    shown = svc.get()
    assert shown.stale is True and shown.etag.endswith('.stale"')
    src.fp, src.refreshing = "b", lambda: False         # the background rebuild ended: the generation moved the fingerprint
    done = svc.get()
    assert done.stale is False and done.version == "b"


# ---------------------------------------------------------------- F4: following the board cheaply while nobody asks
class StableSource(Source):
    """A source that can also say what its inputs are without the clock: `fingerprint` carries the minute, `stable_fingerprint` does not."""

    def __init__(self):
        super().__init__()
        self.inputs, self.minute, self.stable_calls, self.full_calls = "x", 0, 0, 0

    def compute(self, now):
        self.calls += 1
        return {"inputs": self.inputs, "now": now}

    def stable_fingerprint(self):
        self.stable_calls += 1
        return self.inputs

    def fingerprint(self):
        self.full_calls += 1
        return f"{self.inputs}@{self.minute}"


def test_following_the_board_asks_only_for_the_inputs_while_they_do_not_move():
    src = StableSource()
    svc, clock = service(src)
    svc.refresh()
    assert src.calls == 1
    for minute in range(1, 5):
        src.minute, clock["t"] = minute, clock["t"] + 60          # the minute turns: only the clock moved
        svc.refresh()
    assert src.calls == 1 and src.full_calls == 1                 # no recomputation, and not even the full fingerprint


def test_following_the_board_computes_again_when_an_input_moves():
    src = StableSource()
    svc, _ = service(src)
    svc.refresh()
    src.inputs = "y"
    svc.refresh()
    assert src.calls == 2 and svc.get().version == "y@0"


def test_following_the_board_looks_at_the_clock_too_every_few_minutes():
    src = StableSource()
    svc, clock = service(src, full_every=300)
    svc.refresh()
    src.minute, clock["t"] = 1, clock["t"] + 299
    svc.refresh()
    assert src.calls == 1
    src.minute, clock["t"] = 6, clock["t"] + 2                    # five minutes since the last full look
    svc.refresh()
    assert src.calls == 2


def test_a_request_still_gets_the_fingerprint_with_the_minute():
    src = StableSource()
    svc, clock = service(src)
    svc.refresh()
    src.minute, clock["t"] = 1, clock["t"] + 60
    assert svc.get().version == "x@0" and src.calls == 2          # the page asked: it gets the board of this minute


def test_a_source_without_a_stable_fingerprint_is_followed_with_the_full_one():
    src = Source()
    svc, _ = service(src)
    svc.refresh()
    src.fp = "b"
    svc.refresh()
    assert src.calls == 2


def test_a_failed_look_is_retried_by_the_follow_at_the_pace_of_retry_after():
    src = StableSource()
    svc, clock = service(src)
    svc.refresh()
    src.inputs = "y"
    src.fail = True

    def boom(now):
        src.calls += 1
        raise RuntimeError("boom")
    src.compute = boom
    svc.refresh()                                                 # fails: the last good answer is kept
    calls = src.calls
    svc.refresh()
    assert src.calls == calls                                     # inside retry_after: not a hammer
    clock["t"] += 31
    svc.refresh()
    assert src.calls == calls + 1                                 # then it tries again, not 300 s later
