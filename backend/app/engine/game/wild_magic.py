# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `actors/hero/abilities/mage/WildMagic.java`.

Zaps up to `4 + Fire Everything` random wands (the staff's excluded) at a target
within a single turn. Each zap spends `0.5 * 0.67^Conserved Magic` of a charge,
raises the wand's level (Wild Power) and, for a cursed wand, fires its curse.
The tracker buff of SPD is a `wild_magic` argument to the zap instead.
"""
from __future__ import annotations

import random
from typing import Any, List, Optional, Tuple

from app.engine.entities.player import Player
from app.engine.entities.talent_enum import Talent
from app.engine.entities.trinkets import WondrousResin, trinket_level
from app.engine.entities.wands import Wand
from app.engine.entities.wands.cursed_dispatcher import fire_cursed_wand
from app.engine.game.constants import (
    ACTOR_TICK,
    WILD_MAGIC_BASE_LEVEL_BONUS,
    WILD_MAGIC_BASE_MAX_LEVEL,
    WILD_MAGIC_BASE_WANDS,
    WILD_MAGIC_CONSERVED_FACTOR,
    WILD_MAGIC_COST,
    WILD_MAGIC_SHOT_CHARGE,
)
from app.engine.game.elemental_blast import staff_wand
from app.engine.game.mage_ability_base import MageArmorAbility, pts

NO_WANDS = "You have no wands to zap with!"
SELF_TARGET = "You can't target yourself!"


def wild_power_level(player: Player, lvl: int) -> int:
    """The Wild Power part of SPD `Wand.buffedLvl` while Wild Magic is active."""
    wild_power = pts(player, Talent.WILD_POWER)
    bonus = WILD_MAGIC_BASE_LEVEL_BONUS + wild_power
    if random.randrange(2) == 0:
        bonus += 1
    bonus //= 2
    max_level = WILD_MAGIC_BASE_MAX_LEVEL + wild_power
    if lvl < max_level:
        lvl = min(lvl + bonus, max_level)
    return lvl


def shot_charge(player: Player) -> float:
    return WILD_MAGIC_SHOT_CHARGE * WILD_MAGIC_CONSERVED_FACTOR ** pts(player, Talent.CONSERVED_MAGIC)


def pick_wands(player: Player) -> List[Wand]:
    """The wands to fire, in order: one shot each, then second and third shots."""
    staff_w = staff_wand(player)
    per_shot = shot_charge(player)
    fire_everything = pts(player, Talent.FIRE_EVERYTHING)
    wands = [w for w in player.belongings.all_items() if isinstance(w, Wand) and w is not staff_w]
    random.shuffle(wands)
    wands = [w for w in wands if not (w.charges < 1 and w.partial_charge < per_shot)]

    max_wands = WILD_MAGIC_BASE_WANDS + fire_everything
    if len(wands) < max_wands:
        seconds = list(wands)
        thirds = list(wands)
        for w in wands:
            total = w.charges + w.partial_charge
            if total < 2 * per_shot:
                seconds.remove(w)
            if total < 3 * per_shot or random.randrange(4) >= fire_everything:
                thirds.remove(w)
        random.shuffle(seconds)
        while seconds and len(wands) < max_wands:
            wands.append(seconds.pop(0))
        random.shuffle(thirds)
        while thirds and len(wands) < max_wands:
            wands.append(thirds.pop(0))
    random.shuffle(wands)
    return wands


class WildMagicArmorAbility(MageArmorAbility):
    """25% Charge: fire the Mage's wands at a target, several shots in one turn."""

    base_cost = WILD_MAGIC_COST

    def can_use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> Tuple[bool, Optional[str]]:
        ok, err = super().can_use(game, player, tx, ty)
        if not ok:
            return ok, err
        if tx is None or ty is None:
            return False, "Target position required"
        if (tx, ty) == (player.pos.x, player.pos.y):
            return False, SELF_TARGET
        return True, None

    def use(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> bool:
        ok, err = self.can_use(game, player, tx, ty)
        if not ok:
            return self.refuse(game, player, err)
        wands = pick_wands(player)
        if not wands:
            return self.refuse(game, player, NO_WANDS)
        self._spend(player)
        self._zap_all(game, player, wands, tx, ty)
        return True

    def perform(self, game: Any, player: Player, tx: Optional[int], ty: Optional[int]) -> None:
        self._zap_all(game, player, pick_wands(player), tx, ty)

    def _zap_all(self, game: Any, player: Player, wands: List[Wand], tx: int, ty: int) -> None:
        for wand in wands:
            if not player.is_alive:
                break
            self._zap(game, player, wand, tx, ty)
        if random.randrange(4) >= pts(player, Talent.CONSERVED_MAGIC):
            game.spend_hero(player, ACTOR_TICK)
        else:
            game.refund_hero_turn(player)

    def _zap(self, game: Any, player: Player, wand: Wand, tx: int, ty: int) -> None:
        wand._wild_magic = True
        try:
            game.perform_ranged_attack(player.id, wand.id, tx, ty, wild_magic=True)
            if not wand.cursed:
                extra = WondrousResin.extra_curse_effect_chance(trinket_level(player, "wondrous_resin"))
                if random.random() < extra:
                    fire_cursed_wand(game, player, wand, tx, ty, consume_charge=False, force_positive=True)
        finally:
            wand._wild_magic = False
        wand.partial_charge -= shot_charge(player)
        if wand.partial_charge < 0:
            wand.partial_charge += 1
            wand.charges -= 1
