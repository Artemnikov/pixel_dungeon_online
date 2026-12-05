# Copyright (C) 2026 ArtemNikov
#
"""Cleric class mechanics for GameInstance.

Polymorphic spell casting system, Holy Tome energy management,
Trinity item borrowing, and armor abilities.
Called from TickMixin and ArmorAbilitiesMixin.
"""
from typing import Optional

from app.engine.entities.player import CharacterClass, Player
from app.engine.game.buff_types.cleric import ensure_tome_recharge
from app.engine.game.cleric_spells import get_cleric_spell, known_spells


class ClericMixin:

    def tick_cleric(self, player: Player, dt: float) -> None:
        ensure_tome_recharge(player)
        if player.class_type != CharacterClass.CLERIC:
            return

    def set_cleric_quick_spell(self, player: Player, spell_name: Optional[str]) -> bool:
        """`HolyTome.setQuickSpell`: re-assigning the same spell clears it."""
        if player.get_holy_tome() is None or player.is_downed or not player.is_alive:
            return False

        if not spell_name or spell_name == player.cleric_quick_spell:
            player.cleric_quick_spell = None
        else:
            if get_cleric_spell(spell_name) is None or spell_name not in {s.id for s in known_spells(player)}:
                return False
            player.cleric_quick_spell = spell_name

        self.add_event(
            "CLERIC_QUICK_SPELL",
            {"player": player.id, "spell": player.cleric_quick_spell},
            floor_id=player.floor_id,
            player_id=player.id,
        )
        return True

    def cast_spell(self, player: Player, spell_name: str, tx: Optional[int] = None, ty: Optional[int] = None,
                   item_id: Optional[str] = None) -> bool:
        """`WndClericSpells`' `spell.onCast(tome, hero)` after `HolyTome.canCast`."""
        if player.is_downed or not player.is_alive:
            return False
        tome = player.get_holy_tome()
        if tome is None:
            self.add_event("SPELL_FAILED", {"player": player.id, "spell": spell_name, "reason": "no_holy_tome"},
                           floor_id=player.floor_id, player_id=player.id)
            return False

        spell = get_cleric_spell(spell_name)
        if spell is None or spell_name not in {s.id for s in known_spells(player)}:
            return False
        if not tome.usable_by(player) or tome.cursed or player.has_buff("magic_immune"):
            return False

        cost = spell.charge_use(player)
        if tome.charge < cost:
            self.add_event("SPELL_NO_CHARGES",
                           {"player": player.id, "spell": spell_name, "required": cost, "current": tome.charge},
                           floor_id=player.floor_id, player_id=player.id)
            return False
        if not spell.can_cast(self, player):
            return False
        return spell.on_cast(self, player, tome, tx, ty, item_id)
