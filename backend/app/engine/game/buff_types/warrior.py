# Copyright (C) 2026 ArtemNikov
#
"""Warrior buffs: Berserk, Combo, Hold Fast and the warrior talent trackers
(actors/buffs/Berserk.java, Combo.java, HoldFast.java, actors/hero/Talent.java).

Berserk, Combo and Hold Fast act once per hero turn (`player_turn`), so they
tick the same way in real-time and turn rooms."""

import math
import random
from dataclasses import dataclass
from typing import Optional, Tuple

from app.engine.entities.base import chebyshev_distance, normal_int_range
from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import (
    BERSERK_BASE_SHIELD,
    BERSERK_DAMAGE_FACTOR_CAP,
    BERSERK_LEVEL_RECOVER_START,
    BERSERK_MAX_POWER_PER_ENDLESS_RAGE,
    BERSERK_POWER_LOSS_BUFFER,
    BERSERK_SHIELD_DECAY_RATE,
    BERSERK_SHIELD_PER_ARMOR_LEVEL,
    BERSERK_SHIELD_PRIORITY,
    BERSERK_TURN_RECOVERY_START,
    BROKEN_SEAL_COOLDOWN_START,
    BROKEN_SEAL_NO_ENEMY_TURNS,
    SEAL_ACTIVATION_PRIORITY,
    SEAL_SHIELD,
    SEAL_SHIELD_PRIORITY,
    COMBO_KILL_TIME,
    COMBO_KILL_TIME_PER_CLEAVE,
    COMBO_MIN_TIME,
    COMBO_MOVE_COUNTS,
    BERSERK_MULT_PRIORITY,
    ENDURE_MULT_PRIORITY,
    ENDURE_TURNS,
    HOLD_FAST_DECAY_FACTOR,
    PERMANENT_BUFF_DURATION,
    STRIKING_WAVE_FULL_POWER_BONUS,
)
from app.engine.game.locked_floor import regen_on

NORMAL = "normal"
BERSERKING = "berserk"
RECOVERING = "recovering"


def java_round(value: float) -> int:
    """Java `Math.round`: halves round up."""
    return int(math.floor(value + 0.5))


def _pts(entity, talent: str) -> int:
    return entity.talents.points(talent)


def _tile(entity) -> Tuple[int, int]:
    return entity.pos.x, entity.pos.y


# --- Hold Fast ---------------------------------------------------------------

@dataclass(slots=True)
class HoldFastState:
    pos: Optional[Tuple[int, int]] = None


@register
class HoldFast(BuffType):
    key = "hold_fast"
    State = HoldFastState

    def player_turn(self, game, player, buff):
        if buff.state.pos != _tile(player):
            remove_buff(player.buffs, self.key)

    def dr_roll_bonus(self, entity, buff):
        if buff.state.pos == _tile(entity):
            pts = _pts(entity, Talent.HOLD_FAST)
            return normal_int_range(pts, 2 * pts)
        remove_buff(entity.buffs, self.key)
        return 0


def hold_fast_factor(entity) -> float:
    """SPD `HoldFast.buffDecayFactor`: how fast Barrier, Berserk, the seal
    shield and Combo wear off while the hero holds still."""
    buff = get_buff(entity.buffs, HoldFast.key)
    if buff is None:
        return 1.0
    if buff.state.pos == _tile(entity):
        return HOLD_FAST_DECAY_FACTOR[min(_pts(entity, Talent.HOLD_FAST), 3)]
    remove_buff(entity.buffs, HoldFast.key)
    return 1.0


def hold_fast_tick(entity) -> bool:
    """Whether a shield that wears off every turn ticks this turn: a fraction
    of the turns while Hold Fast slows it."""
    factor = hold_fast_factor(entity)
    return factor >= 1.0 or random.random() < factor


# --- Iron Stomach ------------------------------------------------------------

@register
class WarriorFoodImmunity(BuffType):
    key = "warrior_food_immunity"

    def incoming_damage(self, entity, buff, amount, split):
        pts = _pts(entity, Talent.IRON_STOMACH)
        if pts == 1:
            return java_round(amount / 4.0)
        if pts == 2:
            return 0
        return amount


# --- Lethal Momentum ---------------------------------------------------------

STRIKING_WAVE_TRACKER = "striking_wave_tracker"


@register
class StrikingWaveTracker(BuffType):
    """`Talent.StrikingWaveTracker` at +4: a Shockwave strike's weapon enchantment is 20% stronger."""

    key = STRIKING_WAVE_TRACKER

    def enchant_factor(self, attacker, buff, chance):
        return chance + STRIKING_WAVE_FULL_POWER_BONUS


@register
class LethalMomentumTracker(BuffType):
    key = "lethal_momentum_tracker"

    def attack_delay(self, entity, buff, delay):
        remove_buff(entity.buffs, self.key)
        return 0.0


# --- Berserk -----------------------------------------------------------------

@dataclass(slots=True)
class BerserkState:
    mode: str = NORMAL
    power: float = 0.0
    power_loss_buffer: int = 0
    level_recovery: float = 0.0
    turn_recovery: int = 0


def berserk_max_power(entity) -> float:
    return 1.0 + BERSERK_MAX_POWER_PER_ENDLESS_RAGE * _pts(entity, Talent.ENDLESS_RAGE)


def _armor_level(entity) -> int:
    armor = getattr(getattr(entity, "belongings", None), "armor", None)
    return armor.buffed_lvl() if armor is not None else 0


def _base_shield(entity) -> int:
    return BERSERK_BASE_SHIELD + BERSERK_SHIELD_PER_ARMOR_LEVEL * _armor_level(entity)


@register
class Berserk(BuffType):
    key = "berserk"
    State = BerserkState
    hook_priority = {"attack_mult": BERSERK_MULT_PRIORITY}

    def player_turn(self, game, player, buff):
        st = buff.state
        if st.mode == BERSERKING:
            self._decay_shield(player, st)
        elif st.mode == NORMAL:
            if st.power_loss_buffer > 0:
                st.power_loss_buffer -= 1
            else:
                gate = min(max(st.power, 0.1), 1.0)
                st.power -= gate * 0.05 * (player.hp / player.get_total_max_hp()) ** 2
                if st.power <= 0:
                    remove_buff(player.buffs, self.key)
        elif st.level_recovery == 0 and regen_on(player):
            st.turn_recovery -= 1
            if st.turn_recovery <= 0:
                st.turn_recovery = 0
                st.mode = NORMAL

    def _decay_shield(self, player, st) -> None:
        shielding = player.get_total_shield()
        if shielding > 0:
            dmg = math.ceil(shielding * BERSERK_SHIELD_DECAY_RATE) * hold_fast_factor(player)
            if random.random() < dmg % 1:
                dmg += 1
            player.process_shields(int(dmg))
            if player.get_total_shield() > 0:
                return
        st.mode = RECOVERING
        st.power = 0.0
        player.settle_death()

    def hit_taken(self, entity, buff, damage):
        st = buff.state
        if st.mode != NORMAL:
            return
        st.power = min(berserk_max_power(entity), st.power + (damage / entity.get_total_max_hp()) / 4.0)
        st.power_loss_buffer = BERSERK_POWER_LOSS_BUFFER

    def attack_mult(self, attacker, buff, dmg, defender):
        return int(dmg * min(BERSERK_DAMAGE_FACTOR_CAP, 1.0 + buff.state.power / 2.0))

    def enchant_factor(self, attacker, buff, chance):
        return chance + min(1.0, buff.state.power) * 0.15 * _pts(attacker, Talent.ENRAGED_CATALYST)

    def berserking(self, entity, buff):
        st = buff.state
        if (entity.hp <= 0 and st.mode == NORMAL and st.power >= 1.0
                and _pts(entity, Talent.DEATHLESS_FURY) > 0):
            start_berserking(entity, buff)
        return st.mode == BERSERKING and entity.get_total_shield() > 0

    def exp_gained(self, entity, buff, percent):
        st = buff.state
        if st.mode == RECOVERING and st.level_recovery > 0:
            st.level_recovery -= percent
            if st.level_recovery <= 0:
                st.level_recovery = 0
                if st.turn_recovery == 0:
                    st.mode = NORMAL


def current_shield_boost(entity, buff) -> int:
    """SPD `Berserk.currentShieldBoost`: scales 1/1.5/2/2.5/3x at 100/37/20/9/0%
    HP, and by the rage above 100% (Endless Rage), which also shortens the
    recovery."""
    st = buff.state
    multiplier = 1.0 + 2 * (1.0 - entity.hp / entity.get_total_max_hp()) ** 3
    if st.power > 1.0:
        multiplier *= st.power
        st.level_recovery *= 2.0 - st.power
        st.turn_recovery = int(st.turn_recovery * (2.0 - st.power))
    return java_round(_base_shield(entity) * multiplier)


def max_shield_boost(entity) -> int:
    return _base_shield(entity) * 3


def start_berserking(entity, buff) -> None:
    st = buff.state
    st.mode = BERSERKING
    if entity.hp > 0:
        st.turn_recovery = BERSERK_TURN_RECOVERY_START
        st.level_recovery = 0.0
    else:
        st.level_recovery = BERSERK_LEVEL_RECOVER_START - _pts(entity, Talent.DEATHLESS_FURY)
        st.turn_recovery = 0
    amount = current_shield_boost(entity, buff)
    shield = entity.get_shield(Berserk.key)
    if shield is None:
        entity.add_shield(Berserk.key, amount, priority=BERSERK_SHIELD_PRIORITY, decay=0)
    elif shield.amount <= amount:
        shield.amount = amount


def berserk_buff(entity):
    return get_buff(entity.buffs, Berserk.key)


# --- Combo -------------------------------------------------------------------

@dataclass(slots=True)
class ComboState:
    count: int = 0
    combo_time: float = 0.0
    initial_combo_time: float = COMBO_MIN_TIME
    clobber_used: bool = False
    parry_used: bool = False


@register
class Combo(BuffType):
    key = "combo"
    State = ComboState

    def player_turn(self, game, player, buff):
        st = buff.state
        st.combo_time -= hold_fast_factor(player)
        if st.combo_time <= 0:
            remove_buff(player.buffs, self.key)


def combo_buff(entity):
    return get_buff(entity.buffs, Combo.key)


def highest_combo_move(count: int) -> Optional[str]:
    best = None
    for move, req in COMBO_MOVE_COUNTS.items():
        if count >= req:
            best = move
    return best


def can_use_combo_move(buff, move: str) -> bool:
    st = buff.state
    if (move == "clobber" and st.clobber_used) or (move == "parry" and st.parry_used):
        return False
    return COMBO_MOVE_COUNTS[move] <= st.count


def combo_hit(game, player, enemy) -> None:
    """SPD `Combo.hit`: one more hit on the chain; killing blows (and fully
    healthy corrupted foes) extend it (Cleave)."""
    buff = combo_buff(player) or add_buff(player.buffs, Combo.key, PERMANENT_BUFF_DURATION)
    st = buff.state
    st.count += 1
    st.combo_time = max(st.combo_time, COMBO_MIN_TIME)
    corrupted = get_buff(enemy.buffs, "corruption") is not None and enemy.hp == enemy.max_hp
    if not enemy.is_alive or corrupted:
        st.combo_time = COMBO_KILL_TIME + COMBO_KILL_TIME_PER_CLEAVE * _pts(player, Talent.CLEAVE)
    st.initial_combo_time = st.combo_time
    game.add_event("COMBO_UPDATE", {"player": player.id, "count": st.count},
                   floor_id=player.floor_id, source_player_id=player.id)
    move = highest_combo_move(st.count)
    if move is not None and COMBO_MOVE_COUNTS[move] == st.count:
        game.add_event("COMBO_MOVE_UNLOCKED", {"player": player.id, "move": move},
                       floor_id=player.floor_id, source_player_id=player.id)


def combo_add_time(player, time: float) -> None:
    buff = combo_buff(player)
    if buff is not None:
        buff.state.combo_time += time


@dataclass(slots=True)
class ParryState:
    parried: bool = False


@register
class ComboParryTracker(BuffType):
    key = "combo_parry_tracker"
    State = ParryState

    def parry(self, defender, buff):
        buff.state.parried = True
        combo = combo_buff(defender)
        if (combo is None or combo.state.count < 9
                or _pts(defender, Talent.ENHANCED_COMBO) < 2):
            remove_buff(defender.buffs, self.key)
        return "parried"

    def on_detach(self, entity, buff):
        if not buff.state.parried:
            remove_buff(entity.buffs, Combo.key)


# --- Broken Seal -------------------------------------------------------------

@dataclass(slots=True)
class WarriorShieldState:
    cooldown: int = 0
    turns_since_enemies: float = 0.0
    initial_shield: int = 0


@register
class WarriorShield(BuffType):
    """SPD `BrokenSeal.WarriorShield`: a hit that leaves the hero at half HP or
    less raises the seal's shield, then the seal cools down. The shield rides
    in `hero.shields` under `SEAL_SHIELD`."""

    key = "warrior_shield"
    State = WarriorShieldState
    hook_priority = {"incoming_damage": SEAL_ACTIVATION_PRIORITY}

    def incoming_damage(self, entity, buff, amount, split):
        half = entity.get_total_max_hp() // 2
        if (amount > 0 and buff.state.cooldown <= 0
                and (entity.hp <= half or entity.hp + entity.get_total_shield() - amount <= half)):
            self._activate(entity, buff)
        return amount

    def _activate(self, entity, buff) -> None:
        st = buff.state
        max_shield = entity.get_broken_seal_max_shield()
        entity.add_shield(SEAL_SHIELD, max_shield, priority=SEAL_SHIELD_PRIORITY, decay=0)
        st.cooldown = max(0, st.cooldown + BROKEN_SEAL_COOLDOWN_START)
        st.turns_since_enemies = 0
        st.initial_shield = max_shield

    def player_turn(self, game, player, buff):
        st = buff.state
        if st.cooldown > 0 and regen_on(player):
            st.cooldown -= 1
        shield = player.get_shield(SEAL_SHIELD)
        if shield is not None and shield.amount > 0:
            if enemies_nearby(game, player) or combo_buff(player) is not None:
                st.turns_since_enemies = 0
            else:
                st.turns_since_enemies += hold_fast_factor(player)
                if st.turns_since_enemies >= BROKEN_SEAL_NO_ENEMY_TURNS:
                    if st.cooldown > 0:
                        left = shield.amount / max(1, st.initial_shield)
                        st.cooldown = max(0, int(st.cooldown - BROKEN_SEAL_COOLDOWN_START * (left / 2.0)))
                    player.shields.remove(shield)
        if (player.get_shield(SEAL_SHIELD) is None and player.get_broken_seal_max_shield() <= 0
                and st.cooldown == 0):
            remove_buff(player.buffs, self.key)


def enemies_nearby(game, player) -> bool:
    """SPD `hero.visibleEnemies()`: a hostile within the hero's sight."""
    floor = game._get_or_create_floor(player.floor_id)
    view = player.get_view_distance()
    return any(
        m.is_alive and m.faction != player.faction
        and chebyshev_distance(m.pos.x, m.pos.y, player.pos.x, player.pos.y) <= view
        for m in floor.mobs.values()
    )


def warrior_shield_buff(entity):
    return get_buff(entity.buffs, WarriorShield.key)


def affect_warrior_shield(entity):
    """`Buff.affect(hero, WarriorShield.class)`."""
    return warrior_shield_buff(entity) or add_buff(entity.buffs, WarriorShield.key, PERMANENT_BUFF_DURATION)


def reduce_seal_cooldown(player, percentage: float) -> None:
    """SPD `WarriorShield.reduceCooldown`."""
    st = affect_warrior_shield(player).state
    st.cooldown = max(st.cooldown - java_round(BROKEN_SEAL_COOLDOWN_START * percentage), -BROKEN_SEAL_COOLDOWN_START)


def lethal_defense(player) -> None:
    """Combo moves that kill refund the Broken Seal (Talent.LETHAL_DEFENSE)."""
    pts = _pts(player, Talent.LETHAL_DEFENSE)
    if pts > 0:
        reduce_seal_cooldown(player, pts / 3.0)


def combo_reach(player, count: int) -> int:
    """How far a combo move may leap to reach its target (Enhanced Combo +3)."""
    return 1 + count // 3 if _pts(player, Talent.ENHANCED_COMBO) >= 3 else 1


def clobber_enhanced(player, count: int) -> bool:
    """Clobber throws further and dazes (Enhanced Combo +1 at 7 hits)."""
    return _pts(player, Talent.ENHANCED_COMBO) >= 1 and count >= 7


def distance_to(player, target) -> int:
    return chebyshev_distance(player.pos.x, player.pos.y, target.pos.x, target.pos.y)


# --- Endure ------------------------------------------------------------------

@dataclass(slots=True)
class EndureState:
    enduring: bool = True
    turns_left: float = 0.0
    damage_bonus: int = 0
    hits_left: int = 0


@register
class EndureTracker(BuffType):
    """SPD `Endure.EndureTracker`: halve incoming damage while enduring, then
    pay the banked half back as bonus damage on the next hits."""

    key = "endure_tracker"
    State = EndureState
    hook_priority = {"attack_mult": ENDURE_MULT_PRIORITY}

    def on_attach(self, entity, buff):
        buff.state.turns_left = ENDURE_TURNS

    def _adjust_damage_taken(self, entity, buff, amount):
        """SPD `EndureTracker.adjustDamageTaken`."""
        st = buff.state
        if not st.enduring:
            return amount
        st.damage_bonus = int(st.damage_bonus + amount / 2)
        multi = 0.5 * 0.8 ** _pts(entity, Talent.SHRUG_IT_OFF)
        return java_round(amount * multi)

    def attack_taken(self, defender, buff, dmg):
        return self._adjust_damage_taken(defender, buff, dmg)

    def incoming_damage(self, entity, buff, amount, split):
        """`Hero.damage`: only damage that is no Char attack, which `Char.attack` already reduced."""
        if entity._hit_by_attack:
            return amount
        return self._adjust_damage_taken(entity, buff, amount)

    def player_turn(self, game, player, buff):
        st = buff.state
        if st.enduring:
            st.turns_left -= 1
            if st.turns_left <= 0:
                self._end_enduring(game, player, buff)

    def _end_enduring(self, game, player, buff) -> None:
        st = buff.state
        st.enduring = False
        st.damage_bonus = int(st.damage_bonus * (1.0 + 0.15 * _pts(player, Talent.SUSTAINED_RETRIBUTION)))
        floor = game._get_or_create_floor(player.floor_id)
        nearby = sum(1 for m in floor.mobs.values()
                     if m.is_alive and m.faction != player.faction and distance_to(player, m) <= 2)
        st.damage_bonus = int(st.damage_bonus * (1.0 + nearby * 0.05 * _pts(player, Talent.EVEN_THE_ODDS)))
        st.hits_left = 1 + _pts(player, Talent.SUSTAINED_RETRIBUTION)
        st.damage_bonus //= st.hits_left
        if st.damage_bonus <= 0:
            remove_buff(player.buffs, self.key)

    def attack_mult(self, attacker, buff, dmg, defender):
        st = buff.state
        if st.enduring:
            return dmg
        bonus = st.damage_bonus
        st.hits_left -= 1
        if st.hits_left <= 0:
            remove_buff(attacker.buffs, self.key)
        return dmg + bonus
