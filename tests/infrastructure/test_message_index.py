"""The read side over the index: search, one message, a thread, a day. Nothing here can write."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from panoptic_board.infrastructure.sqlite import engine as eng
from panoptic_board.infrastructure.sqlite.ingest import Indexer
from panoptic_board.infrastructure.sqlite.message_index import SqliteMessageIndex

from feedkit import T0


@pytest.fixture
def index(db_path, feeds):
    feeds.write(1, body="configurar tailscale en el servidor", session="a", ts="2026-12-10T08:00:00.000000-05:00")
    feeds.write(2, body="otra cosa sin relación", session="a", ts="2026-12-10T09:00:00.000000-05:00")
    feeds.write(3, body="el túnel de Tailscale cayó", session="b", type="moises", ts="2026-12-11T10:00:00.000000-05:00")
    feeds.write(4, body="nada que ver", session="b", ts="2026-12-11T11:00:00.000000-05:00")
    feeds.write(5, body="tailscale otra vez", session="a", ts="2026-12-12T12:00:00.000000-05:00")
    Indexer(db_path, feeds.source, clock=lambda: T0).run()
    e = eng.open_readonly(db_path)
    yield SqliteMessageIndex(e)
    e.dispose()


def test_search_finds_the_term_newest_first_with_a_snippet(index):
    hits, nxt = index.search("tailscale", limit=10, before=None)
    assert [h["id"] for h in hits] == ["feed-5", "feed-3", "feed-1"] and nxt is None
    assert "«tailscale»" in hits[0]["snippet"].lower() and hits[0]["day"] == "2026-12-12"
    assert set(hits[0]) >= {"id", "seq", "ts", "author", "type", "day", "session_id", "snippet", "shown"}


def test_search_pages_with_a_cursor(index):
    page1, nxt = index.search("tailscale", limit=2, before=None)
    assert [h["id"] for h in page1] == ["feed-5", "feed-3"] and nxt == 3
    page2, nxt2 = index.search("tailscale", limit=2, before=nxt)
    assert [h["id"] for h in page2] == ["feed-1"] and nxt2 is None


def test_search_ignores_case_and_diacritics_and_ands_the_words(index):
    assert [h["id"] for h in index.search("TUNEL tailscale", 10, None)[0]] == ["feed-3"]
    assert index.search("tailscale zzzz", 10, None)[0] == []


@pytest.mark.parametrize("q", ['"', "tail*", "NEAR(", "a AND", "(((", "x:y", "'; DROP TABLE message;--", "", "   ", "-", "OR OR"])
def test_hostile_or_malformed_queries_never_raise(index, q):
    hits, _ = index.search(q, 10, None)
    assert isinstance(hits, list)


def test_get_message_returns_the_header_and_the_whole_body(index):
    m = index.get_message("feed-3", max_body=1000)
    assert m["body"] == "el túnel de Tailscale cayó" and m["truncated"] is False
    assert m["meta"]["author"] == "Opus" and m["meta"]["leido"] is False and m["type"] == "moises"
    assert index.get_message("feed-999", 1000) is None


def test_a_long_body_is_cut_and_says_so(db_path, feeds):
    feeds.write(1, body="x" * 5000)
    Indexer(db_path, feeds.source, clock=lambda: T0).run()
    e = eng.open_readonly(db_path)
    m = SqliteMessageIndex(e).get_message("feed-1", max_body=1000)
    e.dispose()
    assert len(m["body"]) == 1000 and m["truncated"] is True and m["body_chars"] == 5000


def test_a_thread_is_one_session_newest_first_and_pages(index):
    msgs, nxt = index.get_thread("a", limit=2, before=None)
    assert [m["id"] for m in msgs] == ["feed-5", "feed-2"] and nxt == 2
    rest, nxt2 = index.get_thread("a", limit=2, before=nxt)
    assert [m["id"] for m in rest] == ["feed-1"] and nxt2 is None
    assert msgs[0]["text"] == "tailscale otra vez"


def test_a_day_lists_its_shown_messages(index):
    msgs, _ = index.get_day("2026-12-11", limit=10, before=None)
    assert [m["id"] for m in msgs] == ["feed-4", "feed-3"]
    assert index.get_day("2020-01-01", 10, None)[0] == []


def test_the_days_index_counts_shown_messages(index):
    assert index.list_days() == [
        {"day": "2026-12-12", "first": 5, "last": 5, "n": 1},
        {"day": "2026-12-11", "first": 3, "last": 4, "n": 2},
        {"day": "2026-12-10", "first": 1, "last": 2, "n": 2},
    ]


def test_the_status_reports_the_watermark(index):
    s = index.status()
    assert s["messages"] == 5 and s["watermark"] == 5 and s["schema_version"] >= 1


def test_the_index_cannot_write(index):
    with pytest.raises(OperationalError):
        with index.engine.connect() as c:
            c.execute(text("DELETE FROM message"))


def test_thread_and_day_items_carry_the_session_title(db_path, feeds):
    feeds.write(1, session="a")
    feeds.source.session_titles = lambda: {"a": "Mi sesión"}
    Indexer(db_path, feeds.source, clock=lambda: T0).run()
    e = eng.open_readonly(db_path)
    ix = SqliteMessageIndex(e)
    assert ix.get_thread("a", 5, None)[0][0]["session_title"] == "Mi sesión"
    assert ix.get_day("2026-12-12", 5, None)[0][0]["session_title"] == "Mi sesión"
    e.dispose()


def test_the_sessions_list_counts_shown_messages_and_lists_their_days(index):
    got = {s["session_id"]: s for s in index.list_sessions()}
    assert got["a"]["n"] == 3 and got["a"]["dias"] == ["2026-12-10", "2026-12-12"]
    assert got["b"]["n"] == 2 and got["b"]["dias"] == ["2026-12-11"]
    assert index.list_sessions()[0]["session_id"] == "a"          # most recently active first
