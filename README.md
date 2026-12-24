<div align="center">

<img src="docs/logo.svg" width="96" alt="panoptic-board mark: a lighthouse inside a ring of cells">

# panoptic-board

**One page for the person who runs many AI agents.**
What is waiting for *you*, what is waiting for someone else, and what is running while you look away.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Tests](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml/badge.svg)](https://github.com/moisesjurad0/panoptic-board/actions/workflows/test.yml)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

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

- [docs/design/overview.md](docs/design/overview.md): goals, requirements, architecture, data model, failure modes, tests
- [docs/adr/](docs/adr/): why it is built this way (0001 to 0008)
- [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md) · [CHANGELOG](CHANGELOG.md)
- [docs/tour.md](docs/tour.md): a tour of the nine views, with screenshots
- [docs/reference.md](docs/reference.md): commands, the one write path, the read model and the live server, data format, scope

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## About the author

**Moises Jurado** ([@moisesjurad0](https://github.com/moisesjurad0)) made it to keep track of many agents at once.

[![LinkedIn](https://img.shields.io/badge/LinkedIn-moisesjurad0-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/moisesjurad0/)
[![Credly](https://img.shields.io/badge/Credly-certifications-FF6B00?logo=credly&logoColor=white)](https://www.credly.com/users/moisesjurad0)
[![GitHub](https://img.shields.io/badge/GitHub-moisesjurad0-181717?logo=github&logoColor=white)](https://github.com/moisesjurad0)

**Also by the same author:** [design-and-ship](https://github.com/moisesjurad0/design-and-ship) · [cv](https://github.com/moisesjurad0/cv) · [portfolio](https://github.com/moisesjurad0/moisesjurad0.github.io)

## License

[MIT](LICENSE) © Moises Jurado. Keep the copyright notice; everything else is yours to use.
