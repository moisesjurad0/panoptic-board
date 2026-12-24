# Security Policy

## Scope

panoptic-board is a local command line tool that generates a static HTML page. The generated page loads nothing from the network. The optional `serve` command listens on `127.0.0.1` (`--remote` adds one listener on your Tailscale address), and the live server, the read model and the MCP tools use four packages (`fastapi`, `uvicorn`, `sqlalchemy`, `mcp`). Reports are still welcome, for example:

- Board data that can break out of the page's data block or inject markup or script into the page.
- A write that changes rows other than the one requested, or leaves the board file half-written.
- The `--git` option committing anything other than the board file.

## Reporting a vulnerability

Please **do not open a public issue** for sensitive reports. Use GitHub's private vulnerability reporting: the **Security** tab of this repository, then **Report a vulnerability**.

You can expect an acknowledgement within 7 days.

## Supported versions

Only the latest released version receives fixes.
