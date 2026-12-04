"""The board as data, and the rules of its loop.

A row is either a *decision* (a question with a recommendation, answered by a human) or an *action*
(something only the human can do). A decision moves ``open -> running`` when the human says «go», and
only closes with evidence: a commit, a pull request, a run or a link. A question is not an order.
"""
from __future__ import annotations

import re
from datetime import datetime

SECTIONS = ("decisions", "actions", "inbox", "docs", "cards")
ROW_SECTIONS = {"decision": "decisions", "action": "actions"}
ID = re.compile(r"^[A-Z0-9][A-Z0-9._-]*$")
EVIDENCE = re.compile(r"^(?:(?:commit|pr|run|issue):[A-Za-z0-9._#@/-]+|https?://\S+)$")

COLUMNS = (
    ("todo", ("todo",)),
    ("wip", ("wip",)),
    ("stopped", ("waiting", "blocked", "deferred")),
    ("done", ("done", "dropped")),
)
STATUSES = tuple(s for _, group in COLUMNS for s in group)
RUNNING_STALE_HOURS = 24
TIME = "%Y-%m-%d %H:%M"


class BoardError(ValueError):
    """A rule of the board was broken; the message says which one."""


def new_board(title: str) -> dict:
    board = {"title": title, "version": 0, "stamp": ""}
    board.update({section: [] for section in SECTIONS})
    return board


# --------------------------------------------------------------------------- lookups
def rows(board: dict):
    for section in ROW_SECTIONS.values():
        yield from board.get(section, [])


def find(board: dict, rid: str) -> dict:
    for row in rows(board):
        if row.get("id") == rid:
            return row
    raise BoardError(f"no decision or action with id {rid}")


def find_card(board: dict, cid: str) -> dict | None:
    return next((c for c in board.get("cards", []) if c.get("id") == cid), None)


def kind_of(board: dict, row: dict) -> str:
    return "decision" if any(r is row for r in board.get("decisions", [])) else "action"


def state(row: dict) -> str:
    if row.get("closed"):
        return "closed"
    if row.get("running_since"):
        return "running"
    return "open"


def column_of(status: str) -> str:
    for column, group in COLUMNS:
        if status in group:
            return column
    raise BoardError(f"unknown card status {status!r}; use one of {', '.join(STATUSES)}")


# --------------------------------------------------------------------------- validation
def _check_evidence(evidence) -> list[str]:
    evidence = list(evidence or [])
    bad = [e for e in evidence if not EVIDENCE.match(e)]
    if bad:
        raise BoardError(f"malformed evidence {bad[0]!r}: use commit:<sha>, pr:<n>, run:<id>, issue:<n> or an http(s) link")
    return evidence


def validate(board: dict) -> None:
    seen: set[str] = set()
    for section in ("decisions", "actions", "inbox", "docs"):
        for item in board.get(section, []):
            rid = item.get("id", "")
            if rid in seen:
                raise BoardError(f"duplicate id {rid}")
            seen.add(rid)
    for row in board.get("decisions", []):
        closed = row.get("closed")
        if closed and not closed.get("evidence"):
            raise BoardError(f"decision {row['id']} is closed without evidence")
    for card in board.get("cards", []):
        column_of(card.get("status", ""))


# --------------------------------------------------------------------------- operations
def add_row(board: dict, kind: str, rid: str, group: str, question: str, today: str, *,
            recommendation: str = "", context: str = "", doc: dict | None = None) -> dict:
    if kind not in ROW_SECTIONS:
        raise BoardError(f"unknown kind {kind!r}; use decision or action")
    if not ID.match(rid or ""):
        raise BoardError(f"malformed id {rid!r}: upper-case letters, digits, '.', '_' or '-'")
    if any(item.get("id") == rid for s in ("decisions", "actions", "inbox", "docs") for item in board.get(s, [])):
        raise BoardError(f"id {rid} already exists")
    if not question.strip():
        raise BoardError("a row needs a question (or, for an action, what to do)")
    row = {"id": rid, "group": group, "since": today, "question": question.strip()}
    if recommendation:
        row["recommendation"] = recommendation
    if context:
        row["context"] = context
    if doc:
        row["doc"] = doc
    board[ROW_SECTIONS[kind]].append(row)
    return row


def _open_row(board: dict, rid: str) -> dict:
    row = find(board, rid)
    if row.get("closed"):
        raise BoardError(f"{rid} is already closed")
    return row


def note(board: dict, rid: str, text: str, now: str, evidence=()) -> None:
    row = find(board, rid)
    entry = {"at": now, "text": text}
    evidence = _check_evidence(evidence)
    if evidence:
        entry["evidence"] = evidence
    row.setdefault("notes", []).append(entry)


def go(board: dict, rid: str, now: str) -> None:
    row = _open_row(board, rid)
    if kind_of(board, row) != "decision":
        raise BoardError(f"{rid} is an action; «go» answers a decision")
    row.setdefault("running_since", now)


def close(board: dict, rid: str, text: str, now: str, evidence=()) -> None:
    row = _open_row(board, rid)
    evidence = _check_evidence(evidence)
    if kind_of(board, row) == "decision" and not evidence:
        raise BoardError(f"{rid} is a decision: closing it needs evidence (--evidence commit:<sha>, pr:<n>, run:<id> or a link)")
    row["closed"] = {"at": now, "text": text, "evidence": evidence}


def mark_read(board: dict, section: str, item_id: str, now: str) -> None:
    for item in board.get(section, []):
        if item.get("id") == item_id:
            item.setdefault("read", now)
            return
    raise BoardError(f"no {section} item with id {item_id}")


def read_inbox(board: dict, mid: str, now: str) -> None:
    mark_read(board, "inbox", mid, now)


def set_card(board: dict, cid: str, status: str, now: str, *, title: str | None = None, note: str | None = None) -> dict:
    column_of(status)
    card = find_card(board, cid)
    if card is None:
        if not title:
            raise BoardError(f"card {cid} does not exist yet: give it a title")
        card = {"id": cid, "title": title}
        board.setdefault("cards", []).append(card)
    elif title:
        card["title"] = title
    card["status"] = status
    if note is not None:
        card["note"] = note
    card["updated"] = now
    return card


# --------------------------------------------------------------------------- derived views
def board_line(board: dict) -> dict:
    """What every turn should end with: measured from the file, never remembered."""
    decisions = [r for r in board.get("decisions", []) if not r.get("closed")]
    return {
        "decisions": sum(1 for r in decisions if not r.get("running_since")),
        "running": sum(1 for r in decisions if r.get("running_since")),
        "actions": sum(1 for r in board.get("actions", []) if not r.get("closed")),
        "inbox": sum(1 for m in board.get("inbox", []) if not m.get("read")),
    }


def _hours(earlier: str, later: str) -> float:
    return (datetime.strptime(later, TIME) - datetime.strptime(earlier, TIME)).total_seconds() / 3600


def mismatches(board: dict, now: str) -> list[dict]:
    """Cards whose status does not add up with their rows, and decisions running for too long."""
    issues = []
    for card in board.get("cards", []):
        mine = [r for r in rows(board) if r.get("group") == card["id"]]
        live = [r for r in mine if not r.get("closed")]
        column = column_of(card.get("status", ""))
        if card["status"] == "wip" and not live and not mine:
            issues.append({"card": card["id"], "kind": "wip-without-rows"})
        elif column != "done" and mine and not live:
            issues.append({"card": card["id"], "kind": "all-rows-closed"})
        for row in live:
            since = row.get("running_since")
            if since and _hours(since, now) > RUNNING_STALE_HOURS:
                issues.append({"card": card["id"], "kind": "running-too-long", "row": row["id"]})
    return issues
