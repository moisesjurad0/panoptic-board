<div align="center">

<img src="docs/logo.svg" width="96" alt="panoptic-board logo: a lighthouse inside a ring of cells">

# panoptic-board

**One page for the person who runs many AI agents.**
What is waiting for *you*, what is waiting for someone else, and what is running while you look away.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Zero dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)

English | [Español](README.es.md)

<img src="docs/screenshot-board.png" alt="The board view of the sample data: four counters, a «does not add up» warning and a kanban of cards" width="100%">

</div>

---

## Why

When you run several agents in parallel, the chat becomes the place where work gets lost. A question
scrolls away. A vague «yes» is read as a wider order than it was. An agent finishes and nobody writes
down the result. The next morning the real state of things lives only in your head.

**panoptic-board separates the two.** The chat is for talking. Anything that needs an answer, an
action or a follow-up lives in a row: with an owner, its context, a recommendation and a state, in one
JSON file you can read, version and audit. The page is generated from that file, so it never drifts
from it.

> The name: a panopticon is a round building with a tower in the middle that can see every cell. Here
> the tower is a lighthouse and the cells are your rows. It watches the work, not the people.

## The loop

```mermaid
flowchart LR
    A[Agent finds something<br/>that needs a human] --> B[Row with a<br/>recommendation]
    B --> C{You answer}
    C -- «go» --> D[Running<br/>leaves your list,<br/>stays visible]
    C -- a question --> B
    D --> E[Closed<br/>only with evidence:<br/>commit, PR, run, link]
```

Three rules make it work:

1. **A question is not an order.** A row asks one thing; the answer covers only what the row names.
2. **«go» is not «done».** A decision you approved leaves *your* list but stays on the board, with its
   age, until somebody closes it.
3. **Nothing closes without evidence.** Closing a decision requires a commit, a pull request, a run or
   a link. The tool refuses otherwise.

## Quick start (1 minute)

```bash
pipx install git+https://github.com/moisesjurad0/panoptic-board   # or: pip install .
panoptic-board init --sample      # a fictitious team, so you can see every state
panoptic-board build              # writes board.html next to board.json
open board.html                   # macOS; use xdg-open on Linux
```

Start your own with `panoptic-board init --title "My team"`.

## Commands

| Command | What it does |
|---|---|
| `add --kind decision --id API-INDEX --group API --question "…" --recommendation "…"` | A question for you, with the agent's recommendation |
| `add --kind action --id STORE-KEY --group MOBILE --question "…"` | Something only you can do |
| `go API-INDEX` | You said «go»: the decision is running, not closed |
| `note API-INDEX --text "…" [--evidence run:1187]` | Append progress to a row |
| `close API-INDEX --text "…" --evidence pr:42` | Close with evidence (`commit:`, `pr:`, `run:`, `issue:` or a link) |
| `card set API --status wip [--title "…"] [--note "…"]` | Cards group rows by topic: `todo`, `wip`, `waiting`, `blocked`, `deferred`, `done`, `dropped` |
| `inbox read ID` · `docs read ID` | Mark a message or a document as read |
| `line` | Print the board line: `1 decisions open, 2 running, 2 actions for you, 2 unread` |
| `build [--out site/index.html]` | Render the page |

Global options: `--board PATH` (default `./board.json`) and `--git`, which commits the board file
**and only it** after each write. Git is off by default.

### One write path

Every write takes a lock, applies one change, bumps the version, **proves that no other row moved**
and replaces the file atomically. If a rule fails, the file is left byte-for-byte untouched and the
command exits with code `2` and a message that says why. Point your agents at the CLI instead of
letting them edit the JSON, and the board stays trustworthy.

Add `board.json.lock` to your `.gitignore`.

## The page

- **One self-contained HTML file.** No server, no network, no build step. Open it, mail it, put it on
  any static host.
- **Follows your system theme**, light or dark. There is no toggle on purpose.
- **Works at phone width.**
- **English and Spanish** interface; rows stay in the language they were written in.
- **«Does not add up»:** a card in progress with no rows, a card whose rows are all closed, or a
  decision running for more than a day is flagged on top.
- The title is in colour. Click it to rotate the style (arc, stripes, plain).

<p align="center">
  <img src="docs/screenshot-pending-dark.png" alt="The pending view in dark mode: decisions with recommendations and actions" width="70%">
  <img src="docs/screenshot-phone.png" alt="The pending view at phone width" width="26%">
</p>

## Using it with agents

Tell your agents, in their instructions:

```text
When you need a human decision, do not ask in the chat. Run:
  panoptic-board add --kind decision --id <ID> --group <CARD> --question "<one question>" --recommendation "<what you would do and why>"
When the human answers «<ID>, go», run `panoptic-board go <ID>`, do the work,
and close it with `panoptic-board close <ID> --text "<what happened>" --evidence <commit:…|pr:…|run:…>`.
End every turn with the output of `panoptic-board line`.
```

The board line is measured from the file, never remembered. That one habit is what keeps the board
honest.

## Data format

`board.json` is plain JSON with five lists: `decisions`, `actions`, `inbox`, `docs` and `cards`, plus
`title`, `version` and `stamp`. See the bundled sample:
[`src/panoptic_board/sample-board.json`](src/panoptic_board/sample-board.json).

## Scope of v0.1

In: the page template, the generator, the CLI and a fictitious sample. Not yet: hooks for specific
agent runtimes, a chat history view and agent health views. See the [changelog](CHANGELOG.md).

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Author

Made by **Moisés Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)), who needed it to keep
track of many agents at once. Also by the same author: [design&ship](https://github.com/moisesjurad0/design-and-ship).

## License

[MIT](LICENSE). Keep the copyright notice; everything else is yours to use.
