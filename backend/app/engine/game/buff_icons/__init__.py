# Copyright (C) 2026 ArtemNikov
#
"""SPD BuffIndicator port: per-buff icon specs and the visible-icon collector."""

from app.engine.game.buff_icons import abilities, core, fields  # noqa: F401  (register specs)
from app.engine.game.buff_icons.registry import BUFF_SPECS, FIELD_SPECS, collect_effects

__all__ = ["BUFF_SPECS", "FIELD_SPECS", "collect_effects"]
