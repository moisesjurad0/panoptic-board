"""The projection of the message files into SQLite (DESIGN 6.4).

* Idempotent: a message is upserted by its sequence number, so running twice changes nothing.
* A feed can land late (hooks run in parallel and a lower id may be written after a higher one), so every run also
  looks at the last `lookback` ids below the watermark for any that are missing.
* A feed written less than `fresh_seconds` before the last run may still have been half written: it is read again.
* Exactly one writer: the run takes `<db>.indexer.lock` without waiting and refuses with `IndexerBusy` otherwise.
* `mode="incremental"` probes forward from the watermark (cheap, for a server tick); `mode="full"` lists the folder
  once and adds whatever is missing (what the command line does); `rebuild=True` builds a new file and swaps it in.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ...domain.conversation.message import Message
from .. import locks
from . import board_projection, rebuild as rebuilding, schema
from .engine import open_writer

LOOKBACK = 300
FRESH_SECONDS = 60
PROBE_GAP = 5
BATCH = 400

_COLS = ("seq, id, ts, day, author, author_source, type, source, session_id, project, cwd, card, link, duplicate_of, "
         "shown, meta, body")


class IndexerBusy(RuntimeError):
    pass


class ShowEverything:
    """The default visibility: every message is shown."""
    def shown(self, day_messages):
        return {m.seq for m in day_messages}


@dataclass
class IngestReport:
    mode: str
    added: int = 0
    updated: int = 0
    watermark: int = -1
    ms: int = 0
    rebuilt: bool = False
    days_touched: int = 0
    days: list[str] = field(default_factory=list)       # the days whose messages changed, ascending


def _row(entry) -> dict:
    m = entry.message
    return {"seq": m.seq, "id": m.id, "ts": m.ts, "day": m.day, "author": m.author, "author_source": m.author_source,
            "type": m.type, "source": m.source, "session_id": m.session_id, "project": m.project, "cwd": m.cwd,
            "card": m.card, "link": m.link, "duplicate_of": m.duplicate_of, "shown": 1,
            "meta": json.dumps(m.meta, ensure_ascii=False), "body": m.body,
            "file_mtime_ns": entry.mtime_ns, "file_size": entry.size}


_UPSERT = text(f"""
INSERT INTO message ({_COLS}, file_mtime_ns, file_size)
VALUES (:seq, :id, :ts, :day, :author, :author_source, :type, :source, :session_id, :project, :cwd, :card, :link,
        :duplicate_of, :shown, :meta, :body, :file_mtime_ns, :file_size)
ON CONFLICT(seq) DO UPDATE SET id=excluded.id, ts=excluded.ts, day=excluded.day, author=excluded.author,
  author_source=excluded.author_source, type=excluded.type, source=excluded.source, session_id=excluded.session_id,
  project=excluded.project, cwd=excluded.cwd, card=excluded.card, link=excluded.link,
  duplicate_of=excluded.duplicate_of, meta=excluded.meta, body=excluded.body,
  file_mtime_ns=excluded.file_mtime_ns, file_size=excluded.file_size""")


class Indexer:
    def __init__(self, db_path, source, policy=None, *, pending=None, cards=None, clock=time.time,
                 lookback: int = LOOKBACK, fresh_seconds: float = FRESH_SECONDS, probe_gap: int = PROBE_GAP):
        self.db_path = Path(db_path)
        self.source = source
        self.policy = policy or ShowEverything()
        self.pending, self.cards = pending, cards
        self.clock = clock
        self.lookback, self.fresh, self.probe_gap = lookback, fresh_seconds, probe_gap
        self.lock_path = self.db_path.with_name(self.db_path.stem + ".indexer.lock")

    # ------------------------------------------------------------------ entry point
    def run(self, mode: str = "full", rebuild: bool = False) -> IngestReport:
        if mode not in ("full", "incremental"):
            raise ValueError(f"unknown mode {mode!r}")
        try:
            with locks.try_exclusive(self.lock_path):
                return self._run_locked(mode, rebuild)
        except locks.LockBusy as exc:
            raise IndexerBusy(f"otro indexador está corriendo ({self.lock_path.name}); no escribo") from exc

    def _run_locked(self, mode: str, rebuild: bool) -> IngestReport:
        if rebuild or rebuilding.needs_rebuild(self.db_path):
            report = rebuilding.rebuild(self.db_path, lambda engine: self._populate(engine, "full"))
            report.rebuilt = True
            return report
        engine = open_writer(self.db_path)
        try:
            return self._populate(engine, mode)
        finally:
            engine.dispose()

    # ------------------------------------------------------------------ one pass
    def _populate(self, engine: Engine, mode: str) -> IngestReport:
        started = time.perf_counter()
        report = IngestReport(mode=mode)
        now = self.clock()
        with engine.connect() as con:
            mark = con.execute(text("SELECT watermark, fingerprint FROM projection_state WHERE name='messages'")).first()
        watermark = int(mark[0]) if mark and mark[0] is not None else -1
        last_run = float(mark[1]) if mark and mark[1] else None

        candidates = self._candidates(engine, mode, watermark, last_run)
        touched_days: set[str] = set()
        touched_sessions: set[str] = set()
        top = watermark
        batch: list[dict] = []
        for seq in candidates:
            entry = self.source.read(seq)
            if entry is None:
                stat = self.source.stat(seq)
                if stat is not None and now - stat[0] / 1e9 >= self.fresh:
                    top = max(top, seq)               # old and still not a message: nothing to wait for
                continue
            batch.append(_row(entry))
            top = max(top, seq)
            if len(batch) >= BATCH:
                self._flush(engine, batch, report, touched_days, touched_sessions)
                batch = []
        if batch:
            self._flush(engine, batch, report, touched_days, touched_sessions)

        self._apply_policy(engine, touched_days)
        self._sessions(engine, touched_sessions)
        report.watermark, report.days_touched, report.days = top, len(touched_days), sorted(touched_days)
        report.ms = int((time.perf_counter() - started) * 1000)
        self._record(engine, "messages", str(top), str(now), report.ms)
        self._board(engine)
        return report

    def _candidates(self, engine: Engine, mode: str, watermark: int, last_run) -> list[int]:
        found: set[int] = set()
        with engine.connect() as con:
            if mode == "full":
                have = {r[0] for r in con.execute(text("SELECT seq FROM message"))}
                found |= {s for s in self.source.list_seqs() if s not in have}
            else:
                n, misses = watermark + 1, 0
                while misses < self.probe_gap:
                    if self.source.stat(n) is not None:
                        found.add(n)
                        misses = 0
                    else:
                        misses += 1
                    n += 1
                low = max(0, watermark - self.lookback + 1)
                have = {r[0] for r in con.execute(text("SELECT seq FROM message WHERE seq BETWEEN :a AND :b"), {"a": low, "b": watermark})}
                found |= {s for s in range(low, watermark + 1) if s not in have and self.source.stat(s) is not None}
            if last_run is not None:                       # rows that were still young when the last run read them
                cut = int((last_run - self.fresh) * 1e9)
                for seq, mtime, size in con.execute(text("SELECT seq, file_mtime_ns, file_size FROM message WHERE file_mtime_ns >= :c"), {"c": cut}):
                    if self.source.stat(seq) not in (None, (mtime, size)):
                        found.add(seq)
        return sorted(found)

    def _flush(self, engine, batch, report, touched_days, touched_sessions) -> None:
        with engine.begin() as con:
            ids = ",".join(str(r["seq"]) for r in batch)
            before = {r[0]: r[1] for r in con.execute(text(f"SELECT seq, day FROM message WHERE seq IN ({ids})"))}
            con.execute(_UPSERT, batch)
        for r in batch:
            if r["seq"] in before:
                report.updated += 1
                touched_days.add(before[r["seq"]])
            else:
                report.added += 1
            touched_days.add(r["day"])
            if r["session_id"]:
                touched_sessions.add(r["session_id"])

    # ------------------------------------------------------------------ derived data
    def _apply_policy(self, engine: Engine, days: set[str]) -> None:
        for day in sorted(days):
            with engine.connect() as con:
                rows = con.execute(text(f"SELECT {_COLS} FROM message WHERE day=:d ORDER BY ts, seq"), {"d": day}).all()
            messages = [Message(seq=r[0], id=r[1], ts=r[2], day=r[3], author=r[4] or "", author_source=r[5] or "", type=r[6] or "",
                                source=r[7] or "", session_id=r[8] or "", project=r[9] or "", cwd=r[10] or "", card=r[11] or "",
                                link=r[12] or "", duplicate_of=r[13] or "", shown=bool(r[14]), meta=json.loads(r[15]), body=r[16])
                        for r in rows]
            keep = self.policy.shown(messages)
            flips = [{"s": m.seq, "v": 1 if m.seq in keep else 0} for m in messages if m.shown != (m.seq in keep)]
            if flips:
                with engine.begin() as con:
                    con.execute(text("UPDATE message SET shown=:v WHERE seq=:s"), flips)
            self._apply_marks(engine, day, messages, keep)

    def _apply_marks(self, engine: Engine, day: str, messages: list[Message], keep: set[int]) -> None:
        """What the policy says about the messages it keeps (an optional `marks`), stored as words; nothing is said about a hidden one."""
        marker = getattr(self.policy, "marks", None)
        if marker is None:
            return
        said = marker(messages)
        with engine.connect() as con:
            have = {r[0]: r[1] for r in con.execute(text("SELECT seq, marks FROM message WHERE day=:d"), {"d": day})}
        changes = []
        for m in messages:
            want = " ".join(said.get(m.seq, ())) if m.seq in keep else ""
            if have.get(m.seq, "") != want:
                changes.append({"s": m.seq, "m": want})
        if changes:
            with engine.begin() as con:
                con.execute(text("UPDATE message SET marks=:m WHERE seq=:s"), changes)

    def _sessions(self, engine: Engine, touched: set[str]) -> None:
        titles = self.source.session_titles() if hasattr(self.source, "session_titles") else {}
        with engine.begin() as con:
            for sid in touched:
                con.execute(text("INSERT INTO session (session_id, title, first_ts, last_ts, n) "
                                 "SELECT :s, (SELECT title FROM session WHERE session_id=:s), min(ts), max(ts), count(*) "
                                 "FROM message WHERE session_id=:s "
                                 "ON CONFLICT(session_id) DO UPDATE SET first_ts=excluded.first_ts, last_ts=excluded.last_ts, n=excluded.n"),
                            {"s": sid})
            for sid, title in titles.items():
                con.execute(text("UPDATE session SET title=:t WHERE session_id=:s"), {"t": title, "s": sid})

    def _board(self, engine: Engine) -> None:
        for name, source, apply in (("pending", self.pending, lambda con, s: board_projection.replace_pending(con, s)),
                                    ("cards", self.cards, lambda con, s: board_projection.replace_cards(con, s))):
            if source is None:
                continue
            started = time.perf_counter()
            try:
                snapshot = source.read()
                with engine.begin() as con:
                    apply(con, snapshot)
                version = getattr(snapshot, "version", "")
                self._record(engine, name, version, "", int((time.perf_counter() - started) * 1000))
            except Exception as exc:  # noqa: BLE001 - a broken board file must not stop the chats from indexing
                self._record(engine, name, "", "", 0, error=f"{type(exc).__name__}: {exc}")

    def _record(self, engine: Engine, name: str, watermark: str, fingerprint: str, ms: int, error: str | None = None) -> None:
        stamp = datetime.fromtimestamp(self.clock(), timezone.utc).isoformat(timespec="seconds")
        with engine.begin() as con:
            con.execute(text("INSERT INTO projection_state (name, watermark, fingerprint, updated_at, last_ms, last_error) "
                             "VALUES (:n, :w, :f, :u, :ms, :e) ON CONFLICT(name) DO UPDATE SET watermark=excluded.watermark, "
                             "fingerprint=excluded.fingerprint, updated_at=excluded.updated_at, last_ms=excluded.last_ms, last_error=excluded.last_error"),
                        {"n": name, "w": watermark, "f": fingerprint, "u": stamp, "ms": ms, "e": error})
