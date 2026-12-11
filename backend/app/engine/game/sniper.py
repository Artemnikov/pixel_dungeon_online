# Copyright (C) 2026 ArtemNikov
#
"""The Sniper: a thrown weapon's hit marks its target (SPD `Hero.attackProc`),
and the mark lets the Spirit Bow take a special shot at it (SPD
`SnipersMark.doAction`, `SpiritBow.SpiritArrow`)."""

import random
import time
from dataclasses import dataclass
from typing import Optional

from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.items.equip import SpiritBow
from app.engine.entities.rings import furor_multiplier
from app.engine.game.buff_types.huntress import SNIPERS_MARK
from app.engine.game.buff_types.weapon_abilities import augment_damage
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.missile_weapons import excess_strength_damage
from app.engine.game.constants import (
    SHARED_UPGRADES_DAMAGE_PER_LEVEL,
    SNIPER_SPECIAL_DAMAGE_BASE,
    SNIPER_SPECIAL_DAMAGE_CAP,
    SNIPER_SPECIAL_DAMAGE_GROWTH,
    SNIPER_SPECIAL_DELAYS,
    SNIPER_SPECIAL_FLURRY_ARROWS,
    SNIPER_SPECIAL_NONE_DAMAGE,
    SNIPER_SPECIAL_SPEED_DAMAGE,
    SNIPERS_MARK_DURATION,
)


@dataclass(frozen=True)
class SniperShot:
    """A Spirit Bow shot taken through the Sniper's Mark: its bonus damage, and the bow's augment."""

    bonus: float
    augment: Optional[str]


def apply_snipers_mark(hero, enemy, weapon) -> None:
    """`Hero.attackProc` (Sniper): a thrown weapon hit marks `enemy`, carrying Shared Upgrades' levels."""
    levels = hero.talents.fold("snipers_mark_level_bonus", 0, weapon)
    mark = add_buff(hero.buffs, SNIPERS_MARK, SNIPERS_MARK_DURATION + levels, stack_mode="extend")
    mark.source_id = enemy.id
    mark.state.bonus = levels * SHARED_UPGRADES_DAMAGE_PER_LEVEL


def special_damage(shot: SniperShot, roll: int, distance: int) -> int:
    """`SpiritBow.damageRoll` while `sniperSpecial`: `distance` is from the hero to the target cell."""
    damage = java_round(roll * (1.0 + shot.bonus))
    if shot.augment == "speed":
        return java_round(damage * SNIPER_SPECIAL_SPEED_DAMAGE)
    if shot.augment == "damage":
        multiplier = min(SNIPER_SPECIAL_DAMAGE_CAP,
                         SNIPER_SPECIAL_DAMAGE_BASE * SNIPER_SPECIAL_DAMAGE_GROWTH ** (distance - 1))
        return java_round(damage * multiplier)
    return java_round(damage * SNIPER_SPECIAL_NONE_DAMAGE)


def special_delay(hero, augment: Optional[str]) -> float:
    """`SpiritBow.baseDelay` / `delayFactor` while `sniperSpecial`."""
    return SNIPER_SPECIAL_DELAYS[augment] / furor_multiplier(hero)


def spirit_bow(hero) -> Optional[SpiritBow]:
    return next((i for i in hero.belongings.all_items() if isinstance(i, SpiritBow)), None)


class SniperMixin:
    def trigger_snipers_mark(self, player_id: str) -> bool:
        """`SnipersMark.doAction`: the Spirit Bow shoots the marked foe, then the mark is spent."""
        player = self.players.get(player_id)
        if not player or not player.is_alive or player.is_downed:
            return False
        mark = get_buff(player.buffs, SNIPERS_MARK)
        bow = spirit_bow(player)
        if mark is None or bow is None:
            return False
        target = self._get_or_create_floor(player.floor_id).mobs.get(mark.source_id)
        if target is None or not target.is_alive:
            return False
        delay = special_delay(player, bow.augment)
        if not self.attack_ready(player, delay):
            return False
        shot = SniperShot(mark.state.bonus, bow.augment)
        arrows = SNIPER_SPECIAL_FLURRY_ARROWS if bow.augment == "speed" else 1
        fired = False
        for _ in range(arrows):
            if not target.is_alive:
                break
            x, y = self._autoaim_cell(player, target)
            if self.perform_ranged_attack(player_id, bow.id, x, y, target.id, special=shot) is None:
                break
            fired = True
        if not fired:
            return False
        remove_buff(player.buffs, SNIPERS_MARK)
        player.action_until = max(player.action_until, time.time() + delay)
        return True


def roll_special(bow: SpiritBow, hero, shot: SniperShot, target_cell) -> int:
    """`SpiritBow.damageRoll`: the augmented roll plus excess strength, then the sniper factors."""
    distance = max(abs(hero.pos.x - target_cell[0]), abs(hero.pos.y - target_cell[1]))
    roll = augment_damage(bow, random.randint(bow.dmg_min(hero.level), bow.dmg_max(hero.level)))
    return special_damage(shot, roll + excess_strength_damage(hero, bow), distance)
