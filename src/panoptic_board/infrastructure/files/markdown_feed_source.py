"""A folder of `feed-<N>.md` files: a small YAML-like header between `---` rules, then the text of the message.

The header is read with a tiny parser, not YAML: one `key: value` per line, a value either between single quotes
(`''` stands for a quote) or plain, `true`/`false` becoming booleans. That is the whole format the feeds use, and a
parser this small cannot be talked into building objects out of a message.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from ...application.ports import SourceEntry
from ...domain.conversation.message import InvalidMessage, Message

_NAME = re.compile(r"^feed-(\d+)\.md$")
_LINE = re.compile(r"^([A-Za-z_]\w*):[ \t]*(.*?)[ \t]*$")
_OPTIONAL = {"author": "author", "author_source": "author_source", "type": "type", "source": "source",
             "session_id": "session_id", "project": "project", "cwd": "cwd", "card": "card", "link": "link",
             "duplicado_de": "duplicate_of"}


def _value(raw: str):
    if len(raw) >= 2 and raw[0] == "'" and raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    if raw in ("true", "false"):
        return raw == "true"
    return raw


def parse_front_matter(text: str) -> tuple[dict, str] | None:
    """({key: value}, body) or None when the text has no complete header."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None
    text = text.replace("\r\n", "\n") if text.startswith("---\r\n") else text
    end = text.find("\n---\n", 3)
    if end < 0:
        return None
    header = {}
    for line in text[4:end].split("\n"):
        match = _LINE.match(line)
        if match:
            header[match.group(1)] = _value(match.group(2))
    return header, text[end + 5:].strip("\n")


class MarkdownFeedSource:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _path(self, seq: int) -> Path:
        return self.folder / f"feed-{int(seq)}.md"

    def list_seqs(self) -> list[int]:
        with os.scandir(self.folder) as it:
            return sorted(int(m.group(1)) for e in it if (m := _NAME.match(e.name)))

    def stat(self, seq: int) -> tuple[int, int] | None:
        try:
            st = self._path(seq).stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def read(self, seq: int) -> SourceEntry | None:
        path = self._path(seq)
        try:
            st = path.stat()
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        parsed = parse_front_matter(text)
        if parsed is None:
            return None
        header, body = parsed
        if header.get("id") != f"feed-{seq}" or not header.get("timestamp"):
            return None
        fields = {dest: str(header.get(key, "")) for key, dest in _OPTIONAL.items()}
        try:
            message = Message.create(id=header["id"], ts=str(header["timestamp"]), body=body, meta=header, **fields)
        except InvalidMessage:
            return None
        return SourceEntry(message, st.st_mtime_ns, st.st_size)

    def session_titles(self) -> dict[str, str]:
        return {}
