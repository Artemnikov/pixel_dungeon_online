# Copyright (C) 2026 ArtemNikov
#
from typing import Any, Dict, Optional

from app.engine.entities.player import Player
from app.engine.entities.talent_data.tree import CLASS_ABILITIES, base_class
from app.engine.game.cleric_armor_abilities import CLERIC_ARMOR_ABILITY_MAP
from app.engine.game.duelist_armor_abilities import DUELIST_ARMOR_ABILITY_MAP
from app.engine.game.huntress_armor_abilities import HUNTRESS_ARMOR_ABILITY_MAP
from app.engine.game.mage_armor_abilities import MAGE_ARMOR_ABILITY_MAP
from app.engine.game.ratmogrify import RATMOGRIFY_ARMOR_ABILITY_MAP
from app.engine.game.rogue_armor_abilities import ROGUE_ARMOR_ABILITY_MAP
from app.engine.game.warrior_armor_abilities import WARRIOR_ARMOR_ABILITY_MAP


class ArmorAbilitiesMixin:
    # All class armor abilities dispatch through one polymorphic map. Each
    # class's abilities live in their own module with their own ABC + concrete
    # strategy classes (warrior_armor_abilities.py, rogue_armor_abilities.py,
    # cleric_armor_abilities.py, duelist_armor_abilities.py); costs, bounds,
    # and charge deduction all live on the ability classes. None targets are
    # resolved per ability.
    ARMOR_ABILITY_MAP: Dict[str, Any] = {
        **WARRIOR_ARMOR_ABILITY_MAP,
        **ROGUE_ARMOR_ABILITY_MAP,
        **CLERIC_ARMOR_ABILITY_MAP,
        **DUELIST_ARMOR_ABILITY_MAP,
        **HUNTRESS_ARMOR_ABILITY_MAP,
        **MAGE_ARMOR_ABILITY_MAP,
        **RATMOGRIFY_ARMOR_ABILITY_MAP,
    }

    def armor_ability_options(self, player: Player) -> list:
        """SPD HeroClass.armorAbilities(), for the King's Crown choice."""
        return [a for a in CLASS_ABILITIES.get(base_class(player.class_type), ())
                if a in self.ARMOR_ABILITY_MAP]

    def use_armor_ability(self, player_id: str, ability: str, target_x: Optional[int] = None,
                          target_y: Optional[int] = None, option: Optional[str] = None) -> bool:
        player = self.players.get(player_id)
        if not player or player.is_downed or not player.is_alive:
            return False

        ability_obj = self.ARMOR_ABILITY_MAP.get(ability)
        if ability_obj is None:
            return False
        if option is not None and hasattr(ability_obj, "use_with_option"):
            return ability_obj.use_with_option(self, player, target_x, target_y, option)
        return ability_obj.use(self, player, target_x, target_y)
