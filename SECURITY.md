# Security Policy

## Scope

panoptic-board is a local command line tool and a static HTML page. It makes no network calls, runs no server and has no runtime dependencies. Reports are still welcome, for example:

- Board data that can break out of the page's data block or inject markup or script into the page.
- A write that changes rows other than the one requested, or leaves the board file half-written.
- The `--git` option committing anything other than the board file.

## Reporting a vulnerability

Please **do not open a public issue** for sensitive reports. Use GitHub's private vulnerability reporting: the **Security** tab of this repository, then **Report a vulnerability**.

You can expect an acknowledgement within 7 days.

## Supported versions

Only the latest released version receives fixes.
