# Copyright (C) 2026 ArtemNikov
#
"""Mage buffs and the Warlock's Soul Mark (actors/buffs/WandEmpower.java,
ScrollEmpower.java, SoulMark.java, actors/hero/Talent.java trackers,
actors/mobs/Mob.java)."""

import math
import random
from dataclasses import dataclass, field
from typing import Dict, Optional

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    EMPOWERED_STRIKE_PROC_PER_LEVEL,
    NECROMANCERS_MINIONS_CHANCE,
    NECROMANCERS_MINIONS_RANKS,
    PERMANENT_BUFF_DURATION,
    SOUL_EATER_LOOT_ROLLS,
    SOUL_EATER_MAX_LEVEL_MARGIN,
    SOUL_EATER_RANKS,
    SOUL_MARK_BASE_CHANCE,
    SOUL_MARK_CHANCE_OFFSET,
    SOUL_MARK_DURATION,
    SOUL_MARK_HEAL_FRACTION,
    SOUL_SIPHON_RANKS,
)


def _pts(entity, talent: str) -> int:
    return entity.talents.points(talent)


# --- Wand Empower / Scroll Empower -------------------------------------------

@dataclass(slots=True)
class WandEmpowerState:
    dmg_boost: int = 0


@register
class WandEmpower(BuffType):
    """SPD `WandEmpower`: bonus damage on the next `level` damage-wand zaps."""

    key = "wand_empower"
    State = WandEmpowerState


def empower_wands(hero, dmg: int, shots: int) -> None:
    """`Buff.affect(hero, WandEmpower.class).set(dmg, shots)`."""
    buff = add_buff(hero.buffs, WandEmpower.key, PERMANENT_BUFF_DURATION, level=shots, stack_mode="extend")
    buff.state.dmg_boost = dmg


def wand_empower_roll(hero) -> int:
    """SPD `DamageWand.damageRoll`: the bonus damage of this zap; spends a shot."""
    buff = get_buff(hero.buffs, WandEmpower.key)
    if buff is None:
        return 0
    boost = buff.state.dmg_boost
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(hero.buffs, WandEmpower.key)
    return boost


@register
class ScrollEmpower(BuffType):
    """SPD `ScrollEmpower`: `level` zaps cast at +2 wand level."""

    key = "scroll_empower"


def empower_scroll(hero, left: int) -> None:
    add_buff(hero.buffs, ScrollEmpower.key, PERMANENT_BUFF_DURATION, level=left, stack_mode="extend")


def use_scroll_empower(hero) -> None:
    """SPD `ScrollEmpower.use`."""
    buff = get_buff(hero.buffs, ScrollEmpower.key)
    if buff is None:
        return
    buff.level -= 1
    if buff.level <= 0:
        remove_buff(hero.buffs, ScrollEmpower.key)


# --- Empowered Strike ----------------------------------------------------------

@register
class EmpoweredStrikeTracker(BuffType):
    """SPD `Talent.EmpoweredStrikeTracker`: the next staff hit is empowered."""

    key = "empowered_strike_tracker"


def proc_chance_multiplier(attacker) -> float:
    """SPD `Wand.procChanceMultiplier`."""
    if get_buff(attacker.buffs, EmpoweredStrikeTracker.key) is None:
        return 1.0
    return 1.0 + _pts(attacker, Talent.EMPOWERED_STRIKE) * EMPOWERED_STRIKE_PROC_PER_LEVEL


# --- Arcane Vision ---------------------------------------------------------------

@dataclass(slots=True)
class CharAwarenessState:
    turns_left: Dict[str, float] = field(default_factory=dict)


@register
class CharAwareness(BuffType):
    """SPD `TalismanOfForesight.CharAwareness`: the marked characters stay in
    sight for a while (one buff per character there)."""

    key = "char_awareness"
    State = CharAwarenessState

    def player_turn(self, game, player, buff):
        left = buff.state.turns_left
        for char_id in list(left):
            left[char_id] -= 1.0
            if left[char_id] <= 0:
                del left[char_id]
        if not left:
            remove_buff(player.buffs, self.key)


def aware_of(hero, char_id: str, turns: float) -> None:
    """`Buff.append(hero, CharAwareness.class, turns).charID = char_id`."""
    buff = add_buff(hero.buffs, CharAwareness.key, PERMANENT_BUFF_DURATION, stack_mode="extend")
    left = buff.state.turns_left
    left[char_id] = max(left.get(char_id, 0.0), turns)


def aware_char_ids(hero):
    buff = get_buff(hero.buffs, CharAwareness.key)
    return buff.state.turns_left.keys() if buff is not None else ()


# --- Soul Mark -------------------------------------------------------------------

def _shielding(mob) -> int:
    return mob.get_total_shield() if hasattr(mob, "get_total_shield") else sum(s.amount for s in mob.shields)


def _marker(game, buff):
    marker = game.players.get(buff.source_id) if game is not None and buff.source_id else None
    return marker if marker is not None and marker.is_alive else None


@register
class SoulMark(BuffType):
    """SPD `SoulMark`: damage dealt to the marked mob restores the marking
    Warlock's satiety and health (the effect lives in `Mob.defenseProc`)."""

    key = "soul_mark"
    state_effect = "marked"

    def mob_defense_proc(self, entity, buff, game, attacker, damage):
        marker = _marker(game, buff)
        if marker is None:
            return
        restoration = min(damage, entity.hp + _shielding(entity))
        if attacker is not marker:
            restoration = java_round(
                restoration * SOUL_MARK_HEAL_FRACTION * _pts(marker, Talent.SOUL_SIPHON) / SOUL_SIPHON_RANKS)
        if restoration <= 0:
            return
        marker.hunger = max(0.0, marker.hunger - restoration * _pts(marker, Talent.SOUL_EATER) / SOUL_EATER_RANKS)
        if marker.hp < marker.get_total_max_hp():
            heal = math.ceil(restoration * SOUL_MARK_HEAL_FRACTION)
            marker.hp = min(marker.get_total_max_hp(), marker.hp + heal)
            game.add_event(
                "HEAL",
                {"target": marker.id, "amount": heal, "x": marker.pos.x, "y": marker.pos.y},
                floor_id=marker.floor_id,
            )


def mark_target(hero, target, duration: float) -> None:
    """`SoulMark.prolong(target, SoulMark.class, duration)`, owned by `hero`."""
    buff = add_buff(target.buffs, SoulMark.key, duration, stack_mode="extend")
    if buff is not None:
        buff.source_id = hero.id


def try_soul_mark(hero, target, wand_level: int, charges_used: int) -> None:
    """SPD `Wand.wandProc`: a Warlock's zap may mark what it hits."""
    exponent = wand_level * charges_used + 1
    if random.random() > SOUL_MARK_BASE_CHANCE ** exponent - SOUL_MARK_CHANCE_OFFSET:
        mark_target(hero, target, SOUL_MARK_DURATION + wand_level)


def soul_mark_died(game, mob, floor, floor_id: int) -> None:
    """A Soul-Marked mob died: Soul Eater (`Mob.rollToDropLoot`) and
    Necromancer's Minions (`Mob.die`) pay out to its marker."""
    buff = get_buff(mob.buffs, SoulMark.key)
    if buff is None:
        return
    marker = _marker(game, buff)
    if marker is None:
        return
    from app.engine.entities.base import Faction
    from app.engine.entities.mobs import Wraith
    if (mob.faction == Faction.DUNGEON
            and marker.level <= mob.max_lvl + SOUL_EATER_MAX_LEVEL_MARGIN
            and random.randrange(SOUL_EATER_LOOT_ROLLS) < _pts(marker, Talent.SOUL_EATER)):
        marker.talents.fire("on_food_eaten", game, None)
    if (not isinstance(mob, Wraith)
            and random.random() < NECROMANCERS_MINIONS_CHANCE * _pts(marker, Talent.NECROMANCERS_MINIONS)
            / NECROMANCERS_MINIONS_RANKS):
        _raise_corrupted_wraith(game, marker, mob, floor, floor_id)


def _raise_corrupted_wraith(game, marker, mob, floor, floor_id: int) -> Optional[object]:
    """SPD `Wraith.spawnAt` plus `Buff.affect(w, Corruption.class)`."""
    from app.engine.entities.base import Faction
    from app.engine.entities.mobs import Wraith
    from app.engine.game.world import _free_neighbour_cells, _spawn_mob_at

    cell = (mob.pos.x, mob.pos.y)
    occupied = any(m.is_alive and (m.pos.x, m.pos.y) == cell for m in floor.mobs.values()) or any(
        p.is_alive and (p.pos.x, p.pos.y) == cell for p in game._players_on_floor(floor_id))
    if occupied:
        candidates = _free_neighbour_cells(floor, *cell)
        if not candidates:
            return None
        cell = random.choice(candidates)
    wraith = _spawn_mob_at(game, floor, floor_id, Wraith, cell[0], cell[1],
                           faction=Faction.PLAYER, ai_state="hunting", owner_id=marker.id)
    level = game.scaling_depth(floor_id)
    wraith.attack_skill = 10 + level
    wraith.defense_skill = wraith.attack_skill * 5
    wraith.damage_min = 1 + level // 2
    wraith.damage_max = 2 + level
    wraith.add_buff("corruption", duration=PERMANENT_BUFF_DURATION, level=1)
    game.add_event("PLAY_SOUND", {"sound": "CURSED", "x": cell[0], "y": cell[1]}, floor_id=floor_id)
    return wraith
