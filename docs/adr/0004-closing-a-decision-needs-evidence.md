# ADR 0004: A decision closes only with evidence

- Status: Accepted
- Date: 2026-12-04 (0.1.0, `fd54e2f`)

## Context

Given [ADR 0003](0003-go-is-not-done.md), something has to say when a running decision is really finished. If anybody could close it with free text, the board would repeat the problem it exists to solve: "done" with nothing to check.

## Decision

Closing a decision requires evidence, and the tool refuses otherwise. Evidence is one of `commit:<sha>`, `pr:<n>`, `run:<id>`, `issue:<n>` or an `http(s)` link (`EVIDENCE` in `src/panoptic_board/domain/board/model.py`). The rule is enforced in three places:

- `close` raises when a decision is closed without evidence;
- `note --evidence` and `close --evidence` reject a malformed value (`tests/test_model.py::test_malformed_evidence_is_rejected`);
- `validate`, run on every load and save, rejects a stored closed decision with no evidence, so a hand-edited file cannot slip one in (`tests/test_model.py::test_validate_rejects_a_closed_decision_without_evidence`).

An action is different: it closes "on the human's word" (`tests/test_model.py::test_an_action_closes_on_the_humans_word`), because it is something only the human can do and there is no artifact to point to.

## Consequences

- Every closed decision carries a pointer that a reader can follow.
- The tool checks the **shape** of the evidence, not that the commit or pull request exists or proves the work. A well-formed but meaningless `run:1` is accepted.
- Closing needs the evidence at the moment of closing; an agent without a commit, PR, run or link has to say so in a note and leave the row open.

## Alternatives considered

Not recorded. The code shows the chosen rule only.
