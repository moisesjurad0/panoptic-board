"""The MCP tools: read-only by construction, bounded, and honest about errors."""
import asyncio
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from panoptic_board import composition, profiles
from panoptic_board.infrastructure.sqlite.ingest import Indexer
from panoptic_board.interface.mcp.server import TOOLS, build_server

from feedkit import T0, feed_text


@pytest.fixture
def stack(tmp_path):
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    for n, body in enumerate(["hablemos de tailscale", "otra cosa", "tailscale de nuevo"], start=1):
        (feeds / f"feed-{n}.md").write_text(feed_text(n, body=body, session="s1"), encoding="utf-8")
    profile = profiles.load("generic", feeds=feeds, db=tmp_path / "x.sqlite")
    composition.build_indexer(profile).run()
    queries = composition.build_queries(profile)
    return build_server(queries), queries


def call(server, name, **args):
    return asyncio.run(server.call_tool(name, args))


def payload(result):
    return json.loads(result.content[0].text)


def test_the_seven_read_tools_are_exposed(stack):
    server, _ = stack
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {"search_messages", "get_message", "get_thread", "get_day", "list_pending", "get_row", "list_cards", "chat_status"}
    assert names == set(TOOLS)


def test_every_tool_declares_itself_read_only_and_closed_world(stack):
    server, _ = stack
    for tool in asyncio.run(server.list_tools()):
        assert tool.annotations.read_only_hint is True and tool.annotations.destructive_hint is False, tool.name
        assert tool.annotations.open_world_hint is False, tool.name


def test_no_tool_name_suggests_a_write(stack):
    server, _ = stack
    for tool in asyncio.run(server.list_tools()):
        assert not any(w in tool.name for w in ("write", "set", "add", "delete", "update", "send", "create", "drop", "close"))


def test_search_returns_hits_newest_first(stack):
    out = payload(call(stack[0], "search_messages", q="tailscale"))
    assert [h["id"] for h in out["items"]] == ["feed-3", "feed-1"] and out["truncated"] is False


def test_get_message_get_thread_and_get_day(stack):
    server, _ = stack
    assert payload(call(server, "get_message", id="feed-2"))["body"] == "otra cosa"
    assert [m["id"] for m in payload(call(server, "get_thread", session_id="s1", limit=2))["items"]] == ["feed-3", "feed-2"]
    day = payload(call(server, "get_day", day="2026-12-12"))
    assert day["dia"] == "2026-12-12" and [m["id"] for m in day["mensajes"]] == [3, 2, 1]


def test_an_invalid_question_is_a_tool_error_with_a_message_the_model_can_act_on(stack):
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="AAAA-MM-DD"):
        call(stack[0], "get_day", day="ayer")
    with pytest.raises(ToolError, match="no existe"):
        call(stack[0], "get_message", id="feed-404")


def test_the_limit_is_clamped_by_the_handler(stack):
    out = payload(call(stack[0], "search_messages", q="tailscale", limit=100000))
    assert len(out["items"]) == 2


def test_list_pending_and_cards_are_empty_without_a_board(stack):
    server, _ = stack
    assert payload(call(server, "list_pending")) == {"items": []} and payload(call(server, "list_cards")) == {"items": []}


def test_chat_status_reports_the_index(stack):
    status = payload(call(stack[0], "chat_status"))
    assert status["messages"] == 3 and status["watermark"] == 3


def test_the_connection_behind_the_tools_cannot_write(stack):
    _, queries = stack
    with pytest.raises(OperationalError):
        with queries.index.engine.connect() as con:
            con.execute(text("DELETE FROM message"))
    assert payload(call(stack[0], "chat_status"))["messages"] == 3
