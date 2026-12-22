"""Who may talk to the server, and how: a pure ASGI gate in front of every route.

Any web page open on this machine can reach a local port, so a request is refused unless every check passes, in the
order the server that runs today has always run them: where it comes from (the remote listener), the `Host` it asks
for (DNS rebinding), the `Origin` it claims (other pages; a post only from no Origin or the served one), the secret path segment
(the lock), who the browser says is asking (Fetch Metadata: another site may only navigate here), and only then the verb.
A post must be JSON and small. Nothing a request carries is ever used to build a file path: the secret is stripped
from the path here, and what is left is matched against a fixed set of routes.

Two listeners exist. The local one binds 127.0.0.1 and may read and write. The remote one binds one Tailscale address
(100.64.0.0/10) and answers only peers inside that range: Tailscale's device authentication is its first lock, and every other
check above is the second. It reads and writes (the board is used from a phone) behind that very gate: a write needs the secret,
the Host of that listener and no Origin or exactly that Host, so a page of another site cannot post. Two things stay on this
machine: starting the editor (a process start here, pointless from a phone). `read_only` (`--remote-readonly`) closes the
remote listener to every write and hides the answers tray from it, as the first version of it was.
"""
from __future__ import annotations

import hmac
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import quote

TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")        # the only addresses Tailscale hands out (CGNAT range)
LOOPBACK = "127.0.0.1"
MAX_BODY = 16 * 1024
BODY_LIMITS = {"/telemetria": 256 * 1024}                      # the usage batches of the page are bigger than an answer
READ_VERBS = frozenset({"GET", "HEAD", "OPTIONS"})
TRAY_PATHS = frozenset({"/api/v1/answers", "/respuestas", "/envios"})      # the tray: hidden from a read-only tailnet listener
LOCAL_ONLY_POSTS = frozenset({"/api/v1/abrir"})                   # starts a process on this machine: never over the tailnet
_LOCAL_ORIGIN = re.compile(r"http://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?")


@dataclass(frozen=True)
class Listener:
    """One place the server listens, with the names it answers to."""
    bind: str
    port: int
    remote: bool = False
    names: tuple[str, ...] = ()                       # extra host names (MagicDNS) the remote listener answers to
    read_only: bool = False                           # remote only: refuse every write and hide the tray (`--remote-readonly`)
    peers: ipaddress.IPv4Network = field(default=TAILSCALE_NET)   # tests widen it to loopback: they cannot own a Tailscale address

    def __post_init__(self):
        if not 0 <= self.port <= 65535:
            raise ValueError("port out of range")
        if not self.remote:
            if self.bind != LOOPBACK:
                raise ValueError("the local listener binds 127.0.0.1 and nothing else")
            if self.read_only:
                raise ValueError("only the remote listener can be read only")
            return
        try:
            address = ipaddress.ip_address(self.bind)
        except ValueError:
            raise ValueError("the remote listener binds one concrete Tailscale address, never a name or every interface") from None
        if address.version != 4 or address.is_unspecified or address not in TAILSCALE_NET:
            raise ValueError("the remote listener binds one address of 100.64.0.0/10, never every interface, loopback or the home LAN")

    def hosts(self) -> frozenset[str]:
        names = (self.bind, *self.names) if self.remote else (LOOPBACK, "localhost")
        return frozenset(f"{name.lower()}:{self.port}" for name in names)


def origin_allowed(origin: str | None) -> bool:
    """No Origin (curl, a hook), «null» or «file://» (the board opened as a file) or a page served from this machine: who may READ.
    A post is narrower (the gate): no Origin, or exactly `http://<the Host it was reached on>`."""
    return origin is None or origin in ("null", "file://") or bool(_LOCAL_ORIGIN.fullmatch(origin))


def _fetch_allowed(headers, method: str, rest: str) -> bool:
    """Fetch Metadata: another site (or another port of this machine: `same-site`) may open a page of this server, never pull a file or
    an answer out of it. A `<script src>` is not stopped by CORS (a script is run, not read), and the chat files assign globals.
    Only a GET or HEAD navigation is allowed (VS Code's Simple Browser frames the page from a webview: a cross-site navigation), and the
    renderers under `/vendor/`, which a sandboxed preview loads from an opaque origin and which hold nothing private. A request without
    the header (curl, a hook, an old browser) is judged by the other checks alone."""
    sites = _header(headers, b"sec-fetch-site")
    if not sites:
        return True
    if len(sites) != 1:
        return False
    if sites[0].strip().lower() not in ("cross-site", "same-site"):
        return True                                                   # same-origin, or `none` (an address typed or a bookmark)
    modes = _header(headers, b"sec-fetch-mode")
    if len(modes) == 1 and modes[0].strip().lower() == "navigate" and method in ("GET", "HEAD"):
        return True
    return rest.startswith("/vendor/") and ".." not in rest


class _BodyTooLarge(Exception):
    pass


def _header(headers, name: bytes) -> list[str]:
    return [v.decode("latin-1") for k, v in headers if k == name]


def _put(headers: list, name: bytes, value: bytes) -> None:
    headers[:] = [(k, v) for k, v in headers if k != name]
    headers.append((name, value))


class Gate:
    """The ASGI middleware. Everything that is not HTTP is closed or passed on untouched (lifespan)."""

    def __init__(self, app, *, secret: str, listener: Listener):
        self.app, self.secret, self.listener = app, secret, listener
        self._hosts = listener.hosts()
        # A browser may read an answer only from the page the server itself serves: `Origin` equal to `http://<the Host it was reached on>`.
        # «null», «file://», the other loopback name and any other local port are answered (a script, the board opened as a file)
        # but never allowed to read. The tray's preflight on the tailnet is the gate's 404 (the tray is hidden before the verb is read).
        self._cors_origins = frozenset(f"http://{host}" for host in self._hosts)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers", [])
        origin_values = _header(headers, b"origin")
        origin = origin_values[0] if len(origin_values) == 1 else (None if not origin_values else "<many>")
        hosts = _header(headers, b"host")
        host = hosts[0].lower() if len(hosts) == 1 else None
        # only the origin of the very host the page was reached on: `localhost:p` may not read what `127.0.0.1:p` serves
        out = _Out(send, origin if origin is not None and origin == f"http://{host}" and origin in self._cors_origins else None)
        verdict = self._check(scope, headers, origin)
        if isinstance(verdict, int):
            await out.reply(verdict, allow=",".join(sorted(READ_VERBS)) if verdict == 405 else None)
            return
        if scope["path"] == f"/{self.secret}" and scope["method"] in ("GET", "HEAD"):
            # without the last slash the page's relative files resolve one level up, outside the secret: it would show but never send
            query = scope.get("query_string", b"")
            await out.redirect(f"/{self.secret}/".encode("latin-1") + (b"?" + query if query else b""))
            return
        scope = {**scope, "path": verdict, "raw_path": quote(verdict).encode("ascii")}
        method = scope["method"]
        if method == "OPTIONS":
            await out.preflight()
            return
        if method == "POST":
            limit = BODY_LIMITS.get(verdict, MAX_BODY)
            bad = self._post_problem(headers, limit)
            if bad:
                await out.reply(bad)
                return
        try:
            await self.app(scope, self._limited(receive, limit) if method == "POST" else receive, out)
        except _BodyTooLarge:
            if not out.started:
                await out.reply(413)

    # ---- the checks, in the order the old server ran them
    def _check(self, scope, headers, origin) -> int | str:
        if self.listener.remote:
            peer = scope.get("client")
            try:
                address = ipaddress.ip_address(peer[0]) if peer else None
            except ValueError:
                address = None
            if address is None or address.version != 4 or address not in self.listener.peers:
                return 403
        hosts = _header(headers, b"host")
        host = hosts[0].lower() if len(hosts) == 1 else None
        if host not in self._hosts:
            return 403
        if self.listener.remote:
            if origin is not None and origin != f"http://{host}":
                return 403
        elif not origin_allowed(origin):
            return 403
        if scope["method"] == "POST" and origin is not None and origin != f"http://{host}":
            return 403                    # a write comes from a script (no Origin) or from the page this very server serves, nothing else
        rest = self._strip_secret(scope["path"])
        if rest is None:
            return 404
        if not _fetch_allowed(headers, scope["method"], rest):
            return 403
        if self.listener.remote and scope["method"] not in READ_VERBS and (self.listener.read_only or rest in LOCAL_ONLY_POSTS):
            return 405
        if self.listener.remote and self.listener.read_only and rest in TRAY_PATHS:
            return 404
        return rest

    def _strip_secret(self, path: str) -> str | None:
        """The path under the secret segment, or None. The comparison does not stop at the first different byte."""
        _, _, tail = path.partition("/")
        segment, slash, rest = tail.partition("/")
        if not hmac.compare_digest(segment.encode("utf-8"), self.secret.encode("utf-8")):
            return None
        return slash + rest if slash else "/"

    def _post_problem(self, headers, limit: int = MAX_BODY) -> int | None:
        types = _header(headers, b"content-type")
        if len(types) != 1 or types[0].split(";")[0].strip().lower() != "application/json":
            return 415
        lengths = _header(headers, b"content-length")
        if lengths:
            try:
                size = int(lengths[0])
            except ValueError:
                return 400
            if size > limit:
                return 413
        return None

    @staticmethod
    def _limited(receive, limit: int = MAX_BODY):
        seen = 0

        async def limited():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _BodyTooLarge
            return message
        return limited


class _Out:
    """The `send` the routes see: adds the hardening headers (and the CORS ones for an allowed origin) to every answer."""

    def __init__(self, send, cors_origin: str | None):
        self._send, self._origin, self.started = send, cors_origin, False

    async def __call__(self, message):
        if message["type"] == "http.response.start":
            self.started = True
            headers = list(message.get("headers", []))
            _put(headers, b"cache-control", b"no-store")
            _put(headers, b"referrer-policy", b"no-referrer")          # the secret is in the path: never hand it to a link
            _put(headers, b"x-content-type-options", b"nosniff")
            if self._origin is not None:
                _put(headers, b"access-control-allow-origin", self._origin.encode("latin-1"))
                _put(headers, b"vary", b"Origin")
            message = {**message, "headers": headers}
        await self._send(message)

    async def reply(self, status: int, allow: str | None = None) -> None:
        headers = [(b"content-type", b"application/json"), (b"content-length", b"0")]
        if allow:
            headers.append((b"allow", allow.encode()))
        await self({"type": "http.response.start", "status": status, "headers": headers})
        await self({"type": "http.response.body", "body": b""})

    async def redirect(self, location: bytes) -> None:
        await self({"type": "http.response.start", "status": 307, "headers": [(b"location", location), (b"content-length", b"0")]})
        await self({"type": "http.response.body", "body": b""})

    async def preflight(self) -> None:
        headers = [(b"content-length", b"0")]
        if self._origin is not None:               # nothing is granted to an origin that is not the served one
            headers += [(b"access-control-allow-methods", b"GET, POST, OPTIONS"), (b"access-control-allow-headers", b"content-type"),
                        (b"access-control-allow-private-network", b"true"), (b"access-control-max-age", b"600")]
        await self({"type": "http.response.start", "status": 204, "headers": headers})
        await self({"type": "http.response.body", "body": b""})
