# Copyright (C) 2026 ArtemNikov
#
"""Rogue buffs: Preparation, Momentum, Cloak of Shadows (stealth and
recharge), Death Mark and the rogue talent trackers
(actors/buffs/Preparation.java, Momentum.java, items/artifacts/CloakOfShadows.java,
actors/hero/abilities/rogue/DeathMark.java, actors/hero/Talent.java).

Each acts once per hero turn (`player_turn`), so it ticks the same way in
real-time and turn rooms."""

import math
from dataclasses import dataclass
from typing import Optional

from app.engine.entities.base import Faction, is_boss_or_miniboss
from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.items.artifacts import CloakOfShadows, gain_artifact_exp
from app.engine.entities.rings.rings import energy_artifact_multiplier
from app.engine.entities.talent_enum import Subclass, Talent
from app.engine.game.charm import inc_barrier, set_barrier
from app.engine.game.constants import (
    BOUNTY_HUNTER_BASE_BONUS,
    CLOAK_EXP_PER_CHARGE,
    CLOAK_RECHARGE_BASE_TURNS,
    CLOAK_TURNS_PER_CHARGE,
    DEATH_MARK_DAMAGE_MULTIPLIER,
    DEATH_MARK_DURATION,
    DEATHLY_DURABILITY_RATIO,
    MOMENTUM_COOLDOWN_BASE,
    MOMENTUM_COOLDOWN_PER_STACK,
    MOMENTUM_DECAY_RATIO,
    MOMENTUM_FREERUN_SPEED_MULT,
    MOMENTUM_FREERUN_TURNS_PER_STACK,
    MOMENTUM_MAX_STACKS,
    MOMENTUM_SPEEDY_STEALTH_STACKS,
    PERMANENT_BUFF_DURATION,
    PROJECTILE_MOMENTUM_ACCURACY_PER_POINT,
    PROJECTILE_MOMENTUM_DAMAGE_PER_POINT,
    PROTECTIVE_SHADOWS_BARRIER_STEP,
    UNEQUIPPED_CLOAK_RECHARGE_BASE,
)
from app.engine.game.locked_floor import regen_on
from app.engine.systems.rogue_prep import (
    PREP_BOSS_KO_DIVISOR,
    prep_blink_range,
    prep_damage_bonus,
    prep_damage_rolls,
    prep_ko_threshold,
    prep_level,
)

PREPARATION = "preparation"
MOMENTUM = "momentum"
CLOAK_STEALTH = "cloak_stealth"
CLOAK_RECHARGE = "cloak_recharge"
PROTECTIVE_SHADOWS_TRACKER = "protective_shadows_tracker"
SUCKER_PUNCH_TRACKER = "sucker_punch_tracker"
BOUNTY_HUNTER_TRACKER = "bounty_hunter_tracker"
CACHED_RATIONS_DROPPED = "cached_rations_dropped"
DEATH_MARK = "death_mark"
DOUBLE_MARK_TRACKER = "double_mark_tracker"
PREPARATION_TURN_PRIORITY = 1


def _pts(entity, talent: str) -> int:
    return entity.talents.points(talent)


def _java_round(value: float) -> int:
    return int(math.floor(value + 0.5))


def _is_hero(entity) -> bool:
    return hasattr(entity, "talents") and hasattr(entity, "belongings")


def find_cloak(entity) -> Optional[CloakOfShadows]:
    """The Cloak of Shadows the hero carries, equipped or not."""
    belongings = getattr(entity, "belongings", None)
    if belongings is None:
        return None
    return next((i for i in belongings.all_items() if isinstance(i, CloakOfShadows)), None)


# --- Preparation -----------------------------------------------------------

@dataclass(slots=True)
class PreparationState:
    turns_invis: int = 0


@register
class Preparation(BuffType):
    """Assassin: the longer the hero stays invisible, the harder the first
    blow. It acts after the invisibility buffs so those settle first."""

    key = PREPARATION
    State = PreparationState
    hook_priority = {"player_turn": PREPARATION_TURN_PRIORITY}

    def player_turn(self, game, player, buff):
        if player.invisible > 0:
            buff.state.turns_invis += 1
        else:
            remove_buff(player.buffs, self.key)

    def attack_damage_roll(self, attacker, buff, dmg, reroll):
        """`Preparation.damageRoll`: the best of several rolls, boosted."""
        level = prep_level(buff.state.turns_invis)
        for _ in range(prep_damage_rolls(level) - 1):
            dmg = max(dmg, reroll())
        if _is_hero(attacker) and _pts(attacker, Talent.BOUNTY_HUNTER) > 0:
            tracker = add_buff(attacker.buffs, BOUNTY_HUNTER_TRACKER, 0.0, stack_mode="extend")
            tracker.state.attack_level = level
        return _java_round(dmg * (1.0 + prep_damage_bonus(level)))

    def attack_ko(self, attacker, buff, defender):
        """`Preparation.canKO`: a wounded enough foe is finished off."""
        level = prep_level(buff.state.turns_invis)
        threshold = prep_ko_threshold(level, _pts(attacker, Talent.ENHANCED_LETHALITY))
        if is_boss_or_miniboss(defender):
            threshold /= PREP_BOSS_KO_DIVISOR
        return defender.hp / max(defender.max_hp, 1) < threshold


def preparation_level(entity) -> Optional[int]:
    """`Preparation.attackLevel() - 1`, or None without the buff."""
    buff = get_buff(entity.buffs, PREPARATION)
    return None if buff is None else prep_level(buff.state.turns_invis)


def preparation_turns(entity) -> int:
    buff = get_buff(entity.buffs, PREPARATION)
    return 0 if buff is None else buff.state.turns_invis


def preparation_blink_distance(entity) -> int:
    level = preparation_level(entity)
    return 0 if level is None else prep_blink_range(level, _pts(entity, Talent.ASSASSINS_REACH))


@dataclass(slots=True)
class BountyHunterState:
    attack_level: int = 0


@register
class BountyHunterTracker(BuffType):
    """A Preparation attack landed: kills made before the hero's next turn
    drop loot more often (`Mob.lootChance`)."""

    key = BOUNTY_HUNTER_TRACKER
    State = BountyHunterState

    def loot_chance(self, entity, buff, bonus):
        pts = _pts(entity, Talent.BOUNTY_HUNTER)
        return bonus + BOUNTY_HUNTER_BASE_BONUS * (2 ** buff.state.attack_level) * pts


# --- Invisibility followers -------------------------------------------------

def attach_invisibility_followers(entity) -> None:
    """`Invisibility.attachTo`: the Assassin starts Preparation and a hero with
    Protective Shadows starts its barrier tracker."""
    if not _is_hero(entity):
        return
    if entity.subclass_info.subclass == Subclass.ASSASSIN:
        add_buff(entity.buffs, PREPARATION, PERMANENT_BUFF_DURATION, stack_mode="extend")
    if _pts(entity, Talent.PROTECTIVE_SHADOWS) > 0:
        add_buff(entity.buffs, PROTECTIVE_SHADOWS_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")


def dispel_invisibility(entity) -> None:
    """`Invisibility.dispel`: every form of invisibility ends, the cloak
    paying for its running charge, and Preparation is lost."""
    remove_buff(entity.buffs, "invisibility")
    remove_buff(entity.buffs, "shadows")
    stealth = get_buff(entity.buffs, CLOAK_STEALTH)
    if stealth is not None:
        cloak = find_cloak(entity)
        if cloak is not None and stealth.state.turns_to_cost <= 0 and cloak.charge > 0:
            cloak.charge -= 1
        remove_buff(entity.buffs, CLOAK_STEALTH)
    remove_buff(entity.buffs, PREPARATION)
    guard = get_buff(entity.buffs, "guard_tracker")
    if guard is not None and guard.state.has_blocked:
        remove_buff(entity.buffs, "guard_tracker")


@dataclass(slots=True)
class ProtectiveShadowsState:
    barrier_inc: float = PROTECTIVE_SHADOWS_BARRIER_STEP


@register
class ProtectiveShadowsTracker(BuffType):
    """Invisible with Protective Shadows: a barrier that regrows (to 3/5)."""

    key = PROTECTIVE_SHADOWS_TRACKER
    State = ProtectiveShadowsState

    def player_turn(self, game, player, buff):
        pts = _pts(player, Talent.PROTECTIVE_SHADOWS)
        if pts <= 0 or player.invisible <= 0:
            remove_buff(player.buffs, self.key)
            return
        shield = player.get_shield("barrier")
        if (shield.amount if shield is not None else 0) < 1 + 2 * pts:
            buff.state.barrier_inc += PROTECTIVE_SHADOWS_BARRIER_STEP * pts
        if buff.state.barrier_inc >= 1:
            buff.state.barrier_inc = 0
            inc_barrier(player, 1)
        else:
            inc_barrier(player, 0)


@register
class SuckerPunchTracker(BuffType):
    """An enemy already hit by Sucker Punch."""

    key = SUCKER_PUNCH_TRACKER


@dataclass(slots=True)
class CounterState:
    count: int = 0


@register
class CachedRationsDropped(BuffType):
    """`Talent.CachedRationsDropped`: a counter of the rations the hero's
    levels have dropped (`CounterBuff.countUp(2)` per ration)."""

    key = CACHED_RATIONS_DROPPED
    State = CounterState


def cached_rations_points(player) -> int:
    return _pts(player, Talent.CACHED_RATIONS)


def cached_rations_dropped(player) -> int:
    buff = get_buff(player.buffs, CACHED_RATIONS_DROPPED)
    return 0 if buff is None else buff.state.count


def cached_rations_count_up(player, amount: int) -> None:
    buff = add_buff(player.buffs, CACHED_RATIONS_DROPPED, PERMANENT_BUFF_DURATION, stack_mode="extend")
    buff.state.count += amount


# --- Momentum --------------------------------------------------------------

@dataclass(slots=True)
class MomentumState:
    stacks: int = 0
    freerun_turns: int = 0
    freerun_cooldown: int = 0
    moved_last_turn: bool = True

    @property
    def freerunning(self) -> bool:
        return self.freerun_turns > 0


@register
class Momentum(BuffType):
    key = MOMENTUM
    State = MomentumState

    def player_turn(self, game, player, buff):
        state = buff.state
        speedy = _pts(player, Talent.SPEEDY_STEALTH)
        if state.freerun_cooldown > 0:
            state.freerun_cooldown -= 1
        if (state.freerun_cooldown == 0 and not state.freerunning
                and player.invisible > 0 and speedy >= 1):
            state.stacks = min(state.stacks + MOMENTUM_SPEEDY_STEALTH_STACKS, MOMENTUM_MAX_STACKS)
            state.moved_last_turn = True
        if state.freerun_turns > 0:
            if player.invisible == 0 or speedy < 2:
                state.freerun_turns -= 1
        elif not state.moved_last_turn:
            state.stacks = max(0, min(state.stacks - 1, _java_round(state.stacks * MOMENTUM_DECAY_RATIO)))
        state.moved_last_turn = False

    def speed_factor(self, entity, buff):
        if buff.state.freerunning:
            return MOMENTUM_FREERUN_SPEED_MULT
        if entity.invisible > 0 and _pts(entity, Talent.SPEEDY_STEALTH) == 3:
            return MOMENTUM_FREERUN_SPEED_MULT
        return 1.0

    def accuracy(self, attacker, buff, acc, ranged):
        if ranged and buff.state.freerunning:
            return int(acc * (1.0 + PROJECTILE_MOMENTUM_ACCURACY_PER_POINT * _pts(attacker, Talent.PROJECTILE_MOMENTUM)))
        return acc

    def missile_damage_roll(self, attacker, buff, dmg):
        if buff.state.freerunning:
            return _java_round(dmg * (1.0 + PROJECTILE_MOMENTUM_DAMAGE_PER_POINT * _pts(attacker, Talent.PROJECTILE_MOMENTUM)))
        return dmg

    def armor_evasion(self, entity, buff, evasion, excess_strength):
        if buff.state.freerun_turns > 0:
            return evasion + entity.level // 2 + excess_strength * _pts(entity, Talent.EVASIVE_ARMOR)
        return evasion


def gain_momentum_stack(player) -> None:
    """`Momentum.gainStack`: a step builds a stack unless the hero is
    freerunning or resting."""
    buff = add_buff(player.buffs, MOMENTUM, PERMANENT_BUFF_DURATION, stack_mode="extend")
    state = buff.state
    state.moved_last_turn = True
    if state.freerun_cooldown <= 0 and not state.freerunning:
        state.stacks = min(state.stacks + 1, MOMENTUM_MAX_STACKS)


def activate_momentum(player) -> bool:
    """`Momentum.doAction`: spend the stacks on a burst of freerunning."""
    buff = get_buff(player.buffs, MOMENTUM)
    if buff is None or buff.state.stacks <= 0 or buff.state.freerunning:
        return False
    state = buff.state
    state.freerun_turns = MOMENTUM_FREERUN_TURNS_PER_STACK * state.stacks
    state.freerun_cooldown = MOMENTUM_COOLDOWN_BASE + MOMENTUM_COOLDOWN_PER_STACK * state.stacks
    state.stacks = 0
    return True


def is_freerunning(entity) -> bool:
    buff = get_buff(entity.buffs, MOMENTUM)
    return buff is not None and buff.state.freerunning


# --- Cloak of Shadows --------------------------------------------------------

def can_use_cloak(player, cloak: CloakOfShadows) -> bool:
    return player.belongings.is_equipped(cloak.id) or _pts(player, Talent.LIGHT_CLOAK) > 0


@dataclass(slots=True)
class CloakStealthState:
    turns_to_cost: int = 0


class _Invisible(BuffType):
    def on_attach(self, entity, buff):
        entity.invisible += 1
        attach_invisibility_followers(entity)

    def on_detach(self, entity, buff):
        entity.invisible = max(0, entity.invisible - 1)


@register
class CloakStealth(_Invisible):
    """`CloakOfShadows.cloakStealth`: invisible, one charge per four turns
    (the first as soon as it starts)."""

    key = CLOAK_STEALTH
    State = CloakStealthState

    def player_turn(self, game, player, buff):
        cloak = find_cloak(player)
        if cloak is None or not can_use_cloak(player, cloak):
            remove_buff(player.buffs, self.key)
            return
        state = buff.state
        state.turns_to_cost -= 1
        if state.turns_to_cost > 0:
            return
        cloak.charge -= 1
        if cloak.charge < 0:
            cloak.charge = 0
            remove_buff(player.buffs, self.key)
            game.add_event("MESSAGE", {"text": "Your cloak has run out of charge.", "color": "warning"},
                           player_id=player.id)
            from app.engine.game.boss_targets import interrupt
            interrupt(game, player)
            return
        gain_artifact_exp(cloak, _cloak_exp(player, cloak))
        state.turns_to_cost = CLOAK_TURNS_PER_CHARGE


def _cloak_exp(player, cloak: CloakOfShadows) -> int:
    """The experience a paid charge gives, by how far the hero's level is
    ahead of the cloak's (1 + 2 per cloak level)."""
    diff = player.level - (1 + cloak.level * 2)
    if cloak.level >= 7:
        diff -= cloak.level - 6
    if diff >= 0:
        return _java_round(CLOAK_EXP_PER_CHARGE * 1.1 ** diff)
    return _java_round(CLOAK_EXP_PER_CHARGE * 0.75 ** -diff)


def cloak_stealth_turns_to_cost(entity) -> Optional[int]:
    buff = get_buff(entity.buffs, CLOAK_STEALTH)
    return None if buff is None else buff.state.turns_to_cost


@register
class CloakRecharge(BuffType):
    """`CloakOfShadows.cloakRecharge`: the cloak charges while the hero is
    not hiding, slower the fuller it is, and unequipped only with Light Cloak."""

    key = CLOAK_RECHARGE

    def player_turn(self, game, player, buff):
        cloak = find_cloak(player)
        if cloak is None:
            return
        if cloak.charge >= cloak.charge_cap or cloak.cursed or player.has_buff("magic_immune"):
            cloak.partial_charge = 0.0
            return
        if not player.has_buff(CLOAK_STEALTH) and regen_on(player):
            missing = cloak.charge_cap - cloak.charge
            if cloak.level > 7:
                missing += 5 * (cloak.level - 7) / 3.0
            gain = energy_artifact_multiplier(player) / (CLOAK_RECHARGE_BASE_TURNS - missing)
            if not player.belongings.is_equipped(cloak.id):
                gain *= player.talents.fold("unequipped_recharge", UNEQUIPPED_CLOAK_RECHARGE_BASE, cloak)
            cloak.partial_charge += gain
        while cloak.partial_charge >= 1:
            cloak.charge += 1
            cloak.partial_charge -= 1
            if cloak.charge == cloak.charge_cap:
                cloak.partial_charge = 0.0


def ensure_cloak_recharge(player) -> None:
    """`Artifact.activate`: a hero carrying a cloak has its recharge buff."""
    if not player.has_buff(CLOAK_RECHARGE) and find_cloak(player) is not None:
        add_buff(player.buffs, CLOAK_RECHARGE, PERMANENT_BUFF_DURATION)


# --- Death Mark ------------------------------------------------------------

@dataclass(slots=True)
class DeathMarkState:
    initial_hp: int = 0
    caster: object = None
    reaped: bool = False


@register
class DeathMark(BuffType):
    """`DeathMarkTracker`: +25% damage taken; the mark keeps its victim
    standing at 0 HP until it runs out, then kills it."""

    key = DEATH_MARK
    State = DeathMarkState

    def damage_taken_mult(self, defender, buff, dmg):
        if defender.faction == Faction.PLAYER:
            return dmg
        return int(dmg * DEATH_MARK_DAMAGE_MULTIPLIER)

    def deathmarked(self, entity, buff):
        return True

    def mob_act(self, game, mob, buff, floor, floor_id):
        """`Char.damage`: a marked foe at 0 HP triggers Fear the Reaper."""
        state = buff.state
        if mob.hp > 0 or state.reaped or state.caster is None:
            return
        state.reaped = True
        state.caster.talents.fire("on_death_mark_kill", game, mob, floor, floor_id)

    def expire_mob(self, game, mob, buff, floor, floor_id):
        """`DeathMarkTracker.detach`: a victim left at 0 HP dies and the
        caster is shielded by Deathly Durability."""
        if not mob.is_alive or mob.hp > 0:
            return False
        caster = buff.state.caster
        mob.is_alive = False
        if caster is not None and mob.faction != caster.faction:
            shield = _java_round(buff.state.initial_hp * DEATHLY_DURABILITY_RATIO * _pts(caster, Talent.DEATHLY_DURABILITY))
            if shield > 0:
                set_barrier(caster, shield)
                game.add_event("SHIELD", {"player": caster.id, "amount": shield},
                               floor_id=floor_id, source_player_id=caster.id)
        if caster is not None:
            game._finish_kill(caster, mob, floor, floor_id)
        else:
            game.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
            game.handle_mob_death(mob, floor, floor_id)
        return True


def mark_for_death(mob, caster) -> None:
    """`Buff.affect(ch, DeathMarkTracker.class, DURATION).setInitialHP(ch.HP)`."""
    buff = add_buff(mob.buffs, DEATH_MARK, DEATH_MARK_DURATION, stack_mode="stack")
    buff.source_id = caster.id
    buff.state.caster = caster
    buff.state.initial_hp = max(buff.state.initial_hp, mob.hp)


@register
class DoubleMarkTracker(BuffType):
    """A Death Mark was cast this instant: the next costs less."""

    key = DOUBLE_MARK_TRACKER
