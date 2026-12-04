# Copyright (C) 2026 ArtemNikov
#
"""The Mage's armor abilities, keyed for `ArmorAbilitiesMixin.ARMOR_ABILITY_MAP`."""
from typing import Dict

from app.engine.entities.talent_enum import ArmorAbilityType
from app.engine.game.elemental_blast import ElementalBlastArmorAbility
from app.engine.game.mage_ability_base import MageArmorAbility
from app.engine.game.warp_beacon import WarpBeaconArmorAbility
from app.engine.game.wild_magic import WildMagicArmorAbility

MAGE_ARMOR_ABILITY_MAP: Dict[str, MageArmorAbility] = {
    ArmorAbilityType.ELEMENTAL_BLAST: ElementalBlastArmorAbility(),
    ArmorAbilityType.WILD_MAGIC: WildMagicArmorAbility(),
    ArmorAbilityType.WARP_BEACON: WarpBeaconArmorAbility(),
}
