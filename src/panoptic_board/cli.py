"""panoptic-board command line: the single write path to the board file, plus the page builder."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, build, model, store
from .model import BoardError

DEFAULT_BOARD = "board.json"


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="panoptic-board",
        description="Keep the decisions, actions and messages that wait on a human in one file, and render it as one page.",
    )
    ap.add_argument("--version", action="version", version=f"panoptic-board {__version__}")
    ap.add_argument("--board", default=DEFAULT_BOARD, help="board file (default: ./board.json)")
    ap.add_argument("--git", action="store_true", help="commit the board file (and only it) after each write")
    ap.add_argument("--now", default=None, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    i = sub.add_parser("init", help="create a board file")
    i.add_argument("--title", default="My board")
    i.add_argument("--sample", action="store_true", help="start from the fictitious sample board")

    a = sub.add_parser("add", help="add a decision (a question with a recommendation) or an action (only a human can do it)")
    a.add_argument("--kind", choices=sorted(model.ROW_SECTIONS), required=True)
    a.add_argument("--id", required=True, help="upper-case id, e.g. API-INDEX")
    a.add_argument("--group", required=True, help="the card this row belongs to")
    a.add_argument("--question", required=True)
    a.add_argument("--recommendation", default="")
    a.add_argument("--context", default="")
    a.add_argument("--doc-title", default="")
    a.add_argument("--doc-path", default="")

    n = sub.add_parser("note", help="append a note to a row")
    n.add_argument("id")
    n.add_argument("--text", required=True)
    n.add_argument("--evidence", action="append", default=[], help="commit:<sha>, pr:<n>, run:<id>, issue:<n> or a link")

    g = sub.add_parser("go", help="the human said «go»: the decision is running, not closed")
    g.add_argument("id")

    c = sub.add_parser("close", help="close a row; a decision needs evidence")
    c.add_argument("id")
    c.add_argument("--text", required=True)
    c.add_argument("--evidence", action="append", default=[])

    cd = sub.add_parser("card", help="cards group the rows by topic").add_subparsers(dest="sub", required=True)
    cs = cd.add_parser("set", help="create or move a card")
    cs.add_argument("id")
    cs.add_argument("--status", required=True, choices=model.STATUSES)
    cs.add_argument("--title", default=None)
    cs.add_argument("--note", default=None)

    for name in ("inbox", "docs"):
        r = sub.add_parser(name, help=f"mark a {name} item as read").add_subparsers(dest="sub", required=True)
        r.add_parser("read").add_argument("id")

    sub.add_parser("line", help="print the board line: what waits on whom, measured from the file")

    b = sub.add_parser("build", help="render the board as one HTML page")
    b.add_argument("--out", default=None, help="output file (default: the board file with .html)")
    return ap


def _line(board: dict) -> str:
    n = model.board_line(board)
    return f"{n['decisions']} decisions open, {n['running']} running, {n['actions']} actions for you, {n['inbox']} unread"


def _write(args, change, target: str, message: str, added: bool = False) -> int:
    store.mutate(args.board, change, target=target, now=args.now, added=added)
    if args.git:
        store.git_commit(args.board, message)
    print(f"{message.split(': ', 1)[-1]} · {_line(store.load(args.board))}")
    return 0


def _run(args) -> int:
    path = Path(args.board)
    now, today = args.now, args.now[:10]
    if args.cmd == "init":
        if path.exists():
            raise BoardError(f"{path} already exists")
        board = build.sample_board(today) if args.sample else model.new_board(args.title)
        store.save(path, board, now)
        print(f"created {path}")
        return 0
    if args.cmd == "line":
        print(_line(store.load(path)))
        return 0
    if args.cmd == "build":
        out = build.build(path, args.out or path.with_suffix(".html"), now)
        print(f"wrote {out}")
        return 0
    if args.cmd == "add":
        doc = {"title": args.doc_title, "path": args.doc_path} if args.doc_path else None
        return _write(args, lambda b: model.add_row(b, args.kind, args.id, args.group, args.question, today,
                                                    recommendation=args.recommendation, context=args.context, doc=doc),
                      args.id, f"chore(board): add {args.id}", added=True)
    if args.cmd == "note":
        return _write(args, lambda b: model.note(b, args.id, args.text, now, args.evidence), args.id, f"chore(board): note {args.id}")
    if args.cmd == "go":
        return _write(args, lambda b: model.go(b, args.id, now), args.id, f"chore(board): go {args.id}")
    if args.cmd == "close":
        return _write(args, lambda b: model.close(b, args.id, args.text, now, args.evidence), args.id, f"chore(board): close {args.id}")
    if args.cmd == "card":
        return _write(args, lambda b: model.set_card(b, args.id, args.status, now, title=args.title, note=args.note),
                      args.id, f"chore(board): card {args.id} {args.status}",
                      added=not model.find_card(store.load(path), args.id))
    if args.cmd in ("inbox", "docs"):
        return _write(args, lambda b: model.mark_read(b, args.cmd, args.id, now), args.id, f"chore(board): read {args.id}")
    raise BoardError(f"unknown command {args.cmd}")  # pragma: no cover


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    args.now = args.now or datetime.now().strftime(model.TIME)
    try:
        return _run(args)
    except BoardError as exc:
        print(f"panoptic-board: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
