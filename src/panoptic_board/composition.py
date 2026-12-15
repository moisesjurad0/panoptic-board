"""The composition root: the one place that knows which adapter serves which port."""
from __future__ import annotations

from dataclasses import dataclass

from .application.events import EventBus
from .application.queries.board import BoardService
from .application.queries.chats import ChatQueries
from .infrastructure.sqlite.engine import open_readonly
from .infrastructure.sqlite.ingest import Indexer
from .infrastructure.sqlite.message_index import SqliteMessageIndex
from .profiles import Profile


def build_indexer(profile: Profile, **options) -> Indexer:
    return Indexer(profile.db_path, profile.message_source, profile.policy, pending=profile.pending, cards=profile.cards, **options)


def build_queries(profile: Profile) -> ChatQueries:
    """Read-only handlers over the profile's index. The connection is opened `mode=ro`: these handlers cannot write."""
    return ChatQueries(SqliteMessageIndex(open_readonly(profile.db_path)), profile.presenter)


@dataclass(frozen=True)
class HttpParts:
    """What every listener shares: one set of queries, one board cache, one tray, one bus (so a page on either listener hears the same events)."""
    queries: ChatQueries
    board: BoardService | None
    tray: object | None
    bus: EventBus | None = None
    page: object | None = None
    assets: object | None = None
    usage: object | None = None
    opener: object | None = None


def build_http_parts(profile: Profile) -> HttpParts:
    return HttpParts(build_queries(profile), BoardService(profile.board) if profile.board is not None else None, profile.tray,
                     EventBus(), profile.page, profile.assets, profile.usage, getattr(profile, "opener", None))


def build_http_app(profile: Profile, *, secret: str, listener, parts: HttpParts | None = None, framing: str = "vscode"):
    """The FastAPI application of one listener. FastAPI is imported only here, when a server is asked for."""
    from .interface.http.app import create_app
    parts = parts or build_http_parts(profile)
    return create_app(secret=secret, listener=listener, queries=parts.queries, board=parts.board, tray=parts.tray, bus=parts.bus,
                      page=parts.page, assets=parts.assets, usage=parts.usage, opener=parts.opener, framing=framing)
