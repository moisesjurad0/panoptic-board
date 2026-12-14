"""The file that keeps a server's port and secret: made once, owner-only, never printed to a log."""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

PORT_RANGE = (20000, 60000)


@dataclass(frozen=True)
class Settings:
    port: int
    secret: str


def _valid(raw) -> bool:
    return (isinstance(raw, dict) and isinstance(raw.get("port"), int) and not isinstance(raw["port"], bool)
            and PORT_RANGE[0] <= raw["port"] < PORT_RANGE[1] and isinstance(raw.get("secret"), str)
            and len(raw["secret"]) >= 32 and all(c.isalnum() or c in "-_" for c in raw["secret"]))


def load_or_create(path) -> Settings:
    """The port and the secret, made once and kept in an owner-only file, so the address stays the same between runs.

    On Windows the 0600 mode protects nothing: the ACL of the user profile folder does."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = None
    if _valid(raw):
        return Settings(raw["port"], raw["secret"])
    made = Settings(PORT_RANGE[0] + secrets.randbelow(PORT_RANGE[1] - PORT_RANGE[0]), secrets.token_urlsafe(32))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"port": made.port, "secret": made.secret}) + "\n")
    os.chmod(path, 0o600)
    return made
