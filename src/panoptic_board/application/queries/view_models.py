"""The shapes the page loads today (`window.__HIST_DIA[day]` and `window.__HIST_INDICE`), built from index rows.

Keeping the shape means the page does not change when its data starts coming from the server. Notices the harness
injects into the user's turn are classified by the profile that knows them, not here.
"""
from __future__ import annotations

from ...domain.shared import timestamp
from ..ports import MessagePresenter


def _who(item: dict) -> str:
    return "moises" if item.get("type") == "moises" else "opus"


def _session(item: dict) -> str:
    return item.get("session_title") or (item.get("session_id") or "")[:8] or "sin sesión"


class PlainPresenter:
    """What a message is when no profile knows better: the user's own words, or the assistant's."""

    def present(self, item: dict) -> dict:
        return {"who": _who(item), "title": "", "text": item["text"]}


def day_view(day: str, items: list[dict], presenter: MessagePresenter | None = None, whole: dict[int, str] | None = None) -> dict:
    """`whole` maps the seq of a cut message to its full text: the presenter reads that, the row keeps the length of the preview."""
    presenter = presenter or PlainPresenter()
    whole = whole or {}
    rows = []
    for item in items:
        shown = presenter.present({**item, "text": whole[item["seq"]]} if item["seq"] in whole else item)
        if item["seq"] in whole:
            shown = {**shown, "text": shown["text"][:len(item["text"])]}
        row = {"id": item["seq"], "t": timestamp.parse(item["ts"]).strftime("%d-%m %H:%M"), "who": shown["who"],
               "title": shown["title"], "text": shown["text"], "sesion": _session(item),
               **{k: v for k, v in shown.items() if k not in ("who", "title", "text")}}
        if item.get("truncated"):
            row["truncado"] = True
        rows.append(row)
    return {"dia": day, "mensajes": rows}


def index_view(days: list[dict], sessions: list[dict], generated: str) -> dict:
    return {"generado": generated, "total": sum(d["n"] for d in days),
            "dias": [{"dia": d["day"], "first": d["first"], "last": d["last"], "n": d["n"]} for d in days],
            "sesiones": sessions}
