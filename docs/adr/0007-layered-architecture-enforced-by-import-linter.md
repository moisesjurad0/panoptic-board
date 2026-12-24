# ADR 0007: Layers enforced by import-linter contracts that can fail

- Status: Accepted
- Date: 2026-12-13 (`deecf5e`)

## Context

The package began as a few flat modules (`model`, `store`, `tray`). When the read model, the HTTP server and the MCP tools were added, a layout where each piece could import any other would let framework code leak into the rules of the board. The commit that introduced the layers is titled "layered package skeleton with import-linter contracts and architecture gates that can fail".

## Decision

Four layers under `src/panoptic_board/`, with their dependency rules in `pyproject.toml` (`[tool.importlinter]`) and run by CI as `lint-imports`:

```mermaid
flowchart TB
    I[interface<br/>http, mcp] --> A[application<br/>commands, queries]
    F[infrastructure<br/>files, sqlite, locks] --> A
    A --> D[domain<br/>board, outbox, conversation]
```

- `domain` imports nothing from the other layers and no framework (`fastapi`, `pydantic`, `sqlalchemy`, `httpx`, `uvicorn`, `starlette`, `anyio`, `mcp`).
- `application` is pure: no `interface`, no `infrastructure`, no frameworks.
- `application.queries` and `application.commands` do not know each other (CQRS split).
- `interface` and `infrastructure` are siblings: neither imports the other.
- `include_external_packages = true`, with a comment that without it the framework bans "would always pass".

The gate is itself tested: `tests/architecture/test_layers.py` plants an intruder import in a copy of the package and checks that each kind of contract breaks. Its docstring records why: "A gate that cannot fail is theatre", and the previous gate "silently skipped itself on Windows". Other architecture tests ban absolute paths in the package, `fcntl` outside the lock adapter, a private profile import, and joining request data into a file path.

The old module names (`model`, `store`, `tray`, `server`) remain as aliases of the layered modules, "kept until 0.4" (`src/panoptic_board/tray.py`).

## Consequences

- A layer violation fails CI instead of a review.
- `import-linter` is a development dependency (`[project.optional-dependencies] dev`), so `pip install -e . pytest`, the command `CONTRIBUTING.md` used to give, is not enough to run the architecture tests.
- Aliases add a second way to import the same thing until they are removed.

## Alternatives considered

Not recorded.
