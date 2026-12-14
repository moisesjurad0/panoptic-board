"""The in-process bus behind `/api/v1/events`: ordered events, a new listener is told the current state, a slow one cannot hold the rest."""
import threading
import time

import pytest

from panoptic_board.application.events import EventBus, TooManyClients


def test_events_get_increasing_ids_and_reach_every_listener():
    bus = EventBus()
    a, b = bus.subscribe(), bus.subscribe()
    first = bus.publish("board", {"version": "v1"})
    second = bus.publish("chats", {"day": "2026-12-14", "last_id": 9})
    assert second.id == first.id + 1
    for sub in (a, b):
        assert [(e.kind, e.data) for e in (sub.get(0.1), sub.get(0.1))] == [("board", {"version": "v1"}), ("chats", {"day": "2026-12-14", "last_id": 9})]
        assert sub.get(0.01) is None


def test_a_new_listener_is_first_told_the_latest_event_of_each_kind():
    bus = EventBus()
    bus.publish("board", {"version": "v1"})
    bus.publish("board", {"version": "v2"})
    bus.publish("chats", {"day": "d", "last_id": 3})
    late = bus.subscribe()
    got = [late.get(0.1), late.get(0.1)]
    assert {(e.kind, e.data["version"] if e.kind == "board" else e.data["last_id"]) for e in got} == {("board", "v2"), ("chats", 3)}
    assert late.get(0.01) is None


def test_the_number_of_listeners_is_counted_and_capped():
    bus = EventBus(max_clients=2)
    a, b = bus.subscribe(), bus.subscribe()
    assert bus.clients() == 2
    with pytest.raises(TooManyClients):
        bus.subscribe()
    a.close()
    assert bus.clients() == 1
    bus.subscribe()                                   # the freed place is usable again
    a.close()                                         # closing twice counts once
    assert bus.clients() == 2 and b is not None


def test_a_listener_that_never_reads_loses_its_oldest_events_never_the_newest_and_never_blocks_the_publisher():
    bus = EventBus(backlog=3)
    slow = bus.subscribe()
    for n in range(10):
        bus.publish("chats", {"day": "d", "last_id": n})
    seen = []
    while (e := slow.get(0.01)) is not None:
        seen.append(e.data["last_id"])
    assert seen == [7, 8, 9]


def test_closing_the_bus_ends_every_wait():
    bus = EventBus()
    sub = bus.subscribe()
    out = []
    t = threading.Thread(target=lambda: out.append(sub.get(5)))
    t.start()
    time.sleep(0.1)
    bus.close()
    t.join(2)
    assert not t.is_alive() and out == [None] and sub.closed
    with pytest.raises(TooManyClients):               # nobody joins a closed bus
        bus.subscribe()


def test_one_peer_cannot_take_every_place_and_lock_the_others_out():
    bus = EventBus(max_clients=10, max_per_peer=3)
    mine = [bus.subscribe(peer="100.64.0.1") for _ in range(3)]
    with pytest.raises(TooManyClients):
        bus.subscribe(peer="100.64.0.1")
    other = bus.subscribe(peer="100.64.0.2")            # a second peer still gets in
    assert bus.clients() == 4
    mine[0].close()
    assert bus.subscribe(peer="100.64.0.1")             # and the first one's closed place is its own again
    other.close()


def test_the_global_ceiling_still_holds_across_peers():
    bus = EventBus(max_clients=3, max_per_peer=2)
    bus.subscribe(peer="a"), bus.subscribe(peer="a"), bus.subscribe(peer="b")
    with pytest.raises(TooManyClients):
        bus.subscribe(peer="c")


def test_the_tabs_of_one_machine_share_a_roomier_share_than_a_remote_peer():
    """Edge, the editor's Simple Browser and a few more tabs are all 127.0.0.1: they must not fight over four places."""
    bus = EventBus(max_clients=16, max_per_peer=4)
    local = [bus.subscribe(peer="127.0.0.1") for _ in range(8)]       # past the remote share of four
    assert len(local) == 8
    remote = [bus.subscribe(peer="100.64.0.1") for _ in range(4)]
    with pytest.raises(TooManyClients):
        bus.subscribe(peer="100.64.0.1")                              # a remote peer still has its four
    assert bus.clients() == 12


def test_the_loopback_share_is_bounded_too_and_the_global_ceiling_holds():
    bus = EventBus(max_clients=16, max_per_peer=4, loopback_per_peer=6)
    [bus.subscribe(peer="::1") for _ in range(6)]
    with pytest.raises(TooManyClients):
        bus.subscribe(peer="::1")
    [bus.subscribe(peer=f"100.64.0.{i}") for i in range(2, 4) for _ in range(4)]
    bus.subscribe(peer="100.64.0.9"), bus.subscribe(peer="100.64.0.9")        # 6 + 8 + 2 = 16: the ceiling is the whole server's
    with pytest.raises(TooManyClients):
        bus.subscribe(peer="100.64.0.9")
