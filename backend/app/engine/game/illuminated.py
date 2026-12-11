# Copyright (C) 2026 ArtemNikov
#
"""SPD `GuidingLight.Illuminated`: what an attack on an Illuminated foe does (`Char.attack`)."""
from typing import Any, Optional

from app.engine.entities.buffs import remove_buff
from app.engine.entities.player import Player
from app.engine.game.cleric_spell_util import hurt
from app.engine.game.constants import PRIEST_ILLUMINATED_BASE_DAMAGE


def attacked_while_illuminated(game: Optional[Any], attacker: Any, defender: Any, dmg: int) -> int:
    """The attack ends the illumination; a hero with Searing Light hits harder, and a
    Priest's ally detonates it for `5 + level` magic damage."""
    source = None if game is None else next(
        (p for p in game._players_on_floor(defender_floor(game, defender))
         if p.is_alive and p.subclass_info.subclass == "priest"), None)
    remove_buff(defender.buffs, "illuminated")
    if isinstance(attacker, Player):
        return attacker.talents.fold("illuminated_hit_bonus", dmg)
    if source is not None:
        floor = game._get_or_create_floor(source.floor_id)
        hurt(game, source, floor, defender, PRIEST_ILLUMINATED_BASE_DAMAGE + source.level)
    return dmg


def defender_floor(game: Any, defender: Any) -> int:
    """The floor of the character a hit lands on."""
    return next(fid for fid, floor in game.floors.items() if defender.id in floor.mobs)
