# panoptic-board: design overview

Every claim below points to the file or test that shows it. Where the repository does not record a reason, this document says what the code does and leaves the reason out.

## Goals

- Show one person who runs many AI agents what waits for them, what waits for someone else and what is running (README).
- Keep the state in one file that can be read, versioned and audited ([ADR 0001](../adr/0001-json-file-as-source-of-truth.md)).
- Make the loop honest: a question is not an order, "go" is not "done", nothing closes without evidence ([ADR 0003](../adr/0003-go-is-not-done.md), [ADR 0004](../adr/0004-closing-a-decision-needs-evidence.md)).

## Non-goals

- Running or approving anything. The server only queues the human's answers; an agent decides what each line means (README, "Send without leaving the page").
- Hooks for a specific agent runtime: the board stores what agents write through the CLI, and how they call it is left to the user (README, "Scope").
- User accounts or multi-user permissions: access is a secret path on a local listener ([ADR 0008](../adr/0008-guarded-local-server.md)).

## Requirements

| # | Requirement | Where it is enforced | Test |
| --- | --- | --- | --- |
| R1 | The board state is one JSON file; the page and the read model are derived from it | `store`, `build`, `infrastructure/sqlite/schema.py` | `tests/test_store.py`, `tests/test_build.py`, `tests/infrastructure/test_rebuild.py` |
| R2 | A write changes one row, moves the version by one and keeps row order, or the file is left untouched | `domain/board/write_rules.py`, `board_json_store.mutate` | `tests/domain/test_write_rules.py`, `tests/test_store.py` |
| R3 | Concurrent writers, in several processes, lose nothing | `infrastructure/locks.py` | `tests/test_concurrency.py`, `tests/infrastructure/test_locks.py` |
| R4 | `go` marks a decision running, never closed | `domain/board/model.py: go` | `tests/test_model.py` |
| R5 | A decision closes only with well-formed evidence | `model.py: close, validate, EVIDENCE` | `tests/test_model.py`, `tests/test_cli.py` |
| R6 | The generated page loads nothing from the network | `template.html`, `build.py` | `tests/test_build.py` |
| R7 | The server refuses by default: host, origin, secret, fetch metadata, body size | `interface/http/security.py` | `tests/interface/web/test_http_security.py`, `test_http_probes_live.py` |
| R8 | Layers do not leak: the domain and application know no framework | `pyproject.toml` `[tool.importlinter]` | `tests/architecture/test_layers.py` |
| R9 | The MCP tools only read | `interface/mcp/server.py` (connection opened `mode=ro`, every tool annotated read-only) | `tests/interface/test_mcp_tools.py` |

## Architecture

```mermaid
flowchart LR
    CLI[CLI<br/>cli.py] --> APP[application<br/>commands and queries]
    HTTP[HTTP server<br/>FastAPI] --> APP
    MCP[MCP tools<br/>stdio] --> APP
    APP --> DOM[domain<br/>board rules, answers, messages]
    FILES[(board.json<br/>tray .jsonl)] --- INF[infrastructure<br/>files, locks, sqlite]
    INF --> APP
    SQL[(SQLite read model<br/>rebuildable)] --- INF
    BUILD[build.py] --> PAGE[board.html]
    FILES --> BUILD
```

Source layout (`src/panoptic_board/`): `domain/` (pure rules), `application/` (board commands, queries, events, ports), `infrastructure/` (JSON file store, the lock, the tray file, the SQLite projection and ingest, a rotating logbook), `interface/` (`http/`, `mcp/`, settings), plus `cli.py`, `build.py`, `template.html` and `profiles/`. The layer contracts are in [ADR 0007](../adr/0007-layered-architecture-enforced-by-import-linter.md). `model.py`, `store.py`, `tray.py` and `server.py` at the top level are aliases of the layered modules, kept until 0.4.

## Data model

`board.json` holds `title`, `version`, `stamp` and one optional list per section: `decisions`, `actions`, `inbox`, `docs`, `cards`, `outbox`, `progress`, `briefs`, `agents`, `health`, `chats`, `inventory` (`SECTIONS` in `domain/board/model.py`). `decisions`, `actions`, `inbox`, `docs`, `outbox` and `briefs` share one id namespace, because the page answers them all as `ID, text`; a duplicate id is rejected by `validate`.

A **row** is a decision (a question with a recommendation) or an action (something only the human can do). A **card** groups rows by topic and has a status that falls in one of four columns: `todo`, `wip`, `stopped` (`waiting`, `blocked`, `deferred`) and `done` (`done`, `dropped`). A stopped card can say what holds it: `person`, `tool`, `dev` or `card`.

```mermaid
stateDiagram-v2
    [*] --> open: add
    open --> running: go (decisions only)
    running --> closed: close with evidence
    open --> closed: close with evidence (decision), close (action)
```

The board "does not add up" when a `wip` card has no rows, when a card that is not done has only closed rows, or when a decision has been running for more than 24 hours (`mismatches`).

## Interfaces

- **CLI** (`panoptic-board`): `init`, `add`, `note`, `go`, `close`, `card`, `inbox`, `docs`, `outbox`, `progress`, `brief`, `agent`, `health`, `chat`, `tray`, `line`, `build`, `serve`, `index`, `mcp`, `doctor`. Global `--board PATH` and `--git`. A refused write exits with code `2`.
- **Static page**: one HTML file from `build`.
- **Local server** (`serve`): the page, plus a write to the answers tray; `serve --profile NAME` adds `/api/v1/board` (ETag, gzip, `304`), `/api/v1/events` (server-sent events), chats, health, answers, usage events and `/api/v1/abrir`, all under the secret path. Details in [reference.md](../reference.md) and [ADR 0008](../adr/0008-guarded-local-server.md).
- **MCP** (stdio, read-only): `search_messages`, `get_message`, `get_thread`, `get_day`, `list_pending`, `get_row`, `list_cards`, `chat_status`.
- **Profiles**: a private setup can plug its own data in through the `panoptic_board.profiles` entry-point group. The shipped one is `generic`.

## Failure modes

| What goes wrong | What happens | Evidence |
| --- | --- | --- |
| A write breaks a rule | The file is untouched, exit code `2`, a message says why | `tests/test_store.py::test_a_failed_rule_leaves_the_file_untouched`; a refused `close` measured |
| Two processes write at once | They take turns on one lock; the wait is bounded, a hung holder ends in `LockTimeout` | `tests/test_concurrency.py`, `infrastructure/locks.py` |
| Windows holds the board file open during a replace | The replace is retried for a bounded time, then the error is raised | `replace_waiting`, `tests/test_store.py` |
| The page is open while the file changes | The server redraws it in place; the stream sends a heartbeat every 15 s and the page says "no server since HH:MM" when it drops | `CHANGELOG.md` |
| A computation of the board fails in the live server | The last good answer is served, marked `stale` | `CHANGELOG.md` |
| The read model is damaged or out of date | Delete it and run `index --rebuild`; `doctor --integrity` checks SQLite and the text index against the messages | `infrastructure/sqlite/rebuild.py`, `integrity.py` |
| A request tries to read another file | Nothing from a request is used to build a path | `tests/architecture/test_no_request_path_join.py` |

## Look

The page's look is a copy, inside `template.html`, of a small shared base (token names and scales) and one theme (values), decided in [ADR 0009](../adr/0009-shared-design-base-one-chip-three-buttons.md). Components read tokens and never write a colour.

| Piece | Rule |
|---|---|
| Colour | one `:root` block and its dark media block; every tone is a pair, `--x` and `--x-bg`; text on a solid fill is `--on-accent` |
| Contrast | every tone reaches 4.5:1 on its soft fill, on a card and on the page, in both schemes; pinned by `tests/test_design_base.py` |
| Chip | `.chip` with `data-tone` (`ok`, `warn`, `hot`, `info`, `teal`, `rose`, `violet`, `solid`); a state word maps to a tone in `TONE` in the script |
| Button | `.btn`; `data-kind="primary"` or `"toggle"`; a toggle is lit by `aria-pressed`, `aria-expanded` or `.on`; `data-done` marks a finished action |
| Touch | a button is 44 px tall on a coarse pointer |
| Motion | every animation is off under `prefers-reduced-motion` |

Light values (accent `#2265d9`, ok `#1b7a51`, warn `#936119`, hot `#bf400c`, teal `#0a736e`, rose `#b8315a`) and the dark ones are in the `:root` blocks; read them there, so there is one place to be wrong.

## Test strategy

- Tests go through the public interface (`cli.main`, `store`, `model`, `build.render`), written first (`CONTRIBUTING.md`).
- Look: `tests/test_design_base.py` and `tests/test_design_components.py` read the template's CSS and script (values, 4.5:1 contrast, one chip, three buttons).
- Layers: `lint-imports` plus architecture tests that plant a violation to prove each gate can fail.
- Concurrency: real processes, not threads (`tests/test_concurrency.py`).
- HTTP: unit tests against the ASGI app and probes against a real `uvicorn`; the served page in a real browser is behind `pytest -m e2e` (Playwright).
- CI (`.github/workflows/test.yml`): Linux and Windows on Python 3.11, 3.12 and 3.13, macOS on 3.12, plus a smoke test of the installed command (`init --sample`, `build`, `line`).

Measured on 2026-12-23 at commit `9a07e2b`, on Windows with Python 3.11, following `CONTRIBUTING.md` with the `dev` extra: `929 passed, 3 skipped, 10 deselected` in 204 s (the deselected ones are the `e2e` and `gate` marks, which `pyproject.toml` skips by default), and `lint-imports` reported `6 kept, 0 broken`.
