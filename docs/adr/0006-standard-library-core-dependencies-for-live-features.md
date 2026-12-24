# ADR 0006: Standard-library core; dependencies arrived with the live features

- Status: Accepted, and it amends an earlier rule that no longer holds as written
- Date: 2026-12-04 (zero dependencies, `fd54e2f`); 2026-12-13 (dependencies declared, `deecf5e`)

## Context

Version 0.1.0 declared `dependencies = []` in `pyproject.toml`, and `CONTRIBUTING.md` said "Zero runtime dependencies. The package uses the Python standard library only." On 2026-12-13 the layered-skeleton commit `deecf5e` declared four runtime dependencies: `fastapi`, `uvicorn`, `sqlalchemy` and `mcp`. The commit message does not give the reason. What the code shows is what uses them.

## Decision

Keep the board itself on the standard library and let only the newer features use packages.

Measured on 2026-12-23 in a clean virtual environment with `pip install --no-deps` (no `fastapi`, `uvicorn`, `sqlalchemy` or `mcp`):

- `init --sample`, `add`, `go`, `close`, `build`, `line` and the plain `serve` worked, and a refused `close` still exited `2`;
- `index` failed with `ModuleNotFoundError: No module named 'sqlalchemy'`.

The code agrees: `sqlalchemy` is used only under `src/panoptic_board/infrastructure/sqlite/`, `fastapi` and `uvicorn` only under `src/panoptic_board/interface/http/` (`app.py`, `serve.py`) and `mcp` only in `src/panoptic_board/interface/mcp/server.py`. The layer contracts in `pyproject.toml` forbid these packages in `domain` and `application` (`tests/architecture/test_layers.py`).

## Consequences

- The former README badge "dependencies: 0" and that sentence in `CONTRIBUTING.md` were true of the board core, not of `pip install panoptic-board`, which installs the four packages and what they pull in (more than 30 packages in a clean environment, measured with `pip list`). Neither file claims zero dependencies any more.
- The packages are not optional extras: `pyproject.toml` lists them under `dependencies`, so even a user who only wants the static page installs them.
- `tests/test_packaging.py` and a CI step check that the declared dependency floors resolve and import.

## Open question

Whether to move the live features behind an extra (for example `pip install panoptic-board[live]`) so that the base install is dependency-free again is not decided anywhere in the repository. It is a choice for the maintainer.

## Alternatives considered

Not recorded in the repository.
