"""The read handlers: they validate what comes in, cap what goes out, and never reach for more than the port gives."""
import json

import pytest

from panoptic_board.application.queries import view_models
from panoptic_board.application.queries.chats import MAX_BYTES, MAX_LIMIT, ChatQueries, InvalidQuery


class FakeIndex:
    def __init__(self):
        self.calls = []
        self.items = [{"seq": n, "id": f"feed-{n}", "ts": "2026-12-12T05:00:00.000000-05:00", "author": "Opus", "type": "nota",
                       "day": "2026-12-12", "session_id": "s", "shown": True, "text": "x" * 1000, "text_chars": 1000,
                       "truncated": False, "snippet": "…«hola»…"} for n in range(100, 0, -1)]

    def _page(self, limit, before):
        rows = [i for i in self.items if before is None or i["seq"] < before]
        more = len(rows) > limit
        rows = rows[:limit]
        return rows, (rows[-1]["seq"] if more else None)

    def search(self, q, limit, before):
        self.calls.append(("search", q, limit, before))
        return self._page(limit, before)

    def get_message(self, id, max_body):
        self.calls.append(("get_message", id, max_body))
        return {"id": id, "body": "b"} if id == "feed-1" else None

    def get_thread(self, session_id, limit, before):
        self.calls.append(("get_thread", session_id, limit, before))
        return self._page(limit, before)

    def get_day(self, day, limit, before):
        self.calls.append(("get_day", day, limit, before))
        return self._page(limit, before)

    def list_days(self):
        return [{"day": "2026-12-12", "first": 1, "last": 9, "n": 9}]

    def list_sessions(self):
        return [{"session_id": "abcdefghijkl", "title": None, "carpeta": "C:/x", "n": 9, "dias": ["2026-12-12"]}]

    def list_pending(self, kind, open_only, limit):
        self.calls.append(("list_pending", kind, open_only, limit))
        return [{"id": "A"}]

    def get_row(self, id):
        return {"id": id} if id == "A" else None

    def list_cards(self, limit):
        self.calls.append(("list_cards", limit))
        return []

    def status(self):
        return {"messages": 100}


@pytest.fixture
def q():
    fake = FakeIndex()
    return ChatQueries(fake), fake


def test_the_default_limit_is_twenty_and_the_ceiling_is_enforced(q):
    queries, fake = q
    queries.search_messages("hola")
    queries.search_messages("hola", limit=10_000)
    queries.search_messages("hola", limit=0)
    assert [c[2] for c in fake.calls] == [20, MAX_LIMIT, 1]


def test_a_response_never_exceeds_its_byte_budget_and_says_how_to_continue(q):
    queries, _ = q
    out = queries.get_thread("s", limit=MAX_LIMIT)
    assert len(json.dumps(out, ensure_ascii=False).encode()) <= MAX_BYTES + 2000
    assert out["truncated"] is True and out["next"] == out["items"][-1]["seq"]
    follow = queries.get_thread("s", limit=MAX_LIMIT, before=out["next"])
    assert follow["items"][0]["seq"] < out["items"][-1]["seq"]


def test_a_small_page_is_not_truncated(q):
    queries, _ = q
    out = queries.search_messages("hola", limit=3)
    assert len(out["items"]) == 3 and out["truncated"] is False and out["next"] == out["items"][-1]["seq"]


@pytest.mark.parametrize("bad", ["2026-1-1", "../etc", "2026-12-12 ", "20261212", "2026-12-12; DROP"])
def test_a_day_must_look_like_a_day(q, bad):
    with pytest.raises(InvalidQuery):
        q[0].get_day(bad)


@pytest.mark.parametrize("bad", ["", "a/b", "a\\b", "x" * 81, "a b", "a\x00b"])
def test_ids_are_restricted(q, bad):
    for call in (q[0].get_message, q[0].get_row, q[0].get_thread):
        with pytest.raises(InvalidQuery):
            call(bad)


def test_an_unknown_message_or_row_is_a_clear_error_not_a_none(q):
    with pytest.raises(InvalidQuery, match="no existe"):
        q[0].get_message("feed-999")
    with pytest.raises(InvalidQuery, match="no existe"):
        q[0].get_row("ZZ")
    assert q[0].get_row("A") == {"id": "A"}


def test_kind_is_validated_and_open_only_defaults_to_true(q):
    queries, fake = q
    queries.list_pending()
    queries.list_pending(kind="decision", open_only=False, limit=5)
    assert fake.calls == [("list_pending", None, True, 50), ("list_pending", "decision", False, 5)]
    with pytest.raises(InvalidQuery):
        queries.list_pending(kind="'; drop")


def test_the_search_text_has_a_ceiling(q):
    with pytest.raises(InvalidQuery):
        q[0].search_messages("x" * 501)


def test_the_day_view_has_the_shape_the_page_loads_today():
    items = [{"seq": 9, "id": "feed-9", "ts": "2026-12-12T05:22:23.868000-05:00", "author": "Opus", "type": "nota", "session_id": "s1",
              "text": "hola", "session_title": "Mi sesión"},
             {"seq": 8, "id": "feed-8", "ts": "2026-12-12T05:20:00.000000-05:00", "author": "Moisés", "type": "moises", "session_id": "s2",
              "text": "dime", "session_title": None}]
    view = view_models.day_view("2026-12-12", items)
    assert view == {"dia": "2026-12-12", "mensajes": [
        {"id": 9, "t": "12-12 05:22", "who": "opus", "title": "", "text": "hola", "sesion": "Mi sesión"},
        {"id": 8, "t": "12-12 05:20", "who": "moises", "title": "", "text": "dime", "sesion": "s2"},
    ]}


def test_the_index_view_has_the_shape_the_page_loads_today():
    view = view_models.index_view([{"day": "2026-12-12", "first": 1, "last": 9, "n": 9}], [{"nombre": "x", "carpeta": "", "n": 9, "dias": ["2026-12-12"]}],
                                  generated="2026-12-13 10:00")
    assert view == {"generado": "2026-12-13 10:00", "total": 9, "dias": [{"dia": "2026-12-12", "first": 1, "last": 9, "n": 9}],
                    "sesiones": [{"nombre": "x", "carpeta": "", "n": 9, "dias": ["2026-12-12"]}]}


def test_the_day_view_query_returns_the_shape_with_a_cursor(q):
    queries, _ = q
    out = queries.get_day("2026-12-12", limit=2)
    assert set(out) >= {"dia", "mensajes", "next", "truncated"} and len(out["mensajes"]) == 2


def test_the_history_index_query_names_untitled_sessions_by_their_short_id(q):
    out = q[0].history_index("2026-12-13 10:00")
    assert out["total"] == 9 and out["sesiones"] == [{"nombre": "abcdefgh", "carpeta": "C:/x", "n": 9, "dias": ["2026-12-12"]}]


class _NoticePresenter:
    """A profile's presenter: it decides who a message is and what its title and text are; the session label stays the index's."""

    def present(self, item):
        if item["text"].startswith("<aviso>"):
            return {"who": "aviso", "title": "Un aviso", "text": item["text"][7:]}
        return {"who": "moises" if item.get("type") == "moises" else "opus", "title": "", "text": item["text"]}


def test_a_profile_presenter_decides_who_title_and_text_of_each_row():
    items = [{"seq": 2, "id": "feed-2", "ts": "2026-12-12T05:22:00.000000-05:00", "type": "moises", "session_id": "s1",
              "text": "<aviso>tarea lista", "session_title": "Mi sesión"},
             {"seq": 1, "id": "feed-1", "ts": "2026-12-12T05:20:00.000000-05:00", "type": "moises", "session_id": "s1",
              "text": "hola", "session_title": "Mi sesión"}]
    view = view_models.day_view("2026-12-12", items, _NoticePresenter())
    assert view["mensajes"] == [
        {"id": 2, "t": "12-12 05:22", "who": "aviso", "title": "Un aviso", "text": "tarea lista", "sesion": "Mi sesión"},
        {"id": 1, "t": "12-12 05:20", "who": "moises", "title": "", "text": "hola", "sesion": "Mi sesión"}]


def test_a_presenter_can_add_a_field_to_a_row_and_the_truncation_mark_survives():
    class Late:
        def present(self, item):
            return {"who": "moises", "title": "", "text": item["text"], "tarde": True}
    items = [{"seq": 1, "id": "feed-1", "ts": "2026-12-12T05:20:00.000000-05:00", "type": "moises", "session_id": "s", "text": "x",
              "session_title": None, "truncated": True}]
    row = view_models.day_view("2026-12-12", items, Late())["mensajes"][0]
    assert row["tarde"] is True and row["truncado"] is True and row["sesion"] == "s"


def test_the_day_query_uses_the_presenter_it_was_built_with():
    out = ChatQueries(FakeIndex(), presenter=_NoticePresenter()).get_day("2026-12-12", limit=1)
    assert out["mensajes"][0]["who"] == "opus"           # the fake rows are type «nota», and a presenter was consulted without breaking the shape
    assert set(out["mensajes"][0]) == {"id", "t", "who", "title", "text", "sesion"}


class _TagPresenter:
    """Needs the whole text: a notice is told by its closing tag, which a cut preview does not have."""

    def present(self, item):
        closed = item["text"].endswith("</n>")
        return {"who": "aviso" if closed else "moises", "title": "cerrado" if closed else "", "text": item["text"]}


class _OneBigMessage(FakeIndex):
    def __init__(self):
        super().__init__()
        self.body = "<n>" + "x" * 5000 + "</n>"
        self.items = [{"seq": 7, "id": "feed-7", "ts": "2026-12-12T05:00:00.000000-05:00", "author": "M", "type": "moises", "day": "2026-12-12",
                       "session_id": "s", "shown": True, "text": self.body[:4000], "text_chars": len(self.body), "truncated": True, "session_title": None}]

    def get_message(self, id, max_body):
        self.calls.append(("get_message", id, max_body))
        return {"id": id, "body": self.body[:max_body]}


def test_a_presenter_sees_the_whole_text_of_a_cut_message_and_the_row_stays_as_short_as_the_preview():
    index = _OneBigMessage()
    row = ChatQueries(index, presenter=_TagPresenter()).get_day("2026-12-12", limit=5)["mensajes"][0]
    assert (row["who"], row["title"]) == ("aviso", "cerrado")             # classified on the full text
    assert len(row["text"]) == 4000 and row["truncado"] is True            # and still sent as short as before
    assert ("get_message", "feed-7", 256 * 1024) in index.calls


def test_without_a_presenter_a_cut_message_is_not_read_again():
    index = _OneBigMessage()
    ChatQueries(index).get_day("2026-12-12", limit=5)
    assert not [c for c in index.calls if c[0] == "get_message"]
