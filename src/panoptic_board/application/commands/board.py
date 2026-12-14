"""The commands that change the board file, as values, and the handler that runs them through the store.

Each command knows the one row it moves (the store proves nothing else did) and whether it adds one. The CLI builds these
from its arguments; any other adapter (the server, an agent) builds the same values, so the rules live in one place.
"""
from __future__ import annotations

from dataclasses import dataclass

from panoptic_board.application.ports import BoardStore
from panoptic_board.domain.board import model
from panoptic_board.domain.board.model import BoardError


@dataclass(frozen=True)
class AddRow:
    kind: str
    id: str
    group: str
    question: str
    recommendation: str = ""
    context: str = ""
    doc: dict | None = None


@dataclass(frozen=True)
class NoteRow:
    id: str
    text: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class GoRow:
    id: str


@dataclass(frozen=True)
class CloseRow:
    id: str
    text: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class SetCard:
    id: str
    status: str
    title: str | None = None
    note: str | None = None
    icon: str | None = None
    priority: str | None = None
    blocker: tuple[str, str] | None = None       # (kind, by)


@dataclass(frozen=True)
class Star:
    section: str
    id: str
    on: bool = True


@dataclass(frozen=True)
class MarkRead:
    section: str
    id: str


@dataclass(frozen=True)
class Drop:
    section: str
    id: str


def handle(cmd, store: BoardStore, *, now: str) -> None:
    """Runs one command: the store takes its lock, applies the change, proves one row moved and writes."""
    today = now[:10]
    if isinstance(cmd, AddRow):
        store.mutate(lambda b: model.add_row(b, cmd.kind, cmd.id, cmd.group, cmd.question, today,
                                             recommendation=cmd.recommendation, context=cmd.context, doc=cmd.doc),
                     target=cmd.id, now=now, added=True)
    elif isinstance(cmd, NoteRow):
        store.mutate(lambda b: model.note(b, cmd.id, cmd.text, now, cmd.evidence), target=cmd.id, now=now)
    elif isinstance(cmd, GoRow):
        store.mutate(lambda b: model.go(b, cmd.id, now), target=cmd.id, now=now)
    elif isinstance(cmd, CloseRow):
        store.mutate(lambda b: model.close(b, cmd.id, cmd.text, now, cmd.evidence), target=cmd.id, now=now)
    elif isinstance(cmd, SetCard):
        blocker = {"kind": cmd.blocker[0], "by": cmd.blocker[1]} if cmd.blocker else None
        store.mutate(lambda b: model.set_card(b, cmd.id, cmd.status, now, title=cmd.title, note=cmd.note, icon=cmd.icon,
                                              priority=cmd.priority, blocker=blocker),
                     target=cmd.id, now=now, added=model.find_card(store.load(), cmd.id) is None)
    elif isinstance(cmd, Star):
        store.mutate(lambda b: model.star(b, cmd.section, cmd.id, cmd.on), target=cmd.id, now=now)
    elif isinstance(cmd, MarkRead):
        store.mutate(lambda b: model.mark_read(b, cmd.section, cmd.id, now), target=cmd.id, now=now)
    elif isinstance(cmd, Drop):
        store.mutate(lambda b: model.drop(b, cmd.section, cmd.id), target=cmd.id, now=now, removed=True)
    else:
        raise BoardError(f"unknown command {type(cmd).__name__}")
