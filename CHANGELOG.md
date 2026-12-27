# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Server: a file the page asks for beside itself no longer waits for the board. The server used to compute the board answer before every lookup, so a history day queued behind each recomputation (about 3 s on a large board). A source may now say `needs_board(name)`; only a `False` skips the board, and a source that does not say, or fails saying, is served as before.
- Look: the page keeps its own copy of a shared design base and its board theme ([ADR 0009](docs/adr/0009-shared-design-base-one-chip-three-buttons.md)). The light accent, ok, warn, hot, teal and rose are darker so that every tone reaches 4.5:1 on its soft fill (it was 3.25 to 4.46), and text on a solid fill uses `--on-accent` (white on the dark accent was 2.71:1). One `.chip` with a `data-tone` replaces `.pill`, `.bd` and `.n`; one `.btn` with the kinds `primary` and `toggle` replaces `.btn.primary`, `.btn.ok`, `.chipb` and `.usebtn`. Filter chips are button-shaped, chips have a thin border in their tone, and buttons are 44 px tall on a touch screen. Two tests pin it (`tests/test_design_base.py`, `tests/test_design_components.py`).
- Documentation follows the family standard: the design document moved to `docs/design/overview.md`, the page tour and the command reference moved out of the README to `docs/tour.md` and `docs/reference.md` (with Spanish versions), a new mark and social preview, and the author name is spelled Moises Jurado.
- Documentation: a design overview, eight decision records (`docs/`), a README that no longer claims zero dependencies (the board core is standard-library only; the live server, read model and MCP tools need four packages) and a corrected development install (`pip install -e ".[dev]"`, which the architecture tests need).
- Python 3.11 is the oldest supported version. The declared FastAPI floor already needed it, so `pip install` failed on 3.10.
- The Tailscale listener (`serve --remote`) now reads and writes, so the board can be used from a phone: the answers tray is on it and a post is judged by the same gate as a local one (secret path, the listener's own `Host`, `Origin` absent or exactly that `Host`, JSON, size, Fetch Metadata). Starting the editor (`/api/v1/abrir`) stays local. `--remote-readonly` keeps the old behaviour (reads only, no tray).
- On a phone, the board and the pending view no longer scroll sideways: the single column can shrink and the in-progress lines wrap (`tests/e2e/test_narrow_screen.py`).

### Added
- `panoptic-board serve --profile NAME`: a FastAPI server under a secret path with the contract of the old server ported as tests (host, origin and secret checks, JSON-only posts of at most 16 KB, a read-only Tailscale listener) and `/api/v1/board` (ETag, gzip, single-flight, stale fallback), chats, health and answers. It keeps its own settings file.
- `panoptic-board index`, `mcp` and `doctor`: a SQLite read model over a folder of `feed-N.md` conversation files (full-text search with FTS5, incremental and idempotent ingest, one writer at a time, atomic rebuild) and eight read-only MCP tools over it.
- Profiles: the `generic` profile and the `panoptic_board.profiles` entry-point group for private ones.
- Layer contracts (`import-linter`) and architecture tests that can fail; CI on Linux, macOS and Windows.

- Live stream: `GET /api/v1/events` (server-sent events) announces `board {version}` and `chats {day,last_id}`; a new listener is first told the current state, a quiet stream sends a heartbeat every 15 s, and at most 8 pages may listen. The board is followed every 0.5 s while a page listens and the ingest every 2 s; both every 10 s while none does (`--live-every`, `--ingest-live-every`, `--refresh-every`, `--ingest-every`). The Tailscale listener streams too (read only).
- `GET /<secret>/`: the page the profile serves itself, with a Content-Security-Policy (nothing is loaded from, sent to or framed by anybody else; `--framing vscode|none|any` for who may frame it, VS Code's Simple Browser by default). The page reloads on a new board version keeping its scroll, and says «no server since HH:MM» when the stream drops. `GET /<secret>/servidor-local.js` tells the page where the server is.
- `tests/e2e` (`pytest -m e2e`): the served page in a real browser.

### Changed
- Board version: it follows the content, not the fingerprint. A recomputation that finds the same model (ignoring its `now`) keeps the version and the `ETag`, so the page gets a `304` every minute instead of a full answer. A source may declare `refreshing()`; its answer is then served marked `stale` until it finishes.

### Security
- Server: Fetch Metadata. A request another site makes (`Sec-Fetch-Site: cross-site` or `same-site`) is refused with `403` unless it is a `GET`/`HEAD` navigation (VS Code's Simple Browser still frames the page) or asks for `/vendor/` (the renderers a sandboxed preview loads). With the secret, a `<script src>` on any page used to run the chat files (`historial/*.js`, `telemetria/telemetria.js`, `servidor-local.js`) and read their globals. Requests without the header (curl, hooks) are unchanged.
- Server: a `POST` is taken only without an `Origin` or from exactly `http://<the Host it was reached on>`; `null`, `file://` and any other local port are refused (they were already denied by the browser's preflight; now the server refuses them too).

### Fixed
- Server: CORS is granted only when `Origin` is `http://<the Host the page was reached on>` (`localhost:p` no longer reads what `127.0.0.1:p` serves); a route that does not exist with the right secret is the very same empty 404 as a wrong secret (it used to answer `{"detail":"Not Found"}`).
- Server: CORS headers are sent only to the exact served origin (no more echo of `null`, `file://` or any `localhost:*`); a trailing slash is a 404 instead of a redirect that dropped the secret; the Tailscale listener no longer shows the answers tray; `HEAD` works on every read route.
- A chat day or message id with a trailing newline, or with digits of another script, was accepted by the query patterns.
- `pyproject.toml` could not be built: `keywords` and `classifiers` had slid under `[project.optional-dependencies]`.
- The board file and the tray were not locked on Windows; concurrent writers could lose a row (one lock for every system, `infrastructure/locks.py`).
- The local server answered a refused `POST` without reading its body, which reset the connection on Windows (a flaky test).

## [0.2.0] - 2026-12-06

### Added
- Kanban: cards fold to two lines; WIP is split into «waiting on you» and «under way»; a stopped card names what holds it (`person`, `tool`, `dev`, `card`) with its own tint; icon filters per column; drag a card to draft a move; a drawer with everything that hangs from a card; a score and a sort.
- Pending: answer buttons and a free text in every row, a reply bar that collects `ID, answer` lines, «In progress» limited to what really moves, the rest folded by kind, and an archive.
- `panoptic-board serve`: a loopback-only server under a secret path that serves the page fresh and takes answers into a tray (`board.answers.jsonl`). Per-row «Send» with a sending → sent → received animation, «Send all», and an in-place redraw when the board file changes. `tray list` and `tray deliver` for the reading side.
- New views and their sections in `board.json`: outbox, chats with bookmarks, agents (alive only, grouped by row, with a step ring and a timeline), progress by front, briefs, a library grouped by card, health with an inventory.
- CLI: `card set --icon --priority --blocked-by --blocker`, `inbox star|unstar`, `outbox add|set`, `progress add|stage`, `brief add|close`, `agent set|drop`, `health set|clear`, `chat add|star|unstar`, `tray list|deliver`, `serve`.
- Usage telemetry kept in the browser only: clicks per control, time per tab, a weekday × hour heatmap and a click heat overlay. Names of controls and positions, never a text; nothing is sent.
- Header search on every view, priority+ tabs with «More», and a boot that settles the tab bar and the title style before the first paint.
- A larger fictitious sample that shows every state, and larger screenshots.

### Changed
- A card now records `status_since`, the moment it entered its current status.

## [0.1.0] - 2026-12-04

### Added
- Board model with the rules of the loop: decisions move `open → running` on «go» and close only with evidence; actions close on the human's word.
- Cards in four columns (to do, in progress, stopped, done) and a «does not add up» check.
- `panoptic-board` CLI: `init`, `add`, `note`, `go`, `close`, `card set`, `inbox read`, `docs read`, `line`, `build`.
- Single write path: lock, one change, version bump, "nothing else moved" check, atomic replace; opt-in `--git` that commits only the board file.
- Single-file HTML page: system light/dark theme, phone layout, English and Spanish interface, colour title, lighthouse icon.
- Fictitious sample board, tests, English and Spanish READMEs, community files and CI.

[Unreleased]: https://github.com/moisesjurad0/panoptic-board/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/moisesjurad0/panoptic-board/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/moisesjurad0/panoptic-board/releases/tag/v0.1.0
