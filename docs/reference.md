# Reference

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

## Data format

`board.json` is plain JSON: `title`, `version`, `stamp` and one list per section. The loop lives in
`decisions`, `actions` and `cards`; around it, `inbox`, `outbox`, `docs`, `progress`, `briefs`,
`agents`, `health`, `inventory` and `chats`. Every list is optional: a board from v0.1 opens as it is.
See the bundled sample: [`src/panoptic_board/sample-board.json`](../src/panoptic_board/sample-board.json).

## Scope

In: the page with its nine views, the generator, the CLI, the local send server and a fictitious
sample. Not in: hooks for a specific agent runtime. The board only stores what your agents and
checkers write through the CLI; how they call it (a hook, a cron job, a line in their instructions) is
yours to wire. See the [changelog](../CHANGELOG.md).
