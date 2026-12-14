"""Compatibility name for `panoptic_board.infrastructure.files.outbox_jsonl` (kept until 0.4); the same module object."""
import sys

from .infrastructure.files import outbox_jsonl as _tray

sys.modules[__name__] = _tray
