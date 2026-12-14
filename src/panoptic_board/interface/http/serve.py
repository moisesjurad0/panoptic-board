"""Run the application: one uvicorn server per listener, the secret never in a log."""
from __future__ import annotations

import uvicorn

from ..settings import PORT_RANGE, Settings, load_or_create  # noqa: F401  (the settings are served from here)
from .security import Listener

def uvicorn_config(app, listener: Listener) -> uvicorn.Config:
    """The request line holds the secret, so there is no access log; and no `Server` header to say what answers."""
    # `log_config=None`: uvicorn's own logging setup asks the stream whether it is a terminal, and under pythonw (the scheduled task)
    # there is no stream, so the server died at start. The level still applies; where the messages go is the server's own log.
    return uvicorn.Config(app, host=listener.bind, port=listener.port, access_log=False, log_level="warning", log_config=None,
                          server_header=False, date_header=False, lifespan="off", ws="none")


def make_server(app, listener: Listener) -> uvicorn.Server:
    return uvicorn.Server(uvicorn_config(app, listener))


def run_servers(build, listeners, tasks=(), on_stop=()) -> None:
    """Serve every listener until Ctrl+C. The first one runs on the calling thread (so it owns the signals), the others on
    daemon threads. `build(listener)` makes the application of one listener; `tasks` are callables `task(stop)` kept
    running on daemon threads (the ingest, the board warm-up); `on_stop` are called when the first server ends (the bus closes its streams)."""
    import threading

    stop = threading.Event()
    servers = [make_server(build(listener), listener) for listener in listeners]
    threads = [threading.Thread(target=s.run, daemon=True, name=f"panoptic-{n}") for n, s in enumerate(servers[1:], start=1)]
    threads += [threading.Thread(target=task, args=(stop,), daemon=True, name=f"panoptic-task-{n}") for n, task in enumerate(tasks)]
    for t in threads:
        t.start()
    try:
        servers[0].run()
    finally:
        stop.set()
        for fn in on_stop:
            fn()
        for s in servers[1:]:
            s.should_exit = True
