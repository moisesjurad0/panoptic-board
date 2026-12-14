"""The composition root: the one place that knows which adapter serves which port."""
from __future__ import annotations

from .application.queries.chats import ChatQueries
from .infrastructure.sqlite.engine import open_readonly
from .infrastructure.sqlite.ingest import Indexer
from .infrastructure.sqlite.message_index import SqliteMessageIndex
from .profiles import Profile


def build_indexer(profile: Profile, **options) -> Indexer:
    return Indexer(profile.db_path, profile.message_source, profile.policy, pending=profile.pending, cards=profile.cards, **options)


def build_queries(profile: Profile) -> ChatQueries:
    """Read-only handlers over the profile's index. The connection is opened `mode=ro`: these handlers cannot write."""
    return ChatQueries(SqliteMessageIndex(open_readonly(profile.db_path)))
