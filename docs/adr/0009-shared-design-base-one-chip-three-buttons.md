# ADR 0009: The page keeps its own copy of a shared design base: values from one theme, one chip, three buttons

- Status: Accepted
- Date: 2026-12-26

## Context

The page had grown two look problems that no test saw:

- **Light tones missed 4.5:1.** Measured on 2026-12-26, text on its own soft fill reached 4.12 (`--accent`), 3.80 (`--ok`), 3.25 (`--warn`), 4.46 (`--hot`), 4.21 (`--teal`) and 4.46 (`--rose`). White text on the dark accent was 2.71.
- **Two families for the same piece.** A small label existed three times (`.pill`, `.bd`, `.n`) and a button four times (`.btn` with `.primary` and `.ok`, `.chipb`, `.usebtn`), each with its own radius, size and colours.

The same author keeps other projects with the same needs. Their names and values were gathered into one small base (token names and scales) and one theme (values). Copying is by design: a project loads nothing from another site, and a base that lives elsewhere would break [ADR 0005](0005-one-self-contained-page.md).

## Decision

1. **The template carries its own copy** of the base's token names and scales (type size and weight, space, corners, layers, touch target) and of the "board" theme values, in one `:root` block and its dark media block, under a comment with the version it was copied from (0.1.1). Nothing is loaded from outside.
2. **Light values follow the theme:** `--accent` `#2265d9`, `--ok` `#1b7a51`, `--warn` `#936119`, `--hot` `#bf400c`. Dark values did not change. `--on-accent` is the text on a solid accent fill (`#ffffff` light, `#0b1020` dark); no rule writes `#fff` any more.
3. **The page's own tones stay local.** `--teal`, `--rose`, `--violet` and `--lane` exist only here, so they are not part of the base. Teal and rose were darkened (`#0a736e`, `#b8315a`) to reach the same 4.5:1.
4. **One chip.** `.chip` with `data-tone` (`ok`, `warn`, `hot`, `info`, `teal`, `rose`, `violet`, `solid`; no attribute is grey). A word of state or severity maps to its tone in one table of the script (`TONE`). It replaces `.pill`, `.bd` and `.n`.
5. **One button, three kinds.** `.btn` (plain), `data-kind="primary"` (solid accent, `--on-accent` text) and `data-kind="toggle"` (soft accent with a border while `aria-pressed`, `aria-expanded` or `.on`; unlit it is a plain button). `data-done` marks a finished action (copied, read). It replaces `.btn.primary`, `.btn.ok`, `.chipb` and `.usebtn`. On a coarse pointer a button is at least 44 px tall.
6. **A test pins it** (`tests/test_design_base.py`, `tests/test_design_components.py`): the theme values, 4.5:1 for every tone on its soft fill, on a card and on the page in both schemes, the text pairs, no hard-coded text colour on a solid fill, and that the old families are neither styled nor emitted.

## Consequences

- A value that drifts, or a fourth chip that grows back, fails a test instead of reaching a screen.
- Chips now carry a thin border in their tone, and filter chips are button-shaped (8 px corner) instead of pills. The look changes slightly on every view, so the screenshots in `docs/` are older than the page until they are retaken.
- The copy can fall behind the base. Updating it is a choice made when the page is touched for its own reasons, and the version line says what it holds.
- Not done: moving the page's other raw sizes, spaces and corners onto the scales (the tokens exist and the new components use them), the tab and segment controls (`.tabs`, `.lang`, `.opt`, `.starb`), and the sideways scroll at 412 px on the board and pending views, which comes from the kanban column and the in-progress line, not from this change.

## Alternatives considered

- Load the base from its own site: rejected by ADR 0005.
- Keep the old classes as aliases of the new ones: rejected; two names for one piece is how the families grew.
- A fourth button kind for the copied and read states: rejected; they are a state (`data-done`), not a kind.
