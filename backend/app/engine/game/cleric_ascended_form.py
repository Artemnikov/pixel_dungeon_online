# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/cleric/AscendedForm.java`."""
from __future__ import annotations

from typing import Any, Optional

from app.engine.entities.buffs import add_buff
from app.engine.entities.player import Player
from app.engine.game.buff_types.cleric_ascended import reset_ascended
from app.engine.game.buff_types.rogue import dispel_invisibility
from app.engine.game.cleric_ability_base import ClericArmorAbility
from app.engine.game.cleric_spell_base import ASCENDED_FORM_BUFF
from app.engine.game.constants import ACTOR_TICK, ASCENDED_FORM_COST, PERMANENT_BUFF_DURATION


class AscendedFormArmorAbility(ClericArmorAbility):
    """`AscendedForm`: a 30 point shield and a stronger spell kit for 10 turns."""

    base_cost = ASCENDED_FORM_COST

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        buff = add_buff(player.buffs, ASCENDED_FORM_BUFF, PERMANENT_BUFF_DURATION, 1, player.id)
        reset_ascended(player, buff)
        game.add_event("PLAY_SOUND", {"sound": "CHARGEUP"}, floor_id=player.floor_id)
        game.add_event("ASCENDED_FORM", {"player": player.id}, floor_id=player.floor_id,
                       source_player_id=player.id)
        dispel_invisibility(player)
        game.spend_hero(player, ACTOR_TICK)
