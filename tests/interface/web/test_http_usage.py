"""The page's usage figures: it posts batches of events and reads a summary. The server only carries them to the profile's own log."""
import json

import pytest

from conftest import SECRET, make_client, url


class FakeUsage:
    def __init__(self):
        self.batches, self.asked = [], []

    def append(self, events, now):
        self.batches.append((events, now))
        return {"guardados": len(events), "rechazados": 0}

    def summary(self, days, now):
        self.asked.append((days, now))
        return {"dias": days, "eventos": 7}


def test_a_batch_of_events_is_handed_to_the_profile_and_its_answer_returned(stack):
    usage = FakeUsage()
    c = make_client(stack, usage=usage)
    r = c.post(url("/telemetria"), json={"eventos": [{"k": "clic"}, {"k": "vista"}]})
    assert r.status_code == 200 and r.json() == {"guardados": 2, "rechazados": 0}
    assert usage.batches[0][0] == [{"k": "clic"}, {"k": "vista"}] and usage.batches[0][1] == "2026-12-14 10:00"


def test_a_batch_may_be_bigger_than_an_answer_but_never_bigger_than_the_usage_limit(stack):
    usage = FakeUsage()
    c = make_client(stack, usage=usage)
    big = {"eventos": [{"k": "mov", "pad": "x" * 100} for _ in range(400)]}          # ≈ 45 KB: past the 16 KB of an answer
    assert len(json.dumps(big)) > 16 * 1024 and c.post(url("/telemetria"), json=big).status_code == 200
    too_big = {"eventos": [{"k": "mov", "pad": "x" * 1000} for _ in range(400)]}      # ≈ 400 KB: past the usage limit
    assert c.post(url("/telemetria"), json=too_big).status_code == 413
    assert c.post(url("/respuestas"), json={"msg_id": "m" * 10, "fila": "A-1", "texto": "x" * 20000}).status_code == 413   # answers keep their small limit


@pytest.mark.parametrize("body", [{"eventos": "no"}, {"eventos": {"a": 1}}, {"otro": []}, [], "x", {"eventos": None}])
def test_a_body_that_is_not_a_list_of_events_is_a_400(stack, body):
    assert make_client(stack, usage=FakeUsage()).post(url("/telemetria"), json=body).status_code == 400


def test_the_summary_reads_the_days_asked_and_refuses_nonsense(stack):
    usage = FakeUsage()
    c = make_client(stack, usage=usage)
    assert c.get(url("/telemetria?dias=7")).json() == {"dias": 7, "eventos": 7}
    assert c.get(url("/telemetria")).json()["dias"] == 30
    for bad in ("0", "367", "abc", "-1", "1.5", "99999999999999"):
        assert c.get(url(f"/telemetria?dias={bad}")).status_code == 400
    assert [d for d, _ in usage.asked] == [7, 30]


def test_the_profile_may_refuse_a_batch_and_that_is_a_400(stack):
    class Strict(FakeUsage):
        def append(self, events, now):
            raise ValueError("too many")
    assert make_client(stack, usage=Strict()).post(url("/telemetria"), json={"eventos": []}).status_code == 400


def test_usage_obeys_the_gate_and_a_read_only_tailnet_may_read_but_never_write(stack):
    c = make_client(stack, usage=FakeUsage())
    assert c.get("/telemetria").status_code == 404                                          # no secret
    remote = make_client(stack, remote=True, read_only=True, peer="100.64.0.77", usage=FakeUsage())
    assert remote.get(url("/telemetria?dias=7")).status_code == 200
    assert remote.post(url("/telemetria"), json={"eventos": []}).status_code == 405
    assert c.get(url("/telemetria"), headers={"host": "evil.example"}).status_code == 403


def test_without_a_usage_log_the_route_does_not_exist(stack):
    assert make_client(stack).get(url("/telemetria")).status_code == 404
    assert make_client(stack).post(url("/telemetria"), json={"eventos": []}).status_code == 404
