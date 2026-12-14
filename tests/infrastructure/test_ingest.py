"""The projection of feed files into SQLite: complete, idempotent, and aware of how the files really arrive."""
import json

from sqlalchemy import text

from panoptic_board.infrastructure.sqlite import engine as eng
from panoptic_board.infrastructure.sqlite.ingest import Indexer

from feedkit import T0


def make(db_path, feeds, **kw):
    return Indexer(db_path, feeds.source, clock=lambda: T0, **kw)


def rows(db_path, sql):
    e = eng.open_readonly(db_path)
    with e.connect() as c:
        out = [tuple(r) for r in c.execute(text(sql))]
    e.dispose()
    return out


def test_a_first_run_projects_every_feed_with_its_whole_header(db_path, feeds):
    feeds.write(1, body="primero", ts="2026-07-15T11:01:00-05:00")
    feeds.write(2, body="segundo", session="s2")
    report = make(db_path, feeds).run()
    assert (report.added, report.watermark) == (2, 2)
    got = rows(db_path, "SELECT seq, id, day, body, session_id, json_extract(meta,'$.author'), shown FROM message ORDER BY seq")
    assert got == [(1, "feed-1", "2026-07-15", "primero", "s1", "Opus", 1), (2, "feed-2", "2026-12-12", "segundo", "s2", "Opus", 1)]


def test_a_second_run_changes_nothing(db_path, feeds):
    for i in (1, 2, 3):
        feeds.write(i)
    make(db_path, feeds).run()
    second = make(db_path, feeds).run()
    assert second.added == 0 and second.updated == 0
    assert rows(db_path, "SELECT count(*) FROM message") == [(3,)]
    assert rows(db_path, "SELECT count(*) FROM message_fts WHERE message_fts MATCH 'hola'") == [(3,)]


def test_the_watermark_and_the_run_are_recorded(db_path, feeds):
    feeds.write(5)
    make(db_path, feeds).run()
    [(name, mark, ms, err)] = rows(db_path, "SELECT name, watermark, last_ms, last_error FROM projection_state WHERE name='messages'")
    assert (name, mark, err) == ("messages", "5", None) and ms >= 0


def test_a_feed_that_lands_below_the_watermark_enters_on_the_next_run(db_path, feeds):
    for i in (1, 2, 3, 10, 11):
        feeds.write(i)
    ix = make(db_path, feeds, lookback=5)
    ix.run(mode="incremental")
    feeds.write(8)                                     # a hook that finished late: lower id, written after a higher one
    assert make(db_path, feeds, lookback=5).run(mode="incremental").added == 1
    assert rows(db_path, "SELECT seq FROM message ORDER BY seq") == [(1,), (2,), (3,), (8,), (10,), (11,)]


def test_the_cheap_run_misses_what_is_far_below_the_watermark_and_the_full_run_finds_it(db_path, feeds):
    for i in [*range(1, 12), *range(13, 31)]:
        feeds.write(i)
    make(db_path, feeds, lookback=5).run(mode="incremental")
    feeds.write(12, body="tarde")                       # far below the watermark: outside the cheap run's lookback
    assert make(db_path, feeds, lookback=5).run(mode="incremental").added == 0
    assert make(db_path, feeds, lookback=5).run(mode="full").added == 1
    assert (12,) in rows(db_path, "SELECT seq FROM message")


def test_a_feed_written_less_than_a_minute_ago_is_read_again(db_path, feeds):
    feeds.write(1, age=10, body="a medias")
    make(db_path, feeds).run()
    feeds.write(1, age=5, body="completo")              # the writer was still going
    report = make(db_path, feeds).run(mode="incremental")
    assert report.updated == 1
    assert rows(db_path, "SELECT body FROM message") == [("completo",)]
    assert rows(db_path, "SELECT count(*) FROM message_fts WHERE message_fts MATCH 'completo'") == [(1,)]
    assert rows(db_path, "SELECT count(*) FROM message_fts WHERE message_fts MATCH 'medias'") == [(0,)]


def test_a_young_file_that_does_not_parse_yet_is_retried_next_time(db_path, feeds):
    feeds.raw(1, "---\nid: 'feed-1'\n", age=3)         # half written
    make(db_path, feeds).run()
    assert rows(db_path, "SELECT count(*) FROM message") == [(0,)]
    feeds.write(1, age=2)
    assert make(db_path, feeds).run(mode="incremental").added == 1


def test_the_session_table_summarizes_each_conversation(db_path, feeds):
    feeds.write(1, ts="2026-12-12T05:00:00.000000-05:00", session="a")
    feeds.write(2, ts="2026-12-12T06:00:00.000000-05:00", session="a")
    feeds.write(3, session="b")
    make(db_path, feeds).run()
    assert rows(db_path, "SELECT session_id, n, first_ts < last_ts FROM session ORDER BY session_id") == [("a", 2, 1), ("b", 1, 0)]


def test_session_titles_from_the_source_are_stored(db_path, feeds):
    feeds.write(1, session="a")
    feeds.source.session_titles = lambda: {"a": "Mi sesión"}
    make(db_path, feeds).run()
    assert rows(db_path, "SELECT title FROM session") == [("Mi sesión",)]


class HideDuplicates:
    """A visibility policy that hides a message when it repeats the previous one of its day."""
    def shown(self, day_messages):
        seen, keep = set(), set()
        for m in day_messages:
            if m.body not in seen:
                keep.add(m.seq)
            seen.add(m.body)
        return keep


def test_the_visibility_policy_decides_shown_per_day_and_survives_a_second_run(db_path, feeds):
    feeds.write(1, body="igual")
    feeds.write(2, body="igual")
    feeds.write(3, body="otro", ts="2026-12-13T09:00:00.000000-05:00")
    make(db_path, feeds, policy=HideDuplicates()).run()
    assert rows(db_path, "SELECT seq, shown FROM message ORDER BY seq") == [(1, 1), (2, 0), (3, 1)]
    feeds.write(4, body="igual", ts="2026-12-13T10:00:00.000000-05:00")
    make(db_path, feeds, policy=HideDuplicates()).run(mode="incremental")
    assert rows(db_path, "SELECT seq, shown FROM message ORDER BY seq") == [(1, 1), (2, 0), (3, 1), (4, 1)]


def test_a_feed_that_is_not_a_message_never_enters(db_path, feeds):
    feeds.raw(1, "solo texto")
    feeds.write(2)
    make(db_path, feeds).run()
    assert rows(db_path, "SELECT seq FROM message") == [(2,)]


def test_the_meta_column_is_the_header_as_json(db_path, feeds):
    feeds.write(1)
    make(db_path, feeds).run()
    [(meta,)] = rows(db_path, "SELECT meta FROM message")
    assert json.loads(meta)["has_seconds"] is True and json.loads(meta)["session_id"] == "s1"


# ---------------------------------------------------------------- F4: what the live stream needs from a pass
def test_the_report_names_the_days_it_touched(db_path, feeds):
    feeds.write(1, ts="2026-07-15T11:01:00-05:00")
    feeds.write(2, ts="2026-07-16T11:01:00-05:00")
    report = make(db_path, feeds).run()
    assert report.days == ["2026-07-15", "2026-07-16"]
    assert make(db_path, feeds).run(mode="incremental").days == []


class MarkRepeats(HideDuplicates):
    """A policy that also marks what it keeps: the first of a repeated message says it was repeated."""
    def marks(self, day_messages):
        bodies = [m.body for m in day_messages]
        return {m.seq: ("repeated",) for m in day_messages if bodies.count(m.body) > 1 and m.seq in self.shown(day_messages)}


def test_a_policy_may_mark_the_messages_it_keeps_and_the_marks_reach_the_day_items(db_path, feeds):
    from panoptic_board.infrastructure.sqlite.message_index import SqliteMessageIndex
    feeds.write(1, body="igual")
    feeds.write(2, body="igual")
    feeds.write(3, body="otro")
    make(db_path, feeds, policy=MarkRepeats()).run()
    e = eng.open_readonly(db_path)
    items, _ = SqliteMessageIndex(e).get_day("2026-12-12", 10, None)
    e.dispose()
    assert {i["seq"]: i["marks"] for i in items} == {1: ["repeated"], 3: []}


def test_the_marks_follow_the_day_when_a_later_message_changes_them(db_path, feeds):
    feeds.write(1, body="solo")
    make(db_path, feeds, policy=MarkRepeats()).run()
    assert rows(db_path, "SELECT marks FROM message") == [("",)]
    feeds.write(2, body="solo")
    make(db_path, feeds, policy=MarkRepeats()).run(mode="incremental")
    assert rows(db_path, "SELECT seq, marks FROM message ORDER BY seq") == [(1, "repeated"), (2, "")]


def test_a_policy_without_marks_leaves_every_message_unmarked(db_path, feeds):
    feeds.write(1, body="a")
    make(db_path, feeds, policy=HideDuplicates()).run()
    assert rows(db_path, "SELECT marks FROM message") == [("",)]
