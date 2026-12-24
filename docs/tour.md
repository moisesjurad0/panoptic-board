# A tour of the page

Nine views, one file. Every one of them is drawn from the same `board.json`.

## Kanban: what each card is really waiting for

<a href="screenshot-board-dark.png"><img src="screenshot-board-dark.png" alt="The kanban in dark mode: WIP cards split into «waiting on you» and «under way», stopped cards tinted by what holds them" width="100%"></a>

- **Four columns:** To-do, WIP, Stopped, Done. A card folds to two lines; click the arrow (or the column
  title) to unfold it and see its rows.
- **WIP is split in two:** 🙋 *waiting on you* (it has an open decision or action) and ▶️ *under way*.
  A card that waits for **you** never hides in «Stopped».
- **A stopped card says what holds it:** 👤 someone else, 🧰 a tool or quota, 🛠️ pending development,
  🔗 another card, ❓ nobody said, 🔴 deferred. Each has its tint and its icon filter above the column.
- **Drag a card** to another column, or move it from its drawer. The move becomes a line
  (`ORBIT-API, status blocked`) in the reply bar; nothing is written until an agent runs it.
- ★ is the card's score: what waits on you weighs most. Sort by it, or by the latest change.

## Pending: answer in the row, send it from the row

<a href="screenshot-pending.png"><img src="screenshot-pending.png" alt="The pending view: two decisions with recommendations and three actions, each with its answer buttons, and the list of rows in progress" width="100%"></a>

- Each row has its own answer: **Your reco / Other / Skip** for a decision, **Done / Comment / Skip**
  for an action, plus a free text. A question typed there is a question, not a «go».
- **In progress** shows only what really moves: a live agent on it, or activity in the last two hours.
  The rest folds under what it is: *waiting on third parties*, *not started*, *quiet*.
- The **reply bar** collects every drafted answer as `ID, answer` lines: copy them into your chat, or
  send them (below).

## Send without leaving the page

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

## Inbox, outbox and bookmarks

<a href="screenshot-inbox.png"><img src="screenshot-inbox.png" alt="The inbox: unread messages with an «Important» bookmark and a «Go to the message» button, and the outbox with a drafted email to copy" width="100%"></a>

- **Inbox:** what the agents left for you. ⭐ bookmarks the ones that matter; «Go to the message» opens
  the chat at that exact message.
- **Outbox:** messages only you can send (an email to a vendor, a note to a channel). The agent drafts,
  you copy it out and say *I sent it*, *I changed it* or *Drop it*.

## Agents: only who is alive

<a href="screenshot-agents.png"><img src="screenshot-agents.png" alt="The agents view: three tiles (working, waiting, idle), agents grouped by the row they work on, each with a ring that shows its step" width="100%"></a>

Working, waiting for something they launched, or idle with their context. Closed and failed agents fold
away. Each agent reports **where it is on the steps it was given** (`2/5`), never a percentage, and is
grouped under the row it works on. A timeline shows today.

## Progress, briefs, chats, library, health

<p align="center">
  <a href="screenshot-progress.png"><img src="screenshot-progress.png" alt="Progress by front: numbered stages with who holds each one" width="49%"></a>
  <a href="screenshot-briefs.png"><img src="screenshot-briefs.png" alt="Open briefs: urgency, problem, recommendation and options" width="49%"></a>
  <a href="screenshot-chats.png"><img src="screenshot-chats.png" alt="Chats by day with bookmarks" width="49%"></a>
  <a href="screenshot-health.png"><img src="screenshot-health.png" alt="Health: findings by severity, each with the command that shows it" width="49%"></a>
</p>

- **Progress:** a front is a piece of work told as numbered stages; each stage is done, to do, 🙋 yours
  or 👤 a third party's.
- **Briefs:** the long form of a decision. A brief without a problem or without a recommendation is
  refused.
- **Chats:** what was said, by day, with bookmarks, so yesterday's «go» is one click away.
- **Library:** what the agents wrote for you to read, grouped by card.
- **Health:** what your checkers already found (new first, known folded), the command that shows each
  finding, and an inventory of the hooks and scheduled jobs around the board. The page runs no check.

## Usage: which parts of the board you actually use

<a href="screenshot-usage.png"><img src="screenshot-usage.png" alt="The usage panel: time per tab, a weekday by hour heatmap, the most used controls and a click heat overlay on the page" width="100%"></a>

The **Usage** button counts clicks per control, time per tab, a weekday × hour heatmap and where on the
page you click. It keeps **names of controls, seconds and positions, never a text**, and it lives in
your browser's `localStorage`: nothing is sent anywhere. Add `?demo` to the address to preview it with
synthetic numbers.

## And the small things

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
  <a href="screenshot-pending-dark.png"><img src="screenshot-pending-dark.png" alt="The pending view in dark mode" width="70%"></a>
  <a href="screenshot-phone.png"><img src="screenshot-phone.png" alt="The kanban at phone width" width="26%"></a>
</p>
