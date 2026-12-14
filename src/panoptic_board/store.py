"""Compatibility name for `panoptic_board.infrastructure.files.board_json_store` (kept until 0.4); the same module object."""
import sys

from .infrastructure.files import board_json_store as _store

sys.modules[__name__] = _store
