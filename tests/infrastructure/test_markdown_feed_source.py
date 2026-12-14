"""A folder of feed-N.md files with a YAML-like header: the five key combinations, mixed quotes and two time formats
measured in the real feeds are reproduced here with generic text (the real samples live in the private profile)."""
import os

import pytest

from panoptic_board.application.ports import SourceEntry
from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource, parse_front_matter

BASE = ["id", "timestamp", "source", "author", "type", "card", "link", "leido", "has_seconds"]


def feed(seq, *, ts="2026-12-12T05:22:23.868000-05:00", quote="'", extra=None, body="hola mundo", keys=None):
    q = lambda v: f"{quote}{v}{quote}"
    lines = [f"id: {q(f'feed-{seq}')}", f"timestamp: '{ts}'", f"source: {q('conversacion')}", f"author: {q('Opus')}",
             f"type: {q('nota')}", "card: ''", "link: ''", "leido: false", "has_seconds: true"]
    lines += [f"{k}: {v}" for k, v in (extra or {}).items()]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + body


COMBOS = {
    "full": {"author_source": "'process:assistant'", "session_id": "'sess-1'", "project": "'p'", "cwd": "'C:/x'"},
    "author_source": {"author_source": "'unverified'"},
    "duplicate": {"author_source": "'unverified'", "duplicado_de": "'feed-1'"},
    "base": {},
    "base_duplicate": {"duplicado_de": "'feed-1'"},
}


@pytest.fixture
def folder(tmp_path):
    for i, extra in enumerate(COMBOS.values(), start=1):
        (tmp_path / f"feed-{i}.md").write_text(feed(i, extra=extra), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("name,extra", COMBOS.items())
def test_each_key_combination_yields_a_complete_message(tmp_path, name, extra):
    (tmp_path / "feed-7.md").write_text(feed(7, extra=extra, body="cuerpo"), encoding="utf-8")
    entry = MarkdownFeedSource(tmp_path).read(7)
    assert isinstance(entry, SourceEntry)
    m = entry.message
    assert (m.id, m.seq, m.day, m.body, m.source, m.author, m.type) == ("feed-7", 7, "2026-12-12", "cuerpo", "conversacion", "Opus", "nota")
    assert m.meta["id"] == "feed-7" and m.meta["leido"] is False and m.meta["has_seconds"] is True
    assert set(m.meta) == set(BASE) | set(extra)
    assert m.session_id == extra.get("session_id", "").strip("'")
    assert m.duplicate_of == extra.get("duplicado_de", "").strip("'")


def test_quotes_are_optional_and_mixed(tmp_path):
    (tmp_path / "feed-0.md").write_text(feed(0, quote=""), encoding="utf-8")        # the oldest feeds carry no quotes
    (tmp_path / "feed-1.md").write_text(feed(1, quote="'"), encoding="utf-8")
    src = MarkdownFeedSource(tmp_path)
    assert src.read(0).message.id == "feed-0" and src.read(1).message.id == "feed-1"
    assert src.read(0).message.author == src.read(1).message.author == "Opus"


def test_both_time_formats(tmp_path):
    (tmp_path / "feed-1.md").write_text(feed(1, ts="2026-07-15T11:01:00-05:00"), encoding="utf-8")
    (tmp_path / "feed-2.md").write_text(feed(2, ts="2026-12-12T05:22:23.868000-05:00"), encoding="utf-8")
    src = MarkdownFeedSource(tmp_path)
    assert src.read(1).message.ts == "2026-07-15T11:01:00.000000-05:00"
    assert src.read(2).message.ts == "2026-12-12T05:22:23.868000-05:00"
    assert src.read(1).message.meta["timestamp"] == "2026-07-15T11:01:00-05:00"      # the header is kept as written


def test_an_escaped_quote_inside_a_quoted_value(tmp_path):
    (tmp_path / "feed-1.md").write_text(feed(1, extra={"author_source": "'it''s'"}), encoding="utf-8")
    assert MarkdownFeedSource(tmp_path).read(1).message.author_source == "it's"


def test_the_body_keeps_everything_after_the_header_even_a_horizontal_rule(tmp_path):
    body = "uno\n\n---\n\ndos\n---\ntres\n"
    (tmp_path / "feed-1.md").write_text(feed(1, body=body), encoding="utf-8")
    assert MarkdownFeedSource(tmp_path).read(1).message.body == body.strip("\n")


def test_a_five_megabyte_feed_is_read_whole_and_kept_whole(tmp_path):
    body = ("palabra " * 700_000)[:5_050_000]
    (tmp_path / "feed-1.md").write_text(feed(1, body=body), encoding="utf-8")
    entry = MarkdownFeedSource(tmp_path).read(1)
    assert len(entry.message.body) == len(body) and entry.size > 5_000_000


@pytest.mark.parametrize("text", ["sin cabecera", "---\nid: 'feed-1'\n(no closing rule)", "---\nid: 'feed-1'\n---\nno timestamp"])
def test_a_file_that_is_not_a_message_yields_none(tmp_path, text):
    (tmp_path / "feed-1.md").write_text(text, encoding="utf-8")
    assert MarkdownFeedSource(tmp_path).read(1) is None


def test_a_missing_file_yields_none_and_stat_says_so(tmp_path):
    src = MarkdownFeedSource(tmp_path)
    assert src.read(99) is None and src.stat(99) is None


def test_the_sequence_is_listed_numerically_and_other_names_are_ignored(folder):
    (folder / "feed-10.md").write_text(feed(10), encoding="utf-8")
    (folder / "notes.md").write_text("x", encoding="utf-8")
    (folder / "feed-3.md.tmp").write_text("x", encoding="utf-8")
    assert MarkdownFeedSource(folder).list_seqs() == [1, 2, 3, 4, 5, 10]


def test_stat_gives_mtime_and_size(folder):
    mtime, size = MarkdownFeedSource(folder).stat(1)
    assert size == (folder / "feed-1.md").stat().st_size and mtime == (folder / "feed-1.md").stat().st_mtime_ns


def test_an_id_that_disagrees_with_the_file_name_is_not_trusted(tmp_path):
    (tmp_path / "feed-5.md").write_text(feed(9), encoding="utf-8")
    assert MarkdownFeedSource(tmp_path).read(5) is None


def test_an_undecodable_file_yields_none(tmp_path):
    (tmp_path / "feed-1.md").write_bytes(b"---\nid: 'feed-1'\n\xff\xfe\n---\n")
    assert MarkdownFeedSource(tmp_path).read(1) is None


def test_parse_front_matter_returns_header_and_body():
    header, body = parse_front_matter("---\na: 'x'\nb: true\nc: plain\n---\n\ntexto\n")
    assert header == {"a": "x", "b": True, "c": "plain"} and body == "texto"
