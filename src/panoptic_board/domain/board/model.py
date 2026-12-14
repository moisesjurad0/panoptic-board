"""The board as data, and the rules of its loop.

A row is either a *decision* (a question with a recommendation, answered by a human) or an *action*
(something only the human can do). A decision moves ``open -> running`` when the human says «go», and
only closes with evidence: a commit, a pull request, a run or a link. A question is not an order.
"""
from __future__ import annotations

import re
from datetime import datetime

SECTIONS = ("decisions", "actions", "inbox", "docs", "cards", "outbox", "progress", "briefs", "agents", "health", "chats", "inventory")
ANSWERABLE = ("decisions", "actions", "inbox", "docs", "outbox", "briefs")      # one id namespace: the page answers them as «ID, text»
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
PRIORITIES = ("high", "normal", "low")
BLOCKERS = ("person", "tool", "dev", "card")      # what holds a stopped card: someone else, a tool or quota, pending development, another card
OUTBOX = ("draft", "scheduled", "sent", "dropped")
STAGES = ("todo", "done", "yours", "third")
URGENCIES = ("high", "medium", "low")
AGENT_STATES = ("working", "waiting", "idle", "closed", "failed")
AGENTS_ALIVE = ("working", "waiting")
SEVERITIES = ("high", "medium", "low")
SPEAKERS = ("you", "agent")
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


def find_in(board: dict, section: str, item_id: str) -> dict:
    for item in board.get(section, []):
        if item.get("id") == item_id:
            return item
    raise BoardError(f"no {section} item with id {item_id}")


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
    for section in ANSWERABLE:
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
        column = column_of(card.get("status", ""))
        _one_of("priority", card.get("priority", "normal"), PRIORITIES)
        if card.get("blocker"):
            _check_blocker(card["blocker"], column)
    for msg in board.get("outbox", []):
        _one_of("outbox status", msg.get("status"), OUTBOX)
    for front in board.get("progress", []):
        for stage in front.get("stages", []):
            _one_of("stage status", stage.get("status"), STAGES)
    for brief in board.get("briefs", []):
        _one_of("urgency", brief.get("urgency"), URGENCIES)
    for agent in board.get("agents", []):
        _one_of("agent state", agent.get("state"), AGENT_STATES)
    for finding in board.get("health", []):
        _one_of("severity", finding.get("severity"), SEVERITIES)
    for msg in board.get("chats", []):
        _one_of("who", msg.get("who"), SPEAKERS)


def _one_of(what: str, value, allowed) -> None:
    if value not in allowed:
        raise BoardError(f"unknown {what} {value!r}; use one of {', '.join(allowed)}")


def _check_blocker(blocker, column: str) -> None:
    if not isinstance(blocker, dict) or blocker.get("kind") not in BLOCKERS:
        raise BoardError(f"unknown blocker kind; use one of {', '.join(BLOCKERS)}")
    if column != "stopped":
        raise BoardError("a blocker only fits a stopped card (waiting, blocked or deferred)")


def _new_id(board: dict, item_id: str) -> None:
    if not ID.match(item_id or ""):
        raise BoardError(f"malformed id {item_id!r}: upper-case letters, digits, '.', '_' or '-'")
    if any(item.get("id") == item_id for s in ANSWERABLE for item in board.get(s, [])):
        raise BoardError(f"id {item_id} already exists")


# --------------------------------------------------------------------------- operations
def add_row(board: dict, kind: str, rid: str, group: str, question: str, today: str, *,
            recommendation: str = "", context: str = "", doc: dict | None = None) -> dict:
    if kind not in ROW_SECTIONS:
        raise BoardError(f"unknown kind {kind!r}; use decision or action")
    _new_id(board, rid)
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


def set_card(board: dict, cid: str, status: str, now: str, *, title: str | None = None, note: str | None = None,
             icon: str | None = None, priority: str | None = None, blocker: dict | None = None) -> dict:
    column = column_of(status)
    if priority is not None:
        _one_of("priority", priority, PRIORITIES)
    if blocker is not None:
        _check_blocker(blocker, column)
    card = find_card(board, cid)
    if card is None:
        if not title:
            raise BoardError(f"card {cid} does not exist yet: give it a title")
        card = {"id": cid, "title": title}
        board.setdefault("cards", []).append(card)
    elif title:
        card["title"] = title
    if card.get("status") != status:
        card["status_since"] = now
    card["status"] = status
    if note is not None:
        card["note"] = note
    if icon is not None:
        card["icon"] = icon
    if priority is not None:
        card["priority"] = priority
    if blocker is not None:
        card["blocker"] = {"kind": blocker["kind"], "by": blocker.get("by", "")}
    elif column != "stopped":
        card.pop("blocker", None)
    card["updated"] = now
    return card


# --------------------------------------------------------------------------- the sections around the loop
def star(board: dict, section: str, item_id: str, on: bool) -> None:
    item = find_in(board, section, item_id)
    if on:
        item["star"] = True
    else:
        item.pop("star", None)


def drop(board: dict, section: str, item_id: str) -> None:
    board[section].remove(find_in(board, section, item_id))


def add_outbox(board: dict, oid: str, to: str, text: str, now: str, *, channel: str = "") -> dict:
    """A message the human sends by hand: the agent drafts it, the human copies it out."""
    _new_id(board, oid)
    if not text.strip():
        raise BoardError("an outbox message needs a text")
    msg = {"id": oid, "to": to, "text": text.strip(), "status": "draft", "created": now}
    if channel:
        msg["channel"] = channel
    board.setdefault("outbox", []).append(msg)
    return msg


def set_outbox(board: dict, oid: str, status: str, now: str) -> dict:
    _one_of("outbox status", status, OUTBOX)
    msg = find_in(board, "outbox", oid)
    msg["status"], msg["status_at"] = status, now
    return msg


def add_front(board: dict, fid: str, title: str, now: str, *, card: str = "") -> dict:
    """A front is a piece of work told as numbered stages, each with who holds it."""
    if not ID.match(fid or ""):
        raise BoardError(f"malformed id {fid!r}: upper-case letters, digits, '.', '_' or '-'")
    if any(f.get("id") == fid for f in board.get("progress", [])):
        raise BoardError(f"front {fid} already exists")
    front = {"id": fid, "title": title, "stages": [], "updated": now}
    if card:
        front["card"] = card
    board.setdefault("progress", []).append(front)
    return front


def set_stage(board: dict, fid: str, status: str, now: str, *, text: str | None = None, n: int | None = None, owner: str | None = None) -> dict:
    """Without ``n`` a stage is appended; with it, stage ``n`` (from 1) changes."""
    _one_of("stage status", status, STAGES)
    front = find_in(board, "progress", fid)
    if n is None:
        if not (text or "").strip():
            raise BoardError("a new stage needs a text")
        stage = {"text": text.strip()}
        front["stages"].append(stage)
    else:
        if not 1 <= n <= len(front["stages"]):
            raise BoardError(f"front {fid} has no stage {n}")
        stage = front["stages"][n - 1]
        if text:
            stage["text"] = text.strip()
    stage["status"], stage["at"] = status, now
    if owner is not None:
        stage["owner"] = owner
    front["updated"] = now
    return stage


def front_done(front: dict) -> tuple[int, int]:
    stages = front.get("stages", [])
    return sum(1 for s in stages if s.get("status") == "done"), len(stages)


def add_brief(board: dict, bid: str, title: str, urgency: str, problem: str, recommendation: str, today: str, *,
              options=(), doc: dict | None = None) -> dict:
    """The long form of a decision: no problem is an opinion, no recommendation cannot be approved."""
    _new_id(board, bid)
    _one_of("urgency", urgency, URGENCIES)
    if not problem.strip():
        raise BoardError("a brief needs a problem: what is wrong today")
    if not recommendation.strip():
        raise BoardError("a brief needs a recommendation")
    brief = {"id": bid, "title": title, "urgency": urgency, "opened": today, "problem": problem.strip(),
             "recommendation": recommendation.strip()}
    if options:
        brief["options"] = list(options)
    if doc:
        brief["doc"] = doc
    board.setdefault("briefs", []).append(brief)
    return brief


def close_brief(board: dict, bid: str, text: str, now: str) -> None:
    brief = find_in(board, "briefs", bid)
    if brief.get("closed"):
        raise BoardError(f"{bid} is already closed")
    brief["closed"] = {"at": now, "text": text}


def set_agent(board: dict, aid: str, now: str, *, title: str | None = None, state: str | None = None, row: str | None = None,
              model: str | None = None, steps_done: int | None = None, steps_total: int | None = None,
              last_step: str | None = None) -> dict:
    """What an agent reports about itself: where it is on its declared steps, never a percentage."""
    if state is not None:
        _one_of("agent state", state, AGENT_STATES)
    agent = next((a for a in board.get("agents", []) if a.get("id") == aid), None)
    if agent is None:
        if not title:
            raise BoardError(f"agent {aid} does not exist yet: give it a title")
        agent = {"id": aid, "title": title, "state": state or "working", "started": now}
        board.setdefault("agents", []).append(agent)
    for key, value in (("title", title), ("state", state), ("row", row), ("model", model), ("steps_done", steps_done),
                       ("steps_total", steps_total), ("last_step", last_step)):
        if value is not None:
            agent[key] = value
    agent["signal"] = now
    return agent


def set_health(board: dict, hid: str, severity: str, title: str, now: str, *, source: str | None = None,
               command: str | None = None, known: bool | None = None, detail: str | None = None) -> dict:
    """A finding of a checker. The page only shows what was left written; it runs no check."""
    _one_of("severity", severity, SEVERITIES)
    finding = next((h for h in board.get("health", []) if h.get("id") == hid), None)
    if finding is None:
        finding = {"id": hid, "since": now}
        board.setdefault("health", []).append(finding)
    finding["severity"], finding["title"], finding["seen"] = severity, title, now
    for key, value in (("source", source), ("command", command), ("known", known), ("detail", detail)):
        if value is not None:
            finding[key] = value
    return finding


def next_chat_id(board: dict) -> str:
    numbers = (int(c["id"][2:]) for c in board.get("chats", []) if re.fullmatch(r"C-\d+", c.get("id", "")))
    return f"C-{1 + max(numbers, default=0)}"


def add_chat(board: dict, who: str, text: str, now: str) -> dict:
    _one_of("who", who, SPEAKERS)
    if not text.strip():
        raise BoardError("a chat message needs a text")
    msg = {"id": next_chat_id(board), "at": now, "who": who, "text": text.strip()}
    board.setdefault("chats", []).append(msg)
    return msg


# --------------------------------------------------------------------------- card classes
def subclass(board: dict, card: dict) -> str:
    """What a card is inside its column: a wip card waits on you or is under way; a stopped one names its blocker."""
    status = card.get("status", "")
    column = column_of(status)
    if column == "wip":
        waits = any(r.get("group") == card["id"] and state(r) == "open" for r in rows(board))
        return "yours" if waits else "running"
    if column == "stopped":
        if status == "deferred":
            return "deferred"
        return (card.get("blocker") or {}).get("kind") or "unknown"
    return status


def card_score(board: dict, card: dict) -> int:
    """How much a card asks for attention: what waits on you weighs most, a closed card weighs nothing."""
    column = column_of(card.get("status", ""))
    if column == "done":
        return 0
    mine = [r for r in rows(board) if r.get("group") == card["id"] and not r.get("closed")]
    decisions = {id(r) for r in board.get("decisions", [])}
    score = sum(1 if r.get("running_since") else 3 if id(r) in decisions else 2 for r in mine)
    score += {"high": 2, "normal": 0, "low": -1}[card.get("priority", "normal")] + (1 if column == "wip" else 0)
    return max(0, score)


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


def counts(board: dict) -> dict:
    """The numbers on the tabs, measured like the board line."""
    return {
        "outbox": sum(1 for m in board.get("outbox", []) if m.get("status") == "draft"),
        "briefs": sum(1 for b in board.get("briefs", []) if not b.get("closed")),
        "agents": sum(1 for a in board.get("agents", []) if a.get("state") in AGENTS_ALIVE),
        "health": sum(1 for h in board.get("health", []) if h.get("severity") == "high" and not h.get("known")),
        "yours": sum(1 for f in board.get("progress", []) for s in f.get("stages", []) if s.get("status") == "yours"),
        "stars": sum(1 for s in ("inbox", "chats") for m in board.get(s, []) if m.get("star")),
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
