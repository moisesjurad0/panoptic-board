"""Compatibility name for `panoptic_board.domain.board.model` (kept until 0.4).

The module object itself is aliased, not copied: patching or reading an attribute here is the same as on the domain module.
"""
import sys

from .domain.board import model as _model

sys.modules[__name__] = _model
