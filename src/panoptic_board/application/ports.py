"""What the application needs from the outside world, as plain protocols. Adapters live in infrastructure and profiles."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, ContextManager, Protocol, Sequence

from ..domain.conversation.message import Message


@dataclass(frozen=True)
class SourceEntry:
    """A message as read from its source, with the file facts the indexer needs to notice a rewrite."""
    message: Message
    mtime_ns: int
    size: int


class MessageSource(Protocol):
    def list_seqs(self) -> list[int]:
        """Every message sequence number that exists, ascending. Costly on a big folder: used to build, not per tick."""

    def stat(self, seq: int) -> tuple[int, int] | None:
        """(mtime_ns, size) of one message, or None when it does not exist. Cheap."""

    def read(self, seq: int) -> SourceEntry | None:
        """The message, or None when it is missing, still half written or not a message."""

    def session_titles(self) -> dict[str, str]:
        """A readable title for each session id the source knows (may be empty)."""


class VisibilityPolicy(Protocol):
    def shown(self, day_messages: Sequence[Message]) -> set[int]:
        """The sequence numbers of one day's messages that the user-facing history shows.

        A policy may also have `marks(day_messages) -> {seq: (word, ...)}`: what it knows about a message it keeps, which only it can
        tell from the whole day (for instance that the message arrived late). The words travel with the message to the presenter."""


class MessagePresenter(Protocol):
    def present(self, item: dict) -> dict:
        """How one indexed message reads on the history page: `who`, `title` and `text`, plus any mark the profile knows
        (it is carried to the row as it is). `item` is the index row (`type`, `text`, `session_id`, ...)."""


@dataclass(frozen=True)
class PendingSnapshot:
    """The open questions and actions of a board, as the source has them right now."""
    version: str
    rows: list[dict] = field(default_factory=list)       # each: id, kind, grp, closed, since, data


class PendingSource(Protocol):
    def read(self) -> PendingSnapshot: ...


class CardSource(Protocol):
    def read(self) -> list[dict]:
        """Each: id, estado, data."""


class MessageIndex(Protocol):
    """The read side over the indexed conversations. Implementations must never write."""

    def search(self, q: str, limit: int, before: int | None) -> tuple[list[dict], int | None]: ...
    def get_message(self, id: str, max_body: int) -> dict | None: ...
    def get_thread(self, session_id: str, limit: int, before: int | None) -> tuple[list[dict], int | None]: ...
    def get_day(self, day: str, limit: int, before: int | None) -> tuple[list[dict], int | None]: ...
    def list_days(self) -> list[dict]: ...
    def list_sessions(self) -> list[dict]: ...
    def list_pending(self, kind: str | None, open_only: bool, limit: int) -> list[dict]: ...
    def get_row(self, id: str) -> dict | None: ...
    def list_cards(self, limit: int) -> list[dict]: ...
    def status(self) -> dict: ...


class BoardSource(Protocol):
    """Where the board's model comes from. `compute` is the costly part; `fingerprint` must be cheap and change whenever
    the model would: the cache keeps one answer per fingerprint."""

    def fingerprint(self) -> str: ...

    def compute(self, now: str) -> dict:
        """The whole model, as plain JSON-able data."""


class AnswerTray(Protocol):
    """The page's answers waiting for an agent: the only thing the server ever writes."""

    def enqueue(self, msg_id: str, row: str, text: str, now: str) -> bool:
        """True when new, False when this msg_id was already taken. ValueError when the input is not acceptable."""

    def states(self) -> dict[str, dict]: ...


class AnswerLogTx(Protocol):
    def events(self) -> list[dict]: ...

    def append(self, event: dict) -> None: ...


class AnswerLog(Protocol):
    """Where the answer events are kept. `transaction()` takes the turn among every writer of the log, in any process."""

    def transaction(self) -> ContextManager[AnswerLogTx]: ...


class BoardStore(Protocol):
    """The board file, written by one change at a time: lock, re-read, change, prove, bump the version, replace."""

    def mutate(self, change: Callable[[dict], object], *, target: str, now: str, added: bool = False, removed: bool = False,
               upsert: bool = False) -> dict: ...

    def load(self) -> dict: ...


@dataclass(frozen=True)
class Asset:
    """One file the page asks for beside itself. `headers` may replace the page's hardening ones (a preview that loads its renderer)."""
    body: bytes
    content_type: str
    headers: dict = field(default_factory=dict)


class AssetSource(Protocol):
    """The files a profile hands to the page it serves: history days, usage figures, document previews. Read-only. The server only
    passes on a name that stays inside its folder (`/`-separated, no `..`, no hidden or drive-like part); the profile decides what exists.
    A source may also have `see_board(snapshot)`: it is called with the board answer being served before each lookup, so a profile can let
    only what that board links be read (a document preview) instead of everything its folder holds. Computing that answer can be slow, so a
    source that has `see_board` may also have `needs_board(name) -> bool`: when it answers `False` for a name, that lookup is served
    without fetching the board (history days and usage figures do not depend on it). Anything else, a missing method, an error or a
    non-`False` answer, means the board is fetched as before (fail closed)."""

    def lookup(self, name: str) -> Asset | None: ...


class UsageLog(Protocol):
    """The page's own usage figures: batches of events in, a summary of the last days out. The profile owns the format and the privacy rule."""

    def append(self, events: list, now: str) -> dict:
        """Stores a batch and says what it took (`{"guardados": n, "rechazados": n}`); ValueError when the batch itself is not acceptable."""

    def summary(self, days: int, now: str) -> dict: ...


class EditorOpener(Protocol):
    """Opens one document the board links in the user's editor, on this machine. The server hands over only a path that passed its own
    shape check (no `..`, no UNC, no scheme, no control character) and the board model it is serving; the profile decides whether that
    board links exactly this path and whether it is a file, and starts the editor. A process start: never with a shell."""

    def open(self, path: str, data: bytes) -> bool:
        """True when the editor was asked to open it; False when the board does not link it or it is not a file."""


class PageShell(Protocol):
    """The board's own page, filled with the model the server holds (the same model `/api/v1/board` answers)."""

    def render(self, data: bytes, *, version: str, base: str) -> str:
        """`data`: the model as JSON. `version`: the board version it is. `base`: `http://<host>/<secret>`, where the page is served."""
