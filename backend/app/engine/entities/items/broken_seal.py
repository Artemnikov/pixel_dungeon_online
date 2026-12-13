# Copyright (C) 2026 ArtemNikov
#
"""SPD `items/BrokenSeal.java`: the warrior's seal, affixed to a piece of armor."""

from __future__ import annotations

from typing import ClassVar, List, Literal, Optional, TYPE_CHECKING

from app.engine.entities.base import Action, ItemBase
from app.engine.game.constants import BROKEN_SEAL_BASE_SHIELD, BROKEN_SEAL_SHIELD_PER_ARMOR_TIER

if TYPE_CHECKING:
    from app.engine.entities.player import Player

COMMON_GLYPHS = ("obfuscation", "swiftness", "viscosity", "potential")
UNCOMMON_GLYPHS = ("brimstone", "stone", "entanglement", "repulsion", "camouflage", "flow")


class BrokenSeal(ItemBase):
    kind: Literal["broken_seal"] = "broken_seal"
    name: str = "Broken Seal"
    type: str = "misc"
    unique: bool = True
    level_known: bool = True
    cursed_known: bool = True
    glyph: str = "none"
    DESC: ClassVar[str] = (
        "A broken seal from the warrior's armor. It can be affixed to armor to provide shielding as you fight."
    )

    def actions(self, player: Optional["Player"] = None) -> List[str]:
        return super().actions(player) + [Action.AFFIX]

    def has_glyph(self) -> bool:
        return self.glyph not in ("none", "", None)

    def can_transfer_glyph(self, hero: "Player") -> bool:
        """SPD `canTransferGlyph`: Runic Transference moves common and uncommon
        glyphs at 1 point, any at 2."""
        return self.has_glyph() and hero.talents.fold("seal_glyph_transfer", False, self.glyph)

    def max_shield(self, armor_tier: int) -> int:
        """The armor tier's part of SPD `maxShield`; Iron Will adds its ranks."""
        return BROKEN_SEAL_BASE_SHIELD + BROKEN_SEAL_SHIELD_PER_ARMOR_TIER * armor_tier

    def is_upgradable(self) -> bool:
        return self.level == 0

    def apply_upgrade_scroll(self, player) -> None:
        self.upgrade()

    def upgrade(self) -> "BrokenSeal":
        self.level += 1
        return self

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        if not self.has_glyph():
            return []
        return [f"It is inscribed with the glyph of {self.glyph.replace('_', ' ')}."]
