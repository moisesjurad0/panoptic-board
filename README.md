<div align="center">

<img src="docs/logo.svg" width="96" alt="panoptic-board logo: a lighthouse inside a ring of cells">

# panoptic-board

**One page for the person who runs many AI agents.**
What is waiting for *you*, what is waiting for someone else, and what is running while you look away.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)

English | [Español](README.es.md)

<a href="docs/screenshot-board.png"><img src="docs/screenshot-board.png" alt="The kanban of the sample data: four counters, a «does not add up» warning and four columns of cards, with typed blockers and icon filters" width="100%"></a>

<sub>Every screenshot here is the bundled sample: a made-up weather app. Click one to see it full size.</sub>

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

Needs Python 3.11 or newer.

```bash
pip install git+https://github.com/moisesjurad0/panoptic-board   # or: pipx install git+https://github.com/moisesjurad0/panoptic-board
panoptic-board init --sample      # a fictitious team, so you can see every state
panoptic-board build              # writes board.html next to board.json
panoptic-board line               # 2 decisions open, 5 running, 3 actions for you, 4 unread
```

Open `board.html` in a browser (double-click it, or `open board.html` on macOS and `xdg-open board.html` on Linux). Start your own board with `panoptic-board init --title "My team"`.

## Why not just...

| Instead of | It is good for | What panoptic-board adds |
|---|---|---|
| The chat itself | Talking | A question stops scrolling away: it stays a row with an owner, a recommendation and an age |
| A `TODO.md` or a note | One person with a few items | A write that is checked (one row changed, version bumped) and a rule that a decision cannot close without evidence |
| An issue tracker or project board | Work a team plans and reviews | A single question to *you*, with the agent's recommendation, answered in place and handed back to the agent. If your agents already work through issues and pull requests, this does not replace them |

## FAQ

**Does it run my agents, or approve anything for them?**
No. The page and the local server only record what you answered. The server's one write is a line in the answers tray; an agent reads it and decides what it means.

**Does it force my agents to follow the rules?**
Not by itself. The rules (a decision closes only with evidence, one row changes per write) are enforced by the CLI. An agent that edits `board.json` directly skips the "nothing else moved" check, though loading the file still rejects an invalid board. Point your agents at the CLI ([Using it with agents](#using-it-with-agents)).

**Is it really zero dependencies?**
The board itself is: `init`, `add`, `go`, `close`, `build`, `line` and the plain `serve` ran on the standard library alone in a clean test. But `pip install` also installs `fastapi`, `uvicorn`, `sqlalchemy` and `mcp`, which the live server, the SQLite read model and the MCP tools need ([ADR 0006](docs/adr/0006-standard-library-core-dependencies-for-live-features.md)).

**Does it send my data anywhere?**
The generated page loads nothing from the network and keeps its usage counters in your browser. The server listens on `127.0.0.1`; `--remote` adds one listener on your Tailscale address only.

**Is it multi-user?**
No. There are no accounts: access is a secret path on a local listener. It is made for one person who runs many agents.

**When should I not use it?**
If you run one agent and a handful of tasks, a plain file is enough. It also has nothing for agents you do not control, and no hooks for a specific agent runtime.

## Documentation

- [docs/design.md](docs/design.md): goals, requirements, architecture, data model, failure modes, tests
- [docs/adr/](docs/adr/): why it is built this way (0001 to 0008)
- [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md) · [CHANGELOG](CHANGELOG.md)

## A tour of the page

Nine views, one file. Every one of them is drawn from the same `board.json`.

### Kanban: what each card is really waiting for

<a href="docs/screenshot-board-dark.png"><img src="docs/screenshot-board-dark.png" alt="The kanban in dark mode: WIP cards split into «waiting on you» and «under way», stopped cards tinted by what holds them" width="100%"></a>

- **Four columns:** To-do, WIP, Stopped, Done. A card folds to two lines; click the arrow (or the column
  title) to unfold it and see its rows.
- **WIP is split in two:** 🙋 *waiting on you* (it has an open decision or action) and ▶️ *under way*.
  A card that waits for **you** never hides in «Stopped».
- **A stopped card says what holds it:** 👤 someone else, 🧰 a tool or quota, 🛠️ pending development,
  🔗 another card, ❓ nobody said, 🔴 deferred. Each has its tint and its icon filter above the column.
- **Drag a card** to another column, or move it from its drawer. The move becomes a line
  (`ORBIT-API, status blocked`) in the reply bar; nothing is written until an agent runs it.
- ★ is the card's score: what waits on you weighs most. Sort by it, or by the latest change.

### Pending: answer in the row, send it from the row

<a href="docs/screenshot-pending.png"><img src="docs/screenshot-pending.png" alt="The pending view: two decisions with recommendations and three actions, each with its answer buttons, and the list of rows in progress" width="100%"></a>

- Each row has its own answer: **Your reco / Other / Skip** for a decision, **Done / Comment / Skip**
  for an action, plus a free text. A question typed there is a question, not a «go».
- **In progress** shows only what really moves: a live agent on it, or activity in the last two hours.
  The rest folds under what it is: *waiting on third parties*, *not started*, *quiet*.
- The **reply bar** collects every drafted answer as `ID, answer` lines: copy them into your chat, or
  send them (below).

### Send without leaving the page

```bash
panoptic-board serve          # prints http://127.0.0.1:<port>/<secret>/
```

Opened through `serve`, every row gets a **Send** button and the bar gets **Send all**. A sent row shows
*Sending… → Sent → Received* and then slides into «In progress». The page also redraws by itself when
the board file changes, in place: no reload, no flicker, and never while you are typing.

The server is deliberately dull. It listens on `127.0.0.1` only, under a secret path kept in an
owner-only file. It **runs nothing and approves nothing**: its one write is a line in
`board.answers.jsonl`, the tray. Your agent (or a hook) reads the tray and decides what each line means:

```bash
panoptic-board tray list                      # msg_id <TAB> ID, answer
panoptic-board tray deliver --all --by builder   # marks them read: the page shows «Received»
```

Without `serve` the page is the same static file, and the buttons copy the line instead.

### Inbox, outbox and bookmarks

<a href="docs/screenshot-inbox.png"><img src="docs/screenshot-inbox.png" alt="The inbox: unread messages with an «Important» bookmark and a «Go to the message» button, and the outbox with a drafted email to copy" width="100%"></a>

- **Inbox:** what the agents left for you. ⭐ bookmarks the ones that matter; «Go to the message» opens
  the chat at that exact message.
- **Outbox:** messages only you can send (an email to a vendor, a note to a channel). The agent drafts,
  you copy it out and say *I sent it*, *I changed it* or *Drop it*.

### Agents: only who is alive

<a href="docs/screenshot-agents.png"><img src="docs/screenshot-agents.png" alt="The agents view: three tiles (working, waiting, idle), agents grouped by the row they work on, each with a ring that shows its step" width="100%"></a>

Working, waiting for something they launched, or idle with their context. Closed and failed agents fold
away. Each agent reports **where it is on the steps it was given** (`2/5`), never a percentage, and is
grouped under the row it works on. A timeline shows today.

### Progress, briefs, chats, library, health

<p align="center">
  <a href="docs/screenshot-progress.png"><img src="docs/screenshot-progress.png" alt="Progress by front: numbered stages with who holds each one" width="49%"></a>
  <a href="docs/screenshot-briefs.png"><img src="docs/screenshot-briefs.png" alt="Open briefs: urgency, problem, recommendation and options" width="49%"></a>
  <a href="docs/screenshot-chats.png"><img src="docs/screenshot-chats.png" alt="Chats by day with bookmarks" width="49%"></a>
  <a href="docs/screenshot-health.png"><img src="docs/screenshot-health.png" alt="Health: findings by severity, each with the command that shows it" width="49%"></a>
</p>

- **Progress:** a front is a piece of work told as numbered stages; each stage is done, to do, 🙋 yours
  or 👤 a third party's.
- **Briefs:** the long form of a decision. A brief without a problem or without a recommendation is
  refused.
- **Chats:** what was said, by day, with bookmarks, so yesterday's «go» is one click away.
- **Library:** what the agents wrote for you to read, grouped by card.
- **Health:** what your checkers already found (new first, known folded), the command that shows each
  finding, and an inventory of the hooks and scheduled jobs around the board. The page runs no check.

### Usage: which parts of the board you actually use

<a href="docs/screenshot-usage.png"><img src="docs/screenshot-usage.png" alt="The usage panel: time per tab, a weekday by hour heatmap, the most used controls and a click heat overlay on the page" width="100%"></a>

The **Usage** button counts clicks per control, time per tab, a weekday × hour heatmap and where on the
page you click. It keeps **names of controls, seconds and positions, never a text**, and it lives in
your browser's `localStorage`: nothing is sent anywhere. Add `?demo` to the address to preview it with
synthetic numbers.

### And the small things

- **One self-contained HTML file.** No network, no build step. Open it, mail it, put it on any static
  host. `serve` is optional.
- **Follows your system theme**, light or dark. There is no toggle on purpose.
- **Works at phone width**; on a wide screen the tabs that do not fit move into «More».
- **English and Spanish** interface; rows stay in the language they were written in.
- **Search** filters cards, rows, messages and documents on every view.
- **No flash on load:** the tab bar and the title style are settled before the first paint.
- **«Does not add up»:** a card in progress with no rows, a card whose rows are all closed, or a
  decision running for more than a day is flagged on top.
- The title is in colour. Click it to rotate the style (arc, stripes, plain).

<p align="center">
  <a href="docs/screenshot-pending-dark.png"><img src="docs/screenshot-pending-dark.png" alt="The pending view in dark mode" width="70%"></a>
  <a href="docs/screenshot-phone.png"><img src="docs/screenshot-phone.png" alt="The kanban at phone width" width="26%"></a>
</p>

## Commands

| Command | What it does |
|---|---|
| `add --kind decision --id API-INDEX --group API --question "…" --recommendation "…"` | A question for you, with the agent's recommendation |
| `add --kind action --id STORE-KEY --group MOBILE --question "…"` | Something only you can do |
| `go API-INDEX` | You said «go»: the decision is running, not closed |
| `note API-INDEX --text "…" [--evidence run:1187]` | Append progress to a row |
| `close API-INDEX --text "…" --evidence pr:42` | Close with evidence (`commit:`, `pr:`, `run:`, `issue:` or a link) |
| `card set API --status wip [--title "…"] [--note "…"] [--icon 🛰️] [--priority high]` | Cards group rows by topic: `todo`, `wip`, `waiting`, `blocked`, `deferred`, `done`, `dropped` |
| `card set API --status blocked --blocked-by person --blocker "the vendor"` | Say what holds a stopped card: `person`, `tool`, `dev` or `card` |
| `inbox read ID` · `inbox star ID` · `docs read ID` | Mark as read, or bookmark a message |
| `outbox add ID --to "…" --text "…"` · `outbox set ID --status sent` | A message only you can send: `draft`, `scheduled`, `sent`, `dropped` |
| `progress add ID --title "…"` · `progress stage ID --text "…" --status todo` · `progress stage ID --n 2 --status done` | Fronts and their stages: `todo`, `done`, `yours`, `third` |
| `brief add ID --title "…" --urgency high --problem "…" --recommendation "…" [--option "…"]` · `brief close ID --text "…"` | The long form of a decision |
| `agent set ID --title "…" --state working --row API-INDEX --steps-done 2 --steps-total 5 --last-step "…"` · `agent drop ID` | What an agent reports about itself |
| `health set ID --severity high --title "…" [--command "…"] [--known]` · `health clear ID` | A finding of one of your checkers |
| `chat add --who you --text "…"` · `chat star C-3` | Keep what was said |
| `tray list` · `tray deliver --all` | The answers the page sent |
| `line` | Print the board line: `2 decisions open, 5 running, 3 actions for you, 4 unread` (the bundled sample) |
| `build [--out site/index.html]` | Render the page |
| `serve [--port N]` | Serve the page on 127.0.0.1 so its «Send» buttons work |
| `serve --profile NAME [--repo DIR] [--settings FILE] [--remote [auto\|IP] [--remote-readonly]] [--print-link]` | The live server over the read model (`/api/v1`), with its own port and secret; see below |
| `index --feeds DIR [--db FILE] [--rebuild] [--timing] [--incremental]` | Build or update the read model (SQLite, full-text search) from a folder of `feed-N.md` conversation files |
| `mcp --feeds DIR [--db FILE] [--selftest]` | Serve read-only tools over stdio so an agent can search the chats and list pending rows |
| `doctor --feeds DIR [--projections] [--integrity]` | What each projection last did; SQLite's own check plus the text index against the messages |

Global options: `--board PATH` (default `./board.json`) and `--git`, which commits the board file
**and only it** after each write. Git is off by default.

### One write path

Every write takes a lock, applies one change, bumps the version, **proves that nothing else moved**
and replaces the file atomically. If a rule fails, the file is left byte-for-byte untouched and the
command exits with code `2` and a message that says why. Point your agents at the CLI instead of
letting them edit the JSON, and the board stays trustworthy.

Add `board.json.lock`, `board.answers.jsonl` and `board.server.json` to your `.gitignore`.

### The read model and the MCP tools

`index` projects a folder of `feed-N.md` files (a small header between `---` rules, then the text) into a SQLite file
kept **outside** your repository (`%LOCALAPPDATA%\panoptic-board` on Windows, `~/.local/share/panoptic-board` elsewhere,
or `PANOPTIC_BOARD_DATA`). It is a projection: delete it and `index --rebuild` makes it again. Only one indexer
writes at a time; a second one says so and leaves. `mcp` serves eight read-only tools over a read-only connection
(`search_messages`, `get_message`, `get_thread`, `get_day`, `list_pending`, `get_row`, `list_cards`, `chat_status`);
answers are capped in rows and bytes and say how to continue. Register it with, for example,
`claude mcp add panoptic-chats -- python -m panoptic_board mcp --feeds <folder>`.
A private setup can plug its own data in with a profile package registered under the `panoptic_board.profiles` entry-point group.

### The live server (`serve --profile`)

`serve --profile NAME` answers `/<secret>/api/v1/…` from the read model: `board` (the model of the page, with an `ETag`, gzip and
`304`; one computation however many ask; the last good answer marked `stale` if a computation fails), `chats/index`,
`chats/days/{day}`, `chats/search`, `messages/{id}`, `health`, and `answers` (the only write: the tray, JSON up to 16 KB).
Its port and secret live in `--settings` (default `<data dir>/<profile>-server.json`), apart from any other server's.
It binds `127.0.0.1` and refuses a foreign `Host` or `Origin`, a missing or wrong secret (404), and a post that is not JSON.
`--remote` adds one listener on this machine's Tailscale address (`100.64.0.0/10`), so the board can be used, answers included,
from a phone: it answers only tailnet peers (never `0.0.0.0`, never the home LAN) and its writes go through the very gate the local
ones do: the secret path, the `Host` of that listener (its Tailscale address or its MagicDNS name), no `Origin` or exactly that
`Host`, JSON up to 16 KB, no cross-site fetch. Starting the editor on this machine (`/api/v1/abrir`) stays local. Add
`--remote-readonly` and that listener only reads and hides the answers tray. A browser may read an answer only from the exact origin the server is reached on
(`http://127.0.0.1:<port>`); `file://` and `null` are answered but get no CORS headers. A post is taken only without an `Origin`
(a script) or from exactly that origin. A browser request another site makes (`Sec-Fetch-Site: cross-site` or `same-site`) is refused
unless it is a GET or HEAD navigation (so VS Code's Simple Browser can still frame the page) or asks for `/vendor/`: a `<script src>`
on another page cannot pull the chats out. A trailing slash is a plain 404, never a redirect.
Nothing a request carries is ever used to build a file path. The access log is off because the request line holds the secret;
on Windows the ACL of your profile folder, not the file mode, protects the settings file.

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

`board.json` is plain JSON: `title`, `version`, `stamp` and one list per section. The loop lives in
`decisions`, `actions` and `cards`; around it, `inbox`, `outbox`, `docs`, `progress`, `briefs`,
`agents`, `health`, `inventory` and `chats`. Every list is optional: a board from v0.1 opens as it is.
See the bundled sample: [`src/panoptic_board/sample-board.json`](src/panoptic_board/sample-board.json).

## Scope

In: the page with its nine views, the generator, the CLI, the local send server and a fictitious
sample. Not in: hooks for a specific agent runtime. The board only stores what your agents and
checkers write through the CLI; how they call it (a hook, a cron job, a line in their instructions) is
yours to wire. See the [changelog](CHANGELOG.md).

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Author

Made by **Moisés Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)), who needed it to keep
track of many agents at once. Also by the same author: [design&ship](https://github.com/moisesjurad0/design-and-ship).

## License

[MIT](LICENSE). Keep the copyright notice; everything else is yours to use.
