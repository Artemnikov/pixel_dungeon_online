# Copyright (C) 2026 ArtemNikov
#
"""The Cleric's armor abilities by `ArmorAbilityType`."""
from __future__ import annotations

from typing import Dict

from app.engine.entities.talent_enum import ArmorAbilityType
from app.engine.game.cleric_ability_base import ClericArmorAbility
from app.engine.game.cleric_ascended_form import AscendedFormArmorAbility
from app.engine.game.cleric_power_of_many import PowerOfManyArmorAbility
from app.engine.game.cleric_trinity import TrinityArmorAbility

CLERIC_ARMOR_ABILITY_MAP: Dict[str, ClericArmorAbility] = {
    ArmorAbilityType.ASCENDED_FORM: AscendedFormArmorAbility(),
    ArmorAbilityType.TRINITY: TrinityArmorAbility(),
    ArmorAbilityType.POWER_OF_MANY: PowerOfManyArmorAbility(),
}
