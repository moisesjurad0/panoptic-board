"""The rules every write of the board obeys, whatever file or format it lives in.

A write moves the version by exactly one, changes one row (or only appends one), and addresses a row by an id that
resolves exactly once. These are pure functions over plain values: every file store (board.json here, any other format elsewhere) checks its own bytes with them, so two stores cannot drift apart.
"""
from __future__ import annotations

import hashlib
import json
from typing import Iterable, Mapping, Sequence

from .model import BoardError


class WriteRuleError(BoardError):
    """A rule of the write path was broken."""


class VersionStep(WriteRuleError):
    """The version did not move by exactly one."""


class StrayChange(WriteRuleError):
    """A write changed more than the row it was meant for, or did not add the row it promised."""


class UnknownRow(WriteRuleError):
    """No row has that id."""


class AmbiguousRow(WriteRuleError):
    """More than one row has that id."""


class DuplicateId(WriteRuleError):
    """An id appears twice where it must be unique."""


def next_version(current: int) -> int:
    return int(current) + 1


def assert_version_step(before: int, after: int) -> None:
    if int(after) != int(before) + 1:
        raise VersionStep(f"the version must go from {before} to {int(before) + 1}, not to {after}")


def snapshot(sections: Mapping[str, Sequence[Mapping]], *, title: str = "") -> dict[str, str]:
    """A fingerprint of every identifiable item, keyed `section/id`, plus the title."""
    out = {}
    for section, items in sections.items():
        for item in items:
            blob = json.dumps(item, sort_keys=True, ensure_ascii=False).encode()
            out[f"{section}/{item.get('id')}"] = hashlib.sha256(blob).hexdigest()
    out["title"] = title
    return out


def assert_single_row_changed(before: Mapping[str, str], after: Mapping[str, str], target: str, *, added: bool = False,
                              removed: bool = False, upsert: bool = False, section: str | None = None) -> None:
    """Only `target` may differ, and every other row keeps its place.

    A fingerprint's key order is the order of the rows, so the rules read it as one: a write that deletes the target, reorders rows,
    appends anywhere but the end of its section, or touches a row of the same id in another section is refused. With `section`, the
    target is that section's row only (the same id elsewhere is a stray change). With `added`, `target` must be one new row, the last of its section; with `removed`, it may disappear (a drop) and nothing else moves; with `upsert`, a target that is not there yet is
    appended (as with `added`) and one that is there is changed in place.
    """
    def is_target(key: str) -> bool:
        sec, sep, rid = key.partition("/")
        return bool(sep) and rid == target and (section is None or sec == section)

    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    allowed = {k for k in changed if is_target(k)}
    new = {k for k in allowed if k not in before}
    added = added or (upsert and bool(new))
    if added and not new:
        raise StrayChange(f"expected {target} to be added, but it was not")
    stray = sorted(changed - allowed)
    if stray:
        names = ", ".join(k.split("/", 1)[-1] for k in stray)
        raise StrayChange(f"refusing to write: the change to {target} also touched {names}")
    keys_before, keys_after = list(before), list(after)
    if added:
        if allowed != new or len(new) != 1:
            raise StrayChange(f"refusing to write: adding {target} must only add one new row")
        (key,) = new
        if [k for k in keys_after if k != key] != keys_before:
            raise StrayChange(f"refusing to write: adding {target} moved or removed another row")
        sec = key.partition("/")[0]
        if [k for k in keys_after if k.partition("/")[0] == sec][-1] != key:
            raise StrayChange(f"refusing to write: {target} must be appended at the end of its section")
    elif removed and set(keys_after) <= set(keys_before) and {k for k in keys_before if k not in keys_after} <= allowed \
            and [k for k in keys_before if k in set(keys_after)] == keys_after:
        pass
    elif keys_before != keys_after:
        if set(keys_before) - set(keys_after):
            raise StrayChange(f"refusing to write: the change to {target} deleted a row")
        raise StrayChange(f"refusing to write: the change to {target} added or reordered rows")


def resolve_row(candidates: Iterable[tuple[str, str]], rid: str) -> tuple[str, str]:
    """The `(section, id)` that carries `rid`, when exactly one does; otherwise nothing is written."""
    hits = [c for c in candidates if c[1] == rid]
    if not hits:
        raise UnknownRow(f"no row with id {rid}")
    if len(hits) > 1:
        raise AmbiguousRow(f"id {rid} is in {len(hits)} rows; nothing was written")
    return hits[0]


def assert_unique_ids(ids: Iterable[str]) -> None:
    seen: set[str] = set()
    for rid in ids:
        if rid in seen:
            raise DuplicateId(f"the id {rid} appears twice")
        seen.add(rid)
