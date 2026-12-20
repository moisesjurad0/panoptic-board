"""panoptic-board command line: the single write path to the board file, plus the page builder."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, build, model, profiles, server, store, tray
from .application.commands import board as commands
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
    cs.add_argument("--icon", default=None, help="an emoji shown next to the title")
    cs.add_argument("--priority", default=None, choices=model.PRIORITIES)
    cs.add_argument("--blocked-by", default=None, choices=model.BLOCKERS, help="what holds a stopped card")
    cs.add_argument("--blocker", default="", help="who or what exactly (for --blocked-by card: that card's id)")

    for name in ("inbox", "docs"):
        r = sub.add_parser(name, help=f"mark a {name} item as read").add_subparsers(dest="sub", required=True)
        r.add_parser("read").add_argument("id")
        if name == "inbox":
            r.add_parser("star", help="bookmark a message").add_argument("id")
            r.add_parser("unstar").add_argument("id")

    ob = sub.add_parser("outbox", help="messages the human sends by hand").add_subparsers(dest="sub", required=True)
    oa = ob.add_parser("add", help="draft a message")
    oa.add_argument("id")
    oa.add_argument("--to", required=True)
    oa.add_argument("--text", required=True)
    oa.add_argument("--channel", default="")
    os_ = ob.add_parser("set", help="record what happened to it")
    os_.add_argument("id")
    os_.add_argument("--status", required=True, choices=model.OUTBOX)

    pg = sub.add_parser("progress", help="fronts told as numbered stages").add_subparsers(dest="sub", required=True)
    pa = pg.add_parser("add", help="open a front")
    pa.add_argument("id")
    pa.add_argument("--title", required=True)
    pa.add_argument("--card", default="")
    ps = pg.add_parser("stage", help="append a stage, or change stage --n")
    ps.add_argument("id")
    ps.add_argument("--status", required=True, choices=model.STAGES)
    ps.add_argument("--text", default=None)
    ps.add_argument("--n", type=int, default=None)
    ps.add_argument("--owner", default=None)

    br = sub.add_parser("brief", help="the long form of a decision").add_subparsers(dest="sub", required=True)
    ba = br.add_parser("add")
    ba.add_argument("id")
    ba.add_argument("--title", required=True)
    ba.add_argument("--urgency", required=True, choices=model.URGENCIES)
    ba.add_argument("--problem", required=True)
    ba.add_argument("--recommendation", required=True)
    ba.add_argument("--option", action="append", default=[])
    ba.add_argument("--doc-title", default="")
    ba.add_argument("--doc-path", default="")
    bc = br.add_parser("close")
    bc.add_argument("id")
    bc.add_argument("--text", required=True)

    ag = sub.add_parser("agent", help="what an agent reports about itself").add_subparsers(dest="sub", required=True)
    aa = ag.add_parser("set", help="create or update an agent")
    aa.add_argument("id")
    aa.add_argument("--title", default=None)
    aa.add_argument("--state", default=None, choices=model.AGENT_STATES)
    aa.add_argument("--row", default=None, help="the decision or action it works on")
    aa.add_argument("--model", default=None)
    aa.add_argument("--steps-done", type=int, default=None)
    aa.add_argument("--steps-total", type=int, default=None)
    aa.add_argument("--last-step", default=None)
    ag.add_parser("drop").add_argument("id")

    he = sub.add_parser("health", help="what your checkers found").add_subparsers(dest="sub", required=True)
    hs = he.add_parser("set", help="record or refresh a finding")
    hs.add_argument("id")
    hs.add_argument("--severity", required=True, choices=model.SEVERITIES)
    hs.add_argument("--title", required=True)
    hs.add_argument("--source", default=None)
    hs.add_argument("--command", default=None, help="the command that shows it")
    hs.add_argument("--detail", default=None)
    hs.add_argument("--known", action="store_true", default=None, help="someone already owns it")
    he.add_parser("clear").add_argument("id")

    ch = sub.add_parser("chat", help="what was said, kept by day").add_subparsers(dest="sub", required=True)
    ca = ch.add_parser("add")
    ca.add_argument("--who", required=True, choices=model.SPEAKERS)
    ca.add_argument("--text", required=True)
    ch.add_parser("star", help="bookmark a message").add_argument("id")
    ch.add_parser("unstar").add_argument("id")

    tr = sub.add_parser("tray", help="the answers the page sent through `serve`").add_subparsers(dest="sub", required=True)
    tr.add_parser("list", help="print the queued answers as «msg_id<TAB>ID, text»")
    td = tr.add_parser("deliver", help="mark answers as read by an agent")
    td.add_argument("msg_id", nargs="*")
    td.add_argument("--all", action="store_true")
    td.add_argument("--by", default="", help="who read them")

    def _profile_options(p, default="generic"):
        p.add_argument("--profile", default=default, help="where the data lives (default: generic = a folder of feed-N.md files)")
        p.add_argument("--repo", default=None, help="the repository a private profile reads from")
        p.add_argument("--feeds", default=None, help="generic profile: the folder of feed-N.md files")
        p.add_argument("--db", default=None, help="the read-model file (default: the user data directory)")
        p.add_argument("--profile-option", action="append", default=[], metavar="KEY=VALUE", help="an option only the profile knows (repeatable)")

    sv = sub.add_parser("serve", help="serve the page on 127.0.0.1 so its «Send» buttons work; with --profile, the live server over the read model")
    sv.add_argument("--port", type=int, default=None, help="single-board server only: the port (the profile server keeps its port in --settings)")
    _profile_options(sv, default=None)
    sv.add_argument("--settings", default=None, help="the file that keeps this server's port and secret (default: <data dir>/<profile>-server.json)")
    sv.add_argument("--remote", nargs="?", const="auto", default=None, metavar="auto|IP",
                    help="also listen on this machine's Tailscale address, to read and answer from a phone "
                         "(auto: TABLERO_REMOTO_IP, else `tailscale ip -4`)")
    sv.add_argument("--remote-readonly", action="store_true",
                    help="with --remote: the Tailscale listener only reads (no answers, no tray)")
    sv.add_argument("--ingest-every", type=float, default=10.0, metavar="SECONDS", help="read new messages into the index this often while no page listens; 0 turns it off")
    sv.add_argument("--refresh-every", type=float, default=10.0, metavar="SECONDS", help="follow the board this often while no page listens; 0 turns it off")
    sv.add_argument("--live-every", type=float, default=0.5, metavar="SECONDS", help="follow the board this often while a page listens to /api/v1/events (a look costs a few file stats)")
    sv.add_argument("--ingest-live-every", type=float, default=2.0, metavar="SECONDS", help="read new messages this often while a page listens (a look opens the index)")
    sv.add_argument("--ingest-recheck", type=float, default=300.0, metavar="SECONDS",
                    help="look at the index this often even when no new message shows (feeds that were half written or landed late); a look opens the index")
    sv.add_argument("--log", metavar="FILE", help="write the server's own events (start, stop, errors) to this file as JSON lines, rotating 5 MB x 3 (no console under pythonw)")
    sv.add_argument("--framing", choices=("vscode", "none", "any"), default="vscode",
                    help="who may put the served page in a frame: vscode (the Simple Browser; default), none, or any")
    sv.add_argument("--print-link", action="store_true", help="print the local address with its secret and exit")

    ix = sub.add_parser("index", help="build or update the read model (SQLite) from the message files")
    _profile_options(ix)
    ix.add_argument("--rebuild", action="store_true", help="build a new file and swap it in")
    ix.add_argument("--timing", action="store_true", help="print how long it took")
    ix.add_argument("--incremental", action="store_true", help="only look past the watermark (cheap) instead of listing the folder")

    mc = sub.add_parser("mcp", help="serve read-only tools over the chats and pending rows (stdio)")
    _profile_options(mc)
    mc.add_argument("--selftest", action="store_true", help="check that the tools and the index answer, then exit")

    dr = sub.add_parser("doctor", help="check the read model")
    _profile_options(dr)
    dr.add_argument("--projections", action="store_true", help="what each projection last did")
    dr.add_argument("--integrity", action="store_true", help="SQLite's check and the text index against the messages")

    sub.add_parser("line", help="print the board line: what waits on whom, measured from the file")

    b = sub.add_parser("build", help="render the board as one HTML page")
    b.add_argument("--out", default=None, help="output file (default: the board file with .html)")
    return ap


def _line(board: dict) -> str:
    n = model.board_line(board)
    return f"{n['decisions']} decisions open, {n['running']} running, {n['actions']} actions for you, {n['inbox']} unread"


def _write(args, change, target: str, message: str, added: bool = False, upsert: bool = False) -> int:
    store.mutate(args.board, change, target=target, now=args.now, added=added, upsert=upsert)
    if args.git:
        store.git_commit(args.board, message)
    print(f"{message.split(': ', 1)[-1]} · {_line(store.load(args.board))}")
    return 0


def _handle(args, cmd, message: str) -> int:
    """One board command through the shared handlers (the same ones any other adapter uses), then the optional commit and the board line."""
    commands.handle(cmd, store.FileBoardStore(args.board), now=args.now)
    if args.git:
        store.git_commit(args.board, message)
    print(f"{message.split(': ', 1)[-1]} · {_line(store.load(args.board))}")
    return 0


def _profile(args):
    from . import profiles
    options = {"feeds": args.feeds, "db": args.db}
    if Path(args.board).is_file():
        options["board"] = args.board
    for item in args.profile_option:
        key, eq, value = item.partition("=")
        if not eq or not key:
            raise profiles.ProfileError(f"--profile-option wants KEY=VALUE, got {item!r}")
        options[key] = value
    return profiles.load(args.profile, repo=args.repo, **options)


def _run_serve(args) -> int:
    """`serve --profile …`: the live server over the read model, on the secret path, loopback (and the Tailscale address with --remote)."""
    from . import composition
    from .application.live import Cadence
    from .infrastructure.sqlite import engine as eng
    from .infrastructure.sqlite.ingest import IndexerBusy
    from .interface.http import security, serve as http, tailscale
    from .profiles import ProfileError
    try:
        profile = _profile(args)
        settings_file = Path(args.settings) if args.settings else profiles_data_dir() / f"{profile.name}-server.json"
        settings = http.load_or_create(settings_file)
        if args.print_link:
            print(f"http://127.0.0.1:{settings.port}/{settings.secret}/")
            return 0
        if args.remote_readonly and not args.remote:
            raise ProfileError("--remote-readonly only applies with --remote")
        listeners = [security.Listener(bind="127.0.0.1", port=settings.port)]
        if args.remote:
            ip = tailscale.remote_ip(args.remote)
            if not ip:
                raise ProfileError("--remote needs a Tailscale address (100.64.0.0/10): is Tailscale installed and connected?")
            name = tailscale.magicdns_name()
            listeners.append(security.Listener(bind=ip, port=settings.port, remote=True, read_only=args.remote_readonly,
                                            names=(name,) if name else ()))
        from .infrastructure.logbook import Logbook, NoLog
        book = Logbook(args.log) if args.log else NoLog()
        if args.log:
            import logging
            from .infrastructure.logbook import LogbookHandler
            for name in ("uvicorn", "uvicorn.error"):
                logging.getLogger(name).addHandler(LogbookHandler(book))
        parts = composition.build_http_parts(profile)
        parts.queries.status()          # the read model must exist: fail now, not on the first request
        tasks = []
        if args.ingest_every > 0:
            tasks.append(_ingest_task(composition, profile, parts.bus, Cadence(args.ingest_live_every, args.ingest_every), IndexerBusy,
                                      recheck=args.ingest_recheck, book=book))
        if parts.board is not None and args.refresh_every > 0:
            tasks.append(_refresh_task(parts.board, parts.bus, Cadence(args.live_every, args.refresh_every), book=book))
        print(f"panoptic-board: serving {profile.name} on http://127.0.0.1:{settings.port}/<secret>/ "
              f"(settings: {settings_file}; --print-link shows the address)" + (" + remote" + (" read only" if args.remote_readonly else "") if args.remote else ""), flush=True)
        book.event("info", "start", profile=profile.name, port=settings.port, remote=bool(args.remote), remote_readonly=bool(args.remote_readonly), version=_version())
        try:
            http.run_servers(lambda listener: composition.build_http_app(profile, secret=settings.secret, listener=listener, parts=parts,
                                                                           framing=args.framing),
                             listeners, tasks=tasks, on_stop=[parts.bus.close])
        except BaseException as exc:
            book.event("error", "crash", error=f"{type(exc).__name__}: {exc}")
            raise
        book.event("info", "stop")
        return 0
    except (ProfileError, eng.NoDatabase) as exc:
        print(f"panoptic-board: {exc}", file=sys.stderr)
        return 2


def profiles_data_dir() -> Path:
    from . import profiles
    return profiles.data_dir()


def _version() -> str:
    try:
        from importlib import metadata
        return metadata.version("panoptic-board")
    except Exception:  # noqa: BLE001
        return "unknown"


def _say(what, book=None):
    def on_error(exc):  # pragma: no cover - a log line
        if book is not None:
            book.event("error", f"{what} failed", error=f"{type(exc).__name__}: {exc}")
        print(f"panoptic-board: {what} failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    return on_error


def _ingest_task(composition, profile, bus, cadence, busy, recheck: float = 120.0, book=None):  # pragma: no cover - a background loop
    from .application.live import ChatsWatch, run_loop

    def task(stop):
        indexer = composition.build_indexer(profile)

        mark = {"top": None}

        def run():
            try:
                report = indexer.run(mode="incremental")
            except busy:
                return None
            mark["top"] = report.watermark
            return report

        def quiet():
            """The next feeds are not there (a `stat` each, a fraction of a millisecond): the indexer need not be opened."""
            top = mark["top"]
            return top is not None and not any(profile.message_source.stat(top + k) for k in range(1, 6))
        run_loop(ChatsWatch(run, bus, on_error=_say("ingest", book), quiet=quiet, max_quiet=recheck).step, cadence, bus, stop, on_error=_say("ingest", book))
    return task


def _refresh_task(board, bus, cadence, book=None):  # pragma: no cover - a background loop
    from .application.live import BoardWatch, run_loop

    def task(stop):
        run_loop(BoardWatch(board, bus).step, cadence, bus, stop, on_error=_say("board", book))
    return task


def _run_model(args) -> int:
    """index, mcp and doctor: they need the read model, which pulls in SQLAlchemy and MCP only when asked for."""
    from . import composition
    from .infrastructure.sqlite import engine as eng
    from .infrastructure.sqlite import integrity
    from .infrastructure.sqlite.ingest import IndexerBusy
    from .profiles import ProfileError
    try:
        profile = _profile(args)
        if args.cmd == "index":
            report = composition.build_indexer(profile).run(mode="incremental" if args.incremental else "full", rebuild=args.rebuild)
            note = "rebuilt, " if report.rebuilt else ""
            took = f" in {report.ms} ms" if args.timing else ""
            total = composition.build_queries(profile).status()["messages"]
            print(f"indexed {total} messages ({note}added {report.added}, updated {report.updated}, watermark {report.watermark}){took}")
            return 0
        queries = composition.build_queries(profile)
        if args.cmd == "mcp":
            from .interface.mcp import server as mcp_server
            if args.selftest:
                import asyncio
                built = mcp_server.build_server(queries)
                tools = asyncio.run(built.list_tools())
                print(f"ok: {len(tools)} tools, {queries.status()['messages']} messages indexed")
                return 0
            mcp_server.serve(queries)
            return 0
        if args.projections:
            status = queries.status()
            for name, st in sorted(status["projections"].items()):
                print(f"{name}: watermark {st['watermark']}, updated {st['updated_at']}, {st['last_ms']} ms, error: {st['last_error'] or 'none'}")
            print(f"messages {status['messages']} (shown {status['shown']}), schema v{status['schema_version']}")
        if args.integrity:
            bad = integrity.problems(queries.index.engine)
            for line in bad:
                print(line, file=sys.stderr)
            if bad:
                return 1
            print("integrity: ok")
        return 0
    except IndexerBusy as exc:
        print(f"panoptic-board: {exc}", file=sys.stderr)
        return 1
    except (ProfileError, eng.NoDatabase) as exc:
        print(f"panoptic-board: {exc}", file=sys.stderr)
        return 2


def _run(args) -> int:
    if args.cmd in ("index", "mcp", "doctor"):
        return _run_model(args)
    if args.cmd == "serve" and args.profile:
        return _run_serve(args)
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
        return _handle(args, commands.AddRow(args.kind, args.id, args.group, args.question, recommendation=args.recommendation,
                                             context=args.context, doc=doc), f"chore(board): add {args.id}")
    if args.cmd == "note":
        return _handle(args, commands.NoteRow(args.id, args.text, tuple(args.evidence)), f"chore(board): note {args.id}")
    if args.cmd == "go":
        return _handle(args, commands.GoRow(args.id), f"chore(board): go {args.id}")
    if args.cmd == "close":
        return _handle(args, commands.CloseRow(args.id, args.text, tuple(args.evidence)), f"chore(board): close {args.id}")
    if args.cmd == "card":
        blocker = (args.blocked_by, args.blocker) if args.blocked_by else None
        return _handle(args, commands.SetCard(args.id, args.status, title=args.title, note=args.note, icon=args.icon,
                                              priority=args.priority, blocker=blocker), f"chore(board): card {args.id} {args.status}")
    if args.cmd == "serve":  # pragma: no cover - a blocking loop
        store.load(path)
        server.serve(path, args.port)
        return 0
    if args.cmd == "tray":
        answers = tray.path_for(path)
        if args.sub == "list":
            for q in tray.queued(answers):
                print(f"{q['msg_id']}\t{q['row']}, {q['text']}")
            return 0
        ids = [q["msg_id"] for q in tray.queued(answers)] if args.all else args.msg_id
        print(f"{len(tray.mark_delivered(answers, ids, now, by=args.by))} delivered")
        return 0
    if args.sub in ("star", "unstar"):
        section = "chats" if args.cmd == "chat" else args.cmd
        return _handle(args, commands.Star(section, args.id, args.sub == "star"), f"chore(board): {args.sub} {args.id}")
    if args.cmd == "outbox":
        if args.sub == "add":
            return _write(args, lambda b: model.add_outbox(b, args.id, args.to, args.text, now, channel=args.channel),
                          args.id, f"chore(board): outbox add {args.id}", added=True)
        return _write(args, lambda b: model.set_outbox(b, args.id, args.status, now), args.id, f"chore(board): outbox {args.id} {args.status}")
    if args.cmd == "progress":
        if args.sub == "add":
            return _write(args, lambda b: model.add_front(b, args.id, args.title, now, card=args.card),
                          args.id, f"chore(board): progress add {args.id}", added=True)
        return _write(args, lambda b: model.set_stage(b, args.id, args.status, now, text=args.text, n=args.n, owner=args.owner),
                      args.id, f"chore(board): progress stage {args.id}")
    if args.cmd == "brief":
        if args.sub == "add":
            doc = {"title": args.doc_title, "path": args.doc_path} if args.doc_path else None
            return _write(args, lambda b: model.add_brief(b, args.id, args.title, args.urgency, args.problem, args.recommendation,
                                                          today, options=args.option, doc=doc),
                          args.id, f"chore(board): brief add {args.id}", added=True)
        return _write(args, lambda b: model.close_brief(b, args.id, args.text, now), args.id, f"chore(board): brief close {args.id}")
    if args.cmd in ("agent", "health") and args.sub in ("drop", "clear"):
        section = "agents" if args.cmd == "agent" else "health"
        return _handle(args, commands.Drop(section, args.id), f"chore(board): {args.cmd} {args.sub} {args.id}")
    if args.cmd == "agent":
        return _write(args, lambda b: model.set_agent(b, args.id, now, title=args.title, state=args.state, row=args.row, model=args.model,
                                                      steps_done=args.steps_done, steps_total=args.steps_total, last_step=args.last_step),
                      args.id, f"chore(board): agent {args.id}", upsert=True)
    if args.cmd == "health":
        return _write(args, lambda b: model.set_health(b, args.id, args.severity, args.title, now, source=args.source,
                                                       command=args.command, known=args.known, detail=args.detail),
                      args.id, f"chore(board): health {args.id}", upsert=True)
    if args.cmd == "chat":
        cid = model.next_chat_id(store.load(path))      # if another writer takes it first, the write is refused, not misfiled
        return _write(args, lambda b: model.add_chat(b, args.who, args.text, now), cid, f"chore(board): chat add {cid}", added=True)
    if args.cmd in ("inbox", "docs"):
        return _handle(args, commands.MarkRead(args.cmd, args.id), f"chore(board): read {args.id}")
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
