"""Helpers shared by the sqlite tests: feeds written to a temp folder with a controllable clock."""
import os

from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource

T0 = 1_800_000_000.0     # a fixed "now" (seconds) for the indexer's clock; file mtimes are set relative to it


def feed_text(seq, *, ts="2026-12-12T05:22:23.868000-05:00", body="hola", session="s1", type="nota", author="Opus",
              source="conversacion", dup=""):
    extra = f"duplicado_de: '{dup}'\n" if dup else ""
    return (f"---\nid: 'feed-{seq}'\ntimestamp: '{ts}'\nsource: '{source}'\nauthor: '{author}'\ntype: '{type}'\n"
            f"card: ''\nlink: ''\nleido: false\nhas_seconds: true\nauthor_source: 'unverified'\nsession_id: '{session}'\n"
            f"{extra}---\n\n{body}")


class Feeds:
    def __init__(self, folder):
        self.folder = folder
        self.source = MarkdownFeedSource(folder)

    def write(self, seq, age=3600.0, **kw):
        """Writes feed-<seq>.md and dates it `age` seconds before T0."""
        path = self.folder / f"feed-{seq}.md"
        path.write_text(feed_text(seq, **kw), encoding="utf-8")
        stamp = T0 - age
        os.utime(path, (stamp, stamp))
        return path

    def raw(self, seq, text, age=3600.0):
        path = self.folder / f"feed-{seq}.md"
        path.write_text(text, encoding="utf-8")
        os.utime(path, (T0 - age, T0 - age))
