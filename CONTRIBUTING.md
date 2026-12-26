# Contributing

Thanks for helping. The most valuable contribution is a **real use**: a lesson from running the board with your own agents, written up as an issue.

## Ways to contribute

- **Bug reports**: a command that writes the wrong thing, a page that renders badly, a rule that lets something slip.
- **Rules** for the loop. Say which real failure motivated it, and how you would know it was violated.
- **Translations** of the interface (the `T` dictionary in `template.html`) or the README.
- **Small features** that keep the page a single self-contained file. Open an issue first for anything larger.

## Ground rules

1. **The board core stays on the standard library.** The model, the write path, `build` and the CLI writes import nothing outside it. Packages are for the live server, the SQLite read model and the MCP tools, and only there (see [ADR 0006](docs/adr/0006-standard-library-core-dependencies-for-live-features.md)).
2. **One page, no network.** The generated HTML must not load anything from the internet.
3. **One write path.** Every change to the board file goes through `store.mutate`, so the "nothing else moved" check keeps working ([ADR 0002](docs/adr/0002-one-write-path.md)).
4. **Sanitize examples.** No company names, internal hostnames, emails, ids, tokens or names of colleagues in issues, tests or sample data.
5. English is the primary language of the code and docs.
6. **The look reads tokens.** A colour in a component is `var(--…)`, never a hex value; a new label is a `.chip` with a `data-tone`, a new button is a `.btn` with a kind, and every text tone reaches 4.5:1 on its fill in both schemes ([ADR 0009](docs/adr/0009-shared-design-base-one-chip-three-buttons.md)).

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

Tests come first: write the failing test, watch it fail, then make it pass. Test through the public interface (`cli.main`, `store`, `model`, `build.render`).

To see the page while you work:

```bash
panoptic-board --board /tmp/board.json init --sample
panoptic-board --board /tmp/board.json build
```

Then open `/tmp/board.html` in a browser.

## Pull requests

- Use [conventional commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- One focused change per PR. Update `CHANGELOG.md` under `[Unreleased]`.
- Fill in the PR template.

By contributing you agree your contribution is licensed under the [MIT License](LICENSE) and that you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
