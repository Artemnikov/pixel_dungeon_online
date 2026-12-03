# Copyright (C) 2026 ArtemNikov
#
"""SPD potion classes, registered into `potion_effects.base` on import."""

from app.engine.game.potion_effects.base import potion_effect
from app.engine.game.potion_effects import potions, exotic, elixirs  # noqa: F401

__all__ = ["potion_effect"]
