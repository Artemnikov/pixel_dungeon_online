# Copyright (C) 2026 ArtemNikov
#
"""Polymorphic Warrior Armor Abilities Strategy Hierarchy.

Covers Heroic Leap, Shockwave, and Endure. Charge costs and the effects
themselves live on the ability classes; the class-wide if/elif dispatch in
ArmorAbilitiesMixin.use_armor_ability only needs a map lookup.
"""
from __future__ import annotations

import math
import random
from typing import Any, ClassVar, Dict, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.entities.weapons.weapon_enchants import ProcContext
from app.engine.entities.buffs import add_buff, is_rooted, remove_buff
from app.engine.entities.subclasses import Subclass
from app.engine.entities.wands.base import knockback_char
from app.engine.game.buff_types.warrior import STRIKING_WAVE_TRACKER, combo_add_time, combo_hit, java_round
from app.engine.game.constants import ENDURE_DURATION, ENDURE_TURNS
from app.engine.entities.player import CharacterClass, Player
from app.engine.entities.subclasses import COST_ARMOR_ABILITY, COST_ENDURE
from app.engine.entities.talent_enum import ArmorAbilityType, Talent
from app.engine.game.armor_ability_base import ArmorAbilityBase
from app.engine.game.mage_ability_base import hero_damage_int_range
from app.engine.systems.combat import deal_attack_damage, hero_attack_proc


def _pts(player: Player, talent: str) -> int:
    return player.talents.points(talent)


class WarriorArmorAbility(ArmorAbilityBase):
    """Abstract Strategy interface for Warrior class armor abilities."""

    base_cost: int = COST_ARMOR_ABILITY
    required_class: ClassVar[str] = CharacterClass.WARRIOR
    heroic_scaled: bool = True

    def get_cost(self, player: Player) -> float:
        return self.base_cost * player.talents.fold("charge_use", 1.0)


class HeroicLeapArmorAbility(WarriorArmorAbility):
    """35% Charge: Leap up to 4 tiles, slamming and knocking back enemies.

    Double Jump: a leap within 3 turns of the last one costs less. Body Slam /
    Impact Wave add landing damage and knockback.
    """

    def get_cost(self, player: Player) -> float:
        cost = super().get_cost(player)
        if player.has_buff("double_jump_tracker"):
            cost *= 0.84 ** _pts(player, Talent.DOUBLE_JUMP)
        return cost

    def can_use(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> Tuple[bool, Optional[str]]:
        guard = self._class_guard(player)
        if guard is not None:
            return False, guard
        if tx is None or ty is None:
            return False, "Target position required"
        if is_rooted(player):
            return False, "Cannot leap while rooted"
        floor = game._get_or_create_floor(player.floor_id)
        if not (0 <= tx < floor.width and 0 <= ty < floor.height):
            return False, "Target out of bounds"
        if floor.grid[ty][tx] == TileType.WALL:
            return False, "Cannot leap onto a wall"
        dist = chebyshev_distance(player.pos.x, player.pos.y, tx, ty)
        if dist < 1 or dist > 4:
            return False, "Leap targets must be 1-4 tiles away"
        charge_error = self._check_charge(player)
        if charge_error is not None:
            return False, charge_error
        return True, None

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        if tx is None or ty is None:
            return
        floor = game._get_or_create_floor(player.floor_id)
        while any(m.is_alive and (m.pos.x, m.pos.y) == (tx, ty) for m in floor.mobs.values()) and (tx, ty) != (player.pos.x, player.pos.y):
            tx -= (tx > player.pos.x) - (tx < player.pos.x)
            ty -= (ty > player.pos.y) - (ty < player.pos.y)
        player.pos.x, player.pos.y = tx, ty
        game._invalidate_fov_cache()
        game.add_event("MOVE", {"entity": player.id, "x": tx, "y": ty}, floor_id=player.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=player.floor_id, source_player_id=player.id)

        body_slam = _pts(player, Talent.BODY_SLAM)
        impact_wave = _pts(player, Talent.IMPACT_WAVE)
        for mob in list(floor.mobs.values()):
            if not mob.is_alive or mob.faction == player.faction or chebyshev_distance(mob.pos.x, mob.pos.y, tx, ty) != 1:
                continue
            origin = (mob.pos.x, mob.pos.y)
            if body_slam > 0:
                dmg = random.randint(body_slam, 4 * body_slam)
                dmg += round(player.dr_roll() * 0.25 * body_slam)
                dmg = max(0, dmg - mob.dr_roll())
                mob.take_damage(dmg)
                game.add_event("DAMAGE", {"target": mob.id, "amount": dmg}, floor_id=player.floor_id)
                if not mob.is_alive:
                    game._finish_kill(player, mob, floor, player.floor_id)
            if mob.is_alive and impact_wave > 0 and (mob.pos.x, mob.pos.y) == origin:
                knockback_char(floor, mob, mob.pos.x - tx, mob.pos.y - ty, 1 + impact_wave,
                               add_event=game.add_event, floor_id=player.floor_id)
                if random.randint(0, 3) < impact_wave:
                    add_buff(mob.buffs, "vulnerable", duration=5.0, level=1)

        if remove_buff(player.buffs, "double_jump_tracker") is None and _pts(player, Talent.DOUBLE_JUMP) > 0:
            add_buff(player.buffs, "double_jump_tracker", duration=3.0, level=1)


class ShockwaveArmorAbility(WarriorArmorAbility):
    """35% Charge: cone shockwave damaging and crippling (or paralysing) enemies.

    Expanding Wave widens the cone, Striking Wave adds weapon procs and combo
    hits, Shock Force amps damage and paralyses.
    """

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        floor = game._get_or_create_floor(player.floor_id)
        floor_id = player.floor_id
        game.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=floor_id, source_player_id=player.id)

        expanding = _pts(player, Talent.EXPANDING_WAVE)
        striking = _pts(player, Talent.STRIKING_WAVE)
        shock_force = _pts(player, Talent.SHOCK_FORCE)

        scaling_str = player.get_effective_strength() - 10
        max_dist = 5 + expanding
        half_cone = math.radians((60 + 15 * expanding) / 2)

        aim_x = tx if tx is not None else player.pos.x
        aim_y = ty if ty is not None else player.pos.y
        dir_x, dir_y = aim_x - player.pos.x, aim_y - player.pos.y
        if dir_x == 0 and dir_y == 0:
            dir_x, dir_y = 0, 1
        dir_angle = math.atan2(dir_y, dir_x)

        targets: list[Any] = [m for m in floor.mobs.values() if m.is_alive and m.faction != player.faction]
        targets.extend([
            p for p in game._players_on_floor(player.floor_id)
            if p.id != player.id and p.is_alive and not p.is_downed and not p.is_afk and p.faction != player.faction
        ])

        for ch in targets:
            if not ch.is_alive:
                continue
            dist = chebyshev_distance(player.pos.x, player.pos.y, ch.pos.x, ch.pos.y)
            if dist < 1 or dist > max_dist:
                continue
            angle = math.atan2(ch.pos.y - player.pos.y, ch.pos.x - player.pos.x)
            if abs(math.atan2(math.sin(angle - dir_angle), math.cos(angle - dir_angle))) > half_cone:
                continue
            dmg = hero_damage_int_range(player, 5 + scaling_str, 10 + 2 * scaling_str)
            dmg = max(0, java_round(dmg * (1 + 0.2 * shock_force)) - ch.dr_roll())
            if striking == 4:
                add_buff(player.buffs, STRIKING_WAVE_TRACKER, duration=1.0, level=1)
            if random.randrange(10) < 3 * striking:
                ctx = ProcContext(floor.mobs, ch.pos.x, ch.pos.y, floor, None, game)
                dmg = hero_attack_proc(player, ch, dmg, ctx)
                dealt = deal_attack_damage(ch, dmg, player, ctx, None, char_attack=False)
                if player.subclass_info.subclass == Subclass.GLADIATOR:
                    combo_hit(game, player, ch)
            else:
                dealt = ch.take_damage(dmg)
            game.add_event("DAMAGE", {"target": ch.id, "amount": dealt}, floor_id=floor_id)
            if not ch.is_alive:
                game._finish_kill(player, ch, floor, floor_id)
                continue
            if random.randrange(4) < shock_force:
                add_buff(ch.buffs, "paralysis", duration=5.0, level=1)
            else:
                add_buff(ch.buffs, "cripple", duration=5.0, level=1)
        remove_buff(player.buffs, STRIKING_WAVE_TRACKER)
        game._invalidate_fov_cache()


class EndureArmorAbility(WarriorArmorAbility):
    """50% Charge: for 3 turns, absorb damage and bank it as bonus damage.

    Sustained Retribution / Even the Odds scale the payout (see EndureTracker).
    """

    base_cost = COST_ENDURE

    def perform(
        self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]
    ) -> None:
        remove_buff(player.buffs, "endure_tracker")
        add_buff(player.buffs, "endure_tracker", duration=ENDURE_DURATION, level=1)
        combo_add_time(player, 3.0)
        game.spend_hero(player, ENDURE_TURNS)
        game.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=player.floor_id, source_player_id=player.id)


WARRIOR_ARMOR_ABILITY_MAP: Dict[str, WarriorArmorAbility] = {
    ArmorAbilityType.HEROIC_LEAP: HeroicLeapArmorAbility(),
    ArmorAbilityType.SHOCKWAVE: ShockwaveArmorAbility(),
    ArmorAbilityType.ENDURE: EndureArmorAbility(),
}
