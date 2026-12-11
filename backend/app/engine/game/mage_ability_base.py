# Copyright (C) 2026 ArtemNikov
#
"""Shared base of the Mage's armor abilities (actors/hero/abilities/mage/)."""
from __future__ import annotations

import random
from typing import Any, ClassVar, Optional

from app.engine.entities.base import normal_int_range
from app.engine.entities.player import CharacterClass, Player
from app.engine.entities.trinkets import ThirteenLeafClover, trinket_level
from app.engine.game.armor_ability_base import ArmorAbilityBase


def pts(player: Player, talent: str) -> int:
    return player.talents.points(talent)


def hero_damage_int_range(hero: Player, lo: int, hi: int) -> int:
    """SPD `Hero.heroDamageIntRange`."""
    level = trinket_level(hero, "thirteen_leaf_clover")
    if level >= 0 and random.random() < ThirteenLeafClover.alter_damage_chance(level):
        return hi if random.random() < 0.6 else lo
    return normal_int_range(lo, hi)


class MageArmorAbility(ArmorAbilityBase):
    """SPD `ArmorAbility.chargeUse` with Heroic Energy; a refused use costs no time."""

    required_class: ClassVar[str] = CharacterClass.MAGE

    def get_cost(self, player: Player) -> float:
        return self.base_cost * player.talents.fold("charge_use", 1.0)

    def refuse(self, game: Any, player: Player, text: str) -> bool:
        game.add_event("MESSAGE", {"text": text, "color": "warning"}, player_id=player.id)
        game.refund_hero_turn(player)
        return False

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        self._spend(player)
        self.perform(game, player, tx, ty)
        return True
