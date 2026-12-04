# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-04

### Added
- Board model with the rules of the loop: decisions move `open → running` on «go» and close only with evidence; actions close on the human's word.
- Cards in four columns (to do, in progress, stopped, done) and a «does not add up» check.
- `panoptic-board` CLI: `init`, `add`, `note`, `go`, `close`, `card set`, `inbox read`, `docs read`, `line`, `build`.
- Single write path: lock, one change, version bump, "nothing else moved" check, atomic replace; opt-in `--git` that commits only the board file.
- Single-file HTML page: system light/dark theme, phone layout, English and Spanish interface, colour title, lighthouse icon.
- Fictitious sample board, tests, English and Spanish READMEs, community files and CI.

[Unreleased]: https://github.com/moisesjurad0/panoptic-board/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/moisesjurad0/panoptic-board/releases/tag/v0.1.0
