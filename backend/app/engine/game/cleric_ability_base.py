# Copyright (C) 2026 ArtemNikov
#
"""Shared base of the Cleric's armor abilities (actors/hero/abilities/cleric/)."""
from __future__ import annotations

from typing import ClassVar

from app.engine.entities.player import CharacterClass
from app.engine.game.armor_ability_base import ArmorAbilityBase, FractionalChargeMixin


class ClericArmorAbility(FractionalChargeMixin, ArmorAbilityBase):
    required_class: ClassVar[str] = CharacterClass.CLERIC
