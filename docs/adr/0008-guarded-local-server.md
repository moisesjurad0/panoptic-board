# ADR 0008: The server is local, behind a secret path and a request gate

- Status: Accepted
- Date: 2026-12-06 (loopback server, `8a9c966`); hardened 2026-12-15 (Fetch Metadata, `cb6b671`); Tailscale write 2026-12-19 (`43df5c6`)

## Context

`serve` lets the page send answers back. The module docstring of `src/panoptic_board/interface/http/security.py` states the threat: "Any web page open on this machine can reach a local port." A page open in another tab could try to read the board or post answers.

## Decision

The server does as little as possible and refuses by default:

- It binds `127.0.0.1` only. An optional second listener (`--remote`) binds one Tailscale address in `100.64.0.0/10` and answers only peers in that range, never `0.0.0.0` and never the home LAN.
- Every route sits under a secret path segment kept, with the port, in an owner-only settings file (`src/panoptic_board/interface/settings.py`). A missing or wrong secret is the same empty 404 as an unknown route.
- A pure ASGI gate runs, in order: the listener, the `Host` (DNS rebinding), the `Origin`, the secret, Fetch Metadata, then the verb. A post must be JSON of at most 16 KB (256 KB for usage batches).
- CORS headers go only to the exact served origin.
- The server **runs nothing and approves nothing**: its one write is a line in the answers tray ([ADR 0003](0003-go-is-not-done.md)); an agent reads the tray and decides. Starting the editor (`/api/v1/abrir`) stays local-only.
- Nothing a request carries is used to build a file path; an architecture test enforces it (`tests/architecture/test_no_request_path_join.py`).
- The access log is off because the request line contains the secret.

The probes are tests: `tests/interface/web/test_http_security.py` and `test_http_probes_live.py` (the latter against a real `uvicorn`).

## Consequences

- A script on another origin cannot read the chats or post an answer; cross-site subresource loads are refused unless they are a navigation (so VS Code's Simple Browser can frame the page) or ask for `/vendor/`.
- Access control is a shared secret in the URL, not an account. Anyone who has the link and can reach the listener can use it. On Windows the folder's ACL, not the file mode, protects the settings file (README).
- The Tailscale listener is writable by default as of 2026-12-19; `--remote-readonly` restores the earlier read-only behaviour (`CHANGELOG.md`).
- The gate is the single place to change when a check is added, which is why each refusal has its own test.

## Alternatives considered

Not recorded in the repository.
