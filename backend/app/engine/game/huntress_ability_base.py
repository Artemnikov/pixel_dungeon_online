# Copyright (C) 2026 ArtemNikov
#
"""Shared base of the Huntress's armor abilities (actors/hero/abilities/huntress/)."""
from __future__ import annotations

from typing import ClassVar

from app.engine.entities.player import CharacterClass, Player
from app.engine.game.armor_ability_base import ArmorAbilityBase, FractionalChargeMixin


def pts(player: Player, talent: str) -> int:
    return player.talents.points(talent)


class HuntressArmorAbility(FractionalChargeMixin, ArmorAbilityBase):
    required_class: ClassVar[str] = CharacterClass.HUNTRESS
