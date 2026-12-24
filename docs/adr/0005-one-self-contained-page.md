# ADR 0005: The page is one self-contained file that loads nothing

- Status: Accepted
- Date: 2026-12-04 (`29265dc`)

## Context

The board must be usable by opening a file, mailing it or putting it on a static host, with no build step (README, "And the small things"). It also shows work in progress, so it should not send anything anywhere.

## Decision

`panoptic-board build` writes one HTML file from `src/panoptic_board/template.html` and the board, with the styles, script and data inline (`src/panoptic_board/build.py`). `CONTRIBUTING.md` makes it a ground rule: "The generated HTML must not load anything from the internet." The two things that look like exceptions are local:

- the usage panel keeps its counters in the browser's `localStorage` and sends nothing; it stores names of controls, seconds and positions, never a text (`CHANGELOG.md`, 0.2.0);
- when the page is served by `serve --profile`, a `Content-Security-Policy` of `default-src 'none'` with `connect-src 'self'` lets it talk only to its own server (`src/panoptic_board/interface/http/shell.py`).

The interface follows the system light or dark theme with no toggle ("on purpose", README) and ships in English and Spanish.

## Consequences

- No network, no CDN: the page works offline and cannot break because a third party changed.
- The file is large (143,416 bytes for the sample board, measured) because the template and data are inlined.
- Every interface string lives in a dictionary inside the template (the `T` dictionary mentioned in `CONTRIBUTING.md`), so a translation is a change to that file.
- The server's live reload and "Send" buttons are optional extras on top of the same file; without `serve`, the buttons copy a line instead.

## Alternatives considered

Not recorded.
