# ADR 0001: One JSON file is the source of truth

- Status: Accepted
- Date: 2026-12-04 (first commit of the model, `fd54e2f`)

## Context

The board has to be readable by a person, versionable and auditable (README, "Why"). Several agents and the human touch it, so there must be exactly one place that holds the state.

## Decision

The state of the board is one plain JSON file, `board.json`: `title`, `version`, `stamp` and one list per section (`SECTIONS` in `src/panoptic_board/domain/board/model.py`). Everything else is derived from it:

- the HTML page is generated from the file by `panoptic-board build` (`src/panoptic_board/build.py`);
- the SQLite read model used by `index`, `mcp` and `serve --profile` is a projection, documented as "always rebuildable" in `src/panoptic_board/infrastructure/sqlite/schema.py`; `index --rebuild` makes it again and it lives outside the repository;
- the answers the page sends are not written into the board: they go to a separate append-only file, the tray (`board.answers.jsonl`, `src/panoptic_board/infrastructure/files/outbox_jsonl.py`).

Every list is optional, so a board from v0.1 opens as it is (README, "Data format"); 0.2.0 added sections to the file (`CHANGELOG.md`).

## Consequences

- The page cannot drift from the data: it is regenerated, never edited.
- `git diff` on `board.json` is a complete audit trail; `--git` commits only that file (`tests/test_store.py::test_git_commit_commits_only_the_board_file`).
- A projection can be deleted and rebuilt, so a corrupt index is never a data loss.
- One file means one lock and one writer at a time, see [ADR 0002](0002-one-write-path.md). Limits on the size of the board are not documented.
- A hand edit of the file is possible, but `load` validates it and refuses an invalid board (`tests/test_store.py::test_load_rejects_an_invalid_board`).

## Alternatives considered

The repository does not record that alternatives were weighed. What it shows is the choice itself: a file instead of a database for the state, with the database (SQLite) used only as a rebuildable index over chat files.
