"""A message is immutable and its id is its sequence number."""
import dataclasses

import pytest

from panoptic_board.domain.conversation.message import InvalidMessage, Message

TS = "2026-12-12T05:22:23.868000-05:00"


def make(**kw):
    base = dict(id="feed-42", ts=TS, body="hola", meta={"id": "feed-42", "leido": False})
    base.update(kw)
    return Message.create(**base)


def test_seq_comes_from_the_id_and_the_day_from_the_timestamp():
    m = make()
    assert (m.seq, m.id, m.day, m.ts) == (42, "feed-42", "2026-12-12", TS)


def test_the_optional_fields_default_to_empty_and_the_message_is_not_hidden_yet():
    m = make()
    assert (m.author, m.session_id, m.duplicate_of) == ("", "", "")
    assert m.shown is True


def test_a_message_is_immutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        make().body = "otro"


@pytest.mark.parametrize("bad", ["feed-x", "42", "feed-", "feeds-1", "feed--1", "feed-1.md"])
def test_an_id_that_is_not_feed_n_is_refused(bad):
    with pytest.raises(InvalidMessage):
        make(id=bad)


def test_the_timestamp_is_normalized():
    assert make(ts="2026-07-15T11:01:00-05:00").ts == "2026-07-15T11:01:00.000000-05:00"


def test_with_shown_returns_a_copy():
    m = make()
    hidden = m.with_shown(False)
    assert hidden.shown is False and m.shown is True and hidden.seq == m.seq
