## What and why

<!-- One or two sentences. If it changes a rule of the loop, which real failure motivated it? -->

## Type

- [ ] Bug fix
- [ ] Rule of the loop
- [ ] Page / interface
- [ ] Docs / translation
- [ ] CI / tooling

## Checklist

- [ ] A failing test came first and now passes (`python -m pytest -q`)
- [ ] No new dependency in the board core; the page still loads nothing from the network
- [ ] Sanitized: no company, host, email, id, secret or colleague name in code, tests or examples
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] Conventional commit messages
