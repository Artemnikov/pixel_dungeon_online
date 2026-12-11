# Copyright (C) 2026 ArtemNikov
#
"""Duelist class mechanics for GameInstance: weapon abilities
(items/weapon/melee/MeleeWeapon.java `execute(AC_ABILITY)`), the Champion's
weapon swap (`MeleeWeapon.Charger.doAction`) and the Monk's abilities
(actors/buffs/MonkEnergy.java)."""
from __future__ import annotations

from typing import Any, Optional

from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Subclass
from app.engine.game.buff_types.duelist import charge_total, gain_energy, is_duelist
from app.engine.game.duelist_monk import get_monk_ability
from app.engine.game.duelist_weapon_skills import (
    BRAWLERS_STANCE_ABILITY,
    add_combo_hit,
    get_weapon_skill_for_weapon,
)

_FORCE_RING = "Ring of Force"


class DuelistMixin:
    """GameInstance mixin for all Duelist capabilities."""

    def on_duelist_hit(self, player: Player) -> None:
        """`Hero.onAttackComplete` / `Hero.shoot`: a Duelist's landed hit on an enemy builds her Combo Strike."""
        if is_duelist(player):
            add_combo_hit(player)

    def on_monk_kill(self, player: Player, mob: Any) -> None:
        """`Mob.die`: a Monk's kill feeds her energy."""
        if player.subclass_info.subclass == Subclass.MONK:
            gain_energy(player, mob)

    def ally_converted(self, player: Player, mob: Any) -> None:
        """`AllyBuff.affectAndLoot`: converting an enemy into an ally feeds a Monk's energy as a kill does."""
        self.on_monk_kill(player, mob)

    def _refuse_ability(self, player: Player, reason: str) -> bool:
        self.add_event("ACTION_FAILED", {"player": player.id, "reason": reason},
                       floor_id=player.floor_id, player_id=player.id)
        return False

    def use_weapon_ability(self, player_id: str, target_x: Optional[int] = None,
                           target_y: Optional[int] = None, use_secondary: bool = False,
                           use_ring: bool = False) -> bool:
        """`MeleeWeapon.execute(AC_ABILITY)`: a Duelist uses the ability of her
        main or second weapon (or toggles Brawler's Stance with a Ring of Force)."""
        player = self.players.get(player_id)
        if not player or player.is_downed or not player.is_alive or not is_duelist(player):
            return False
        b = player.belongings
        weapon = b.secondary_weapon if (use_secondary and b.secondary_weapon) else b.weapon
        if use_ring or weapon is None:
            from app.engine.game.buff_types.duelist import BRAWLERS_STANCE
            if player.has_buff(BRAWLERS_STANCE) or any(getattr(r, "name", "") == _FORCE_RING for r in (b.ring, b.misc)):
                return BRAWLERS_STANCE_ABILITY.use(self, player, None, None, None)
            return self._refuse_ability(player, "ability_need_equip") if use_ring else False
        skill = get_weapon_skill_for_weapon(weapon)
        if skill is None:
            return False
        if weapon.strength_requirement > player.get_effective_strength():
            return self._refuse_ability(player, "ability_low_str")
        cost = skill.charge_use(player, weapon)
        if charge_total(player) < cost:
            return self._refuse_ability(player, "ability_no_charge")
        if skill.targeted and (target_x is None or target_y is None):
            return self._refuse_ability(player, "ability_no_target")
        if not skill.use(self, player, weapon, target_x, target_y):
            return False
        self.add_event("WEAPON_ABILITY_USED", {"player": player.id, "ability": skill.id,
                                               "weapon": getattr(weapon, "name", ""),
                                               "charge_left": charge_total(player)},
                       floor_id=player.floor_id, source_player_id=player.id)
        return True

    def action_duelist_finisher(self, player: Player, tx: Optional[int] = None, ty: Optional[int] = None) -> bool:
        """Legacy adapter routing DUELIST_FINISHER messages to equipped weapon skill."""
        return self.use_weapon_ability(player.id, target_x=tx, target_y=ty, use_secondary=False)

    def swap_weapons(self, player_id: str) -> bool:
        """`Charger.doAction`: the Champion swaps her two weapons, which takes no time."""
        player = self.players.get(player_id)
        if not player or player.is_downed or not player.is_alive:
            return False
        if player.subclass_info.subclass != Subclass.CHAMPION:
            return False
        b = player.belongings
        if b.secondary_weapon is None and (b.weapon is None or not b.backpack.can_hold(b.weapon)):
            return False
        b.weapon, b.secondary_weapon = b.secondary_weapon, b.weapon
        self.add_event(
            "SWAP_WEAPONS",
            {"player": player.id, "primary": getattr(b.weapon, "name", None),
             "secondary": getattr(b.secondary_weapon, "name", None)},
            floor_id=player.floor_id, source_player_id=player.id,
        )
        return True

    def use_monk_ability(self, player_id: str, ability_id: str, target_x: Optional[int] = None,
                         target_y: Optional[int] = None) -> bool:
        """`MonkEnergy.MonkAbility.doAbility` of one of the Monk's five abilities."""
        player = self.players.get(player_id)
        if not player or player.is_downed or not player.is_alive:
            return False
        if player.subclass_info.subclass != Subclass.MONK:
            return False
        ability = get_monk_ability(ability_id)
        if ability is None:
            return False
        if not ability.usable(player):
            return self._refuse_ability(player, "insufficient_monk_energy")
        if ability.requires_target() and (target_x is None or target_y is None):
            return self._refuse_ability(player, "ability_no_target")
        return ability.use(self, player, target_x, target_y)
