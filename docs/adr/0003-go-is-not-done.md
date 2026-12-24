# ADR 0003: "go" is not "done"

- Status: Accepted
- Date: 2026-12-04 (0.1.0, `fd54e2f`)

## Context

An answer such as "go" approves a decision; it does not finish the work. The README names the failure this causes: "An agent finishes and nobody writes down the result" and a vague "yes" being read as a wider order than it was (README, "Why").

## Decision

A decision has three states, and the human's answer moves it only one step:

```mermaid
stateDiagram-v2
    [*] --> open: add
    open --> running: go
    running --> closed: close, with evidence
    open --> closed: close, with evidence
```

- `go` sets `running_since` and nothing else (`go` in `src/panoptic_board/domain/board/model.py`). It is refused for an action, which has no "go" (`tests/test_model.py::test_go_only_applies_to_decisions`).
- A decision that is running leaves the human's list but stays on the board, counted separately (`board_line` reports `decisions` open and `running` apart; the sample prints `2 decisions open, 5 running, ...`).
- A decision that has been running for more than 24 hours is flagged as "does not add up" (`RUNNING_STALE_HOURS = 24`, `mismatches`; `tests/test_model.py::test_mismatch_running_for_more_than_a_day`).
- A question is not an order: an answer typed in the page that is a question stays a question; the answer covers only what the row names (README, "The loop").

## Consequences

- Approved work cannot disappear from view: it stays visible with its age until somebody closes it ([ADR 0004](0004-closing-a-decision-needs-evidence.md)).
- The 24-hour threshold is a constant in the code; the repository does not record why 24.
- The board only records that the human said "go"; it does not run anything. The tray is read by an agent that decides what each line means (README, "Send without leaving the page").

## Alternatives considered

Not recorded. The model has the two states `open` and `running` before `closed`; a single "approved = done" state is what this decision avoids.
