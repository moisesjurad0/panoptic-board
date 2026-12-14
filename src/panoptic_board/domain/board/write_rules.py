"""The rules every write of the board obeys, whatever file or format it lives in.

A write moves the version by exactly one, changes one row (or only appends one), and addresses a row by an id that
resolves exactly once. These are pure functions over plain values: the file stores (board.json here, the private
`pendientes-datos.js` elsewhere) check their own bytes with them, so the two cannot drift apart.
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


def assert_single_row_changed(before: Mapping[str, str], after: Mapping[str, str], target: str, *, added: bool = False) -> None:
    """Only `target` may differ; with `added`, `target` must be a row that was not there."""
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    allowed = {k for k in changed if k.split("/", 1)[-1] == target}
    if added and not any(k not in before for k in allowed):
        raise StrayChange(f"expected {target} to be added, but it was not")
    stray = sorted(changed - allowed)
    if stray:
        names = ", ".join(k.split("/", 1)[-1] for k in stray)
        raise StrayChange(f"refusing to write: the change to {target} also touched {names}")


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
