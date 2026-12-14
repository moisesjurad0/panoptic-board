"""Timestamps as the feeds write them: with or without microseconds, always with a zone.

The day of a message is the day in the timestamp's own offset (a message written at 23:59 Lima time belongs to that
day, whatever UTC says), which is how the existing history groups its days.
"""
from __future__ import annotations

from datetime import datetime


class InvalidTimestamp(ValueError):
    pass


def parse(value) -> datetime:
    if not isinstance(value, str) or not value:
        raise InvalidTimestamp(f"not a timestamp: {value!r}")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise InvalidTimestamp(f"not an ISO 8601 timestamp: {value!r}") from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise InvalidTimestamp(f"a timestamp needs a zone: {value!r}")
    return moment


def normalize(value: str) -> str:
    """ISO 8601 with microseconds and the original offset, so both measured shapes look alike."""
    return parse(value).isoformat(timespec="microseconds")


def local_day(value: str) -> str:
    return parse(value).date().isoformat()
