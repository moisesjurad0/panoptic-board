"""Renders the board file into one self-contained HTML page."""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta
from importlib import resources
from pathlib import Path

from . import model
from .store import load

SAMPLE_ANCHOR = "2026-03-02"
_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})(.*)$")


def _resource(name: str) -> str:
    return resources.files(__package__).joinpath(name).read_text(encoding="utf-8")


def _json_for_script(value) -> str:
    """JSON that is safe inside <script>: no tag can close it early, no line separator can end a string."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for raw, esc in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), (" ", "\\u2028"), (" ", "\\u2029")):
        text = text.replace(raw, esc)
    return text


def payload(board: dict, now: str, server: bool = False) -> dict:
    """What the page draws: the board plus everything measured from it. ``server`` tells the page it can send."""
    model.validate(board)
    return {
        "board": board,
        "line": model.board_line(board),
        "counts": model.counts(board),
        "cards": {c["id"]: {"sub": model.subclass(board, c), "score": model.card_score(board, c)} for c in board.get("cards", [])},
        "mismatches": model.mismatches(board, now),
        "generated": now,
        "server": server,
    }


def render(board: dict, now: str, template: str | None = None, server: bool = False) -> str:
    page = template if template is not None else _resource("template.html")
    return _fill(page, board, payload(board, now, server))


def _fill(page: str, board: dict, payload: dict) -> str:
    return (page.replace("{{TITLE}}", html.escape(board.get("title") or "Board"))
                .replace("{{DATA}}", _json_for_script(payload)))


def build(src, out, now: str) -> Path:
    out = Path(out)
    out.write_text(render(load(src), now), encoding="utf-8")
    return out


def shift_dates(value, days: int):
    """Moves every ISO date (and date-time) in a JSON value by ``days``; other strings are left alone."""
    if isinstance(value, dict):
        return {k: shift_dates(v, days) for k, v in value.items()}
    if isinstance(value, list):
        return [shift_dates(v, days) for v in value]
    if isinstance(value, str):
        m = _DATE.match(value)
        if m and (not m.group(2) or re.fullmatch(r" \d{2}:\d{2}", m.group(2))):
            moved = datetime.strptime(m.group(1), "%Y-%m-%d") + timedelta(days=days)
            return moved.strftime("%Y-%m-%d") + m.group(2)
    return value


def sample_board(today: str | None = None) -> dict:
    """The bundled fictitious board; with ``today`` its dates move so the ages read the same as on the anchor day."""
    board = json.loads(_resource("sample-board.json"))
    if today:
        days = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(SAMPLE_ANCHOR, "%Y-%m-%d")).days
        board = shift_dates(board, days)
    return board
