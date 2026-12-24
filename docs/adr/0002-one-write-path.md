# ADR 0002: One write path that proves nothing else moved

- Status: Accepted
- Date: 2026-12-04 (`fd54e2f`); the rules became pure functions on 2026-12-14 (`b1a94d4`)

## Context

Agents write the board concurrently and at any hour. A wrong write that silently changes a neighbouring row, or loses a write made at the same moment, would make the board untrustworthy, and its whole value is that it can be trusted (README, "One write path").

## Decision

Every change to `board.json` goes through `mutate` (`src/panoptic_board/infrastructure/files/board_json_store.py`), which, under an exclusive file lock:

1. loads and validates the board;
2. applies one change;
3. fingerprints every row before and after and checks that only the target row differs, that the version moved by exactly one and that rows kept their order (`src/panoptic_board/domain/board/write_rules.py`);
4. writes a temporary file and atomically replaces the board.

If a rule fails, the file is left untouched and the CLI exits with code `2` and a message (measured: a refused `close` printed `panoptic-board: X-1 is a decision: closing it needs evidence ...` and exited `2`). The rules are pure functions so that any other file store can reuse them and "two stores cannot drift apart" (docstring of `write_rules.py`).

The lock is one module for every operating system (`src/panoptic_board/infrastructure/locks.py`): `fcntl` on POSIX, `msvcrt` on Windows, and a test forbids `fcntl` anywhere else (`tests/architecture/test_no_fcntl.py`).

## Consequences

- Concurrent writers lose nothing: three real processes writing 50 notes each end with exactly 150 more versions (`tests/test_concurrency.py`).
- A stray change fails loudly instead of corrupting a neighbour (`tests/test_store.py`: `test_mutate_refuses_when_another_row_changed`, `test_mutate_refuses_a_removed_row`).
- On Windows the replace can be refused while a reader holds the file; it is retried for a bounded time and then raised, never swallowed (`replace_waiting`, `tests/test_store.py::test_replace_retries_a_permission_error_and_gives_up_loudly`).
- Nothing forces an agent to use the CLI: a direct edit of the JSON bypasses the "nothing else moved" check, though `load` still validates what it reads. The README asks agents to use the CLI; it is a convention, not a barrier.
- Every write rewrites the whole file (`dumps` indents it with `json.dumps(..., indent=2)`).

## Alternatives considered

Not recorded in the repository. `CONTRIBUTING.md` states the rule ("Every change to the board file goes through `store.mutate`") but not what it was chosen over.
