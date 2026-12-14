"""The shapes the page loads today (`window.__HIST_DIA[day]` and `window.__HIST_INDICE`), built from index rows.

Keeping the shape means the page does not change when its data starts coming from the server. Notices the harness
injects into the user's turn are classified by the profile that knows them, not here.
"""
from __future__ import annotations

from ...domain.shared import timestamp


def _who(item: dict) -> str:
    return "moises" if item.get("type") == "moises" else "opus"


def _session(item: dict) -> str:
    return item.get("session_title") or (item.get("session_id") or "")[:8] or "sin sesión"


def day_view(day: str, items: list[dict]) -> dict:
    rows = []
    for item in items:
        row = {"id": item["seq"], "t": timestamp.parse(item["ts"]).strftime("%d-%m %H:%M"), "who": _who(item),
               "title": "", "text": item["text"], "sesion": _session(item)}
        if item.get("truncated"):
            row["truncado"] = True
        rows.append(row)
    return {"dia": day, "mensajes": rows}


def index_view(days: list[dict], sessions: list[dict], generated: str) -> dict:
    return {"generado": generated, "total": sum(d["n"] for d in days),
            "dias": [{"dia": d["day"], "first": d["first"], "last": d["last"], "n": d["n"]} for d in days],
            "sesiones": sessions}
