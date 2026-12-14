"""The MCP server: read-only tools over the indexed chats and the pending rows (stdio).

Nothing here writes: the handlers sit on a connection opened `mode=ro`, every tool says so in its annotations, and a
question the handlers cannot answer comes back as a tool error with a message the model can act on.
"""
from __future__ import annotations

from functools import wraps

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ...application.queries.chats import ChatQueries, InvalidQuery

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
TOOLS = ("search_messages", "get_message", "get_thread", "get_day", "list_pending", "get_row", "list_cards", "chat_status")

INSTRUCTIONS = ("Read-only access to the board's conversations and pending rows. Start with search_messages, then get_message / "
                "get_thread / get_day for the surroundings. Results are capped: follow `next` (a sequence number) as `before` to continue.")


def _guard(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except InvalidQuery as exc:
            raise ToolError(str(exc)) from exc
    return run


def build_server(queries: ChatQueries) -> MCPServer:
    server = MCPServer("panoptic-chats", instructions=INSTRUCTIONS)
    tool = lambda fn: server.tool(annotations=READ_ONLY)(_guard(fn))   # noqa: E731

    @tool
    def search_messages(q: str, limit: int = 20, before: int | None = None) -> dict:
        """Full-text search over every message, newest first. Words are ANDed; case and accents are ignored. Pass `next` back as `before` for more."""
        return queries.search_messages(q, limit, before)

    @tool
    def get_message(id: str) -> dict:
        """One message with its whole header (`meta`) and body (cut at 256 KB, with `truncated: true`). `id` looks like feed-1234."""
        return queries.get_message(id)

    @tool
    def get_thread(session_id: str, limit: int = 20, before: int | None = None) -> dict:
        """The messages of one session, newest first, with a preview of each body."""
        return queries.get_thread(session_id, limit, before)

    @tool
    def get_day(day: str, limit: int = 20, before: int | None = None) -> dict:
        """The messages the history shows for one day (AAAA-MM-DD), newest first, in the shape the page loads."""
        return queries.get_day(day, limit, before)

    @tool
    def list_pending(kind: str | None = None, open_only: bool = True, limit: int = 50) -> dict:
        """Decisions, actions and other pending rows. `kind`: decision, action, inbox or doc. Open rows only unless open_only is false."""
        return {"items": queries.list_pending(kind, open_only, limit)}

    @tool
    def get_row(id: str) -> dict:
        """One pending row by id, with every field it has."""
        return queries.get_row(id)

    @tool
    def list_cards(limit: int = 100) -> dict:
        """The cards and their state."""
        return {"items": queries.list_cards(limit)}

    @tool
    def chat_status() -> dict:
        """How many messages are indexed, up to which sequence number, and when each projection last ran."""
        return queries.status()

    return server


def serve(queries: ChatQueries) -> None:  # pragma: no cover - a blocking loop over stdio
    build_server(queries).run("stdio")
