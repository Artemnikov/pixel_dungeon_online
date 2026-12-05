# Copyright (C) 2026 ArtemNikov
#
"""Duelist buffs: the weapon Charger, Monk Energy and the Duelist talent and
ability trackers (items/weapon/melee/MeleeWeapon.java `Charger`,
actors/buffs/MonkEnergy.java, actors/hero/Talent.java).

Each acts once per hero turn (`player_turn`), so it ticks the same way in
real-time and turn rooms."""

import math
from dataclasses import dataclass
from typing import Any, Optional

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import add_buff, get_buff, has_buff, remove_buff
from app.engine.entities.talent_enum import Subclass, Talent
from app.engine.game.constants import (
    BRAWLERS_STANCE_MIN_TURNS,
    CHAMPION_CHARGER_CAP_BASE,
    CHAMPION_CHARGER_CAP_MAX,
    CHARGER_BRAWLERS_STANCE_REGEN_FACTOR,
    CHARGER_CAP_BASE,
    CHARGER_CAP_LEVELS_PER_CHARGE,
    CHARGER_CAP_MAX,
    CHARGER_CHAMPION_REGEN_FACTOR,
    CHARGER_SLOWEST_TURNS_PER_CHARGE,
    CHARGER_START_CHARGES,
    COMBINED_ENERGY_WINDOW,
    COMBINED_LETHALITY_HP_FRACTION,
    CHARGER_TURNS_PER_CHARGE_LOST_PER_MISSING,
    LIQUID_AGILITY_TRIPLE,
    MONK_ENERGY_BOSS,
    MONK_ENERGY_CAP_BASE,
    MONK_ENERGY_CAP_MIN,
    MONK_ENERGY_MINIBOSS,
    MONK_ENERGY_SMALL,
    MONK_ENERGY_STANDARD,
    MONK_EMPOWER_BASE,
    MONK_EMPOWER_PER_POINT,
    MONK_MEDITATE_RECHARGE,
    MONK_MEDITATE_RESISTANCE,
    PERMANENT_BUFF_DURATION,
    PRECISE_ASSAULT_ACCURACY,
    UNENCUMBERED_SPIRIT_TIER_BONUS,
    WEAPON_RECHARGING_BASE_TURNS,
    WEAPON_RECHARGING_TURNS_PER_POINT,
)
from app.engine.game.locked_floor import regen_on

CHARGER = "weapon_charger"
MONK_ENERGY = "monk_energy"
BRAWLERS_STANCE = "brawlers_stance"
PATIENT_STRIKE_TRACKER = "patient_strike_tracker"
SWIFT_EQUIP_COOLDOWN = "swift_equip_cooldown"
LIQUID_AGILITY_EVASION = "liquid_agility_evasion"
LIQUID_AGILITY_ACCURACY = "liquid_agility_accuracy"
PRECISE_ASSAULT_TRACKER = "precise_assault_tracker"
DEADLY_FOLLOWUP_TRACKER = "deadly_followup_tracker"
VARIED_CHARGE_TRACKER = "varied_charge_tracker"
COMBINED_LETHALITY_TRACKER = "combined_lethality_ability_tracker"
COMBINED_ENERGY_TRACKER = "combined_energy_ability_tracker"
COUNTER_ABILITY_TRACKER = "counter_ability_tracker"
AGGRESSIVE_BARRIER_COOLDOWN = "aggressive_barrier_cooldown"
LETHAL_HASTE_COOLDOWN = "lethal_haste_cooldown"
FOCUS = "focus_parry_buff"
MEDITATE_RESISTANCE = "meditate_resistance"
MEDITATE_RECHARGE_DELAY = "meditate_recharge_delay"
UNARMED_ABILITY_TRACKER = "unarmed_ability_tracker"
FLURRY_EMPOWER_TRACKER = "flurry_empower_tracker"
FLURRY_COOLDOWN_TRACKER = "flurry_cooldown_tracker"
SMALL_FRY_MOBS = ("Ghoul", "RipperDemon", "Larva", "Wraith")
MELEE_KINDS = ("melee_weapon", "dagger", "worn_shortsword")


def _pts(entity, talent: str) -> int:
    return entity.talents.points(talent)


def is_duelist(entity) -> bool:
    """`hero.heroClass == DUELIST`: alternate classes count as their base class."""
    talents = getattr(entity, "talents", None)
    return talents is not None and talents.base_class == "duelist"


def _now(game: Any) -> float:
    return game.clock() if game is not None else 0.0


# --- MeleeWeapon.Charger ----------------------------------------------------

@dataclass(slots=True)
class ChargerState:
    charges: int = CHARGER_START_CHARGES
    partial: float = 0.0


def charge_cap(player) -> int:
    """`Charger.chargeCap`: caps at level 19 with 8 (10 for the Champion) charges."""
    if player.subclass_info.subclass == Subclass.CHAMPION:
        return min(CHAMPION_CHARGER_CAP_MAX, CHAMPION_CHARGER_CAP_BASE + (player.level - 1) // CHARGER_CAP_LEVELS_PER_CHARGE)
    return min(CHARGER_CAP_MAX, CHARGER_CAP_BASE + (player.level - 1) // CHARGER_CAP_LEVELS_PER_CHARGE)


def get_charger(player) -> Optional[Any]:
    return get_buff(player.buffs, CHARGER)


def ensure_charger(player) -> Any:
    """`Buff.affect(hero, Charger.class)`."""
    buff = get_buff(player.buffs, CHARGER)
    if buff is None:
        buff = add_buff(player.buffs, CHARGER, PERMANENT_BUFF_DURATION, stack_mode="extend")
    return buff


def charge_total(player) -> float:
    """`charges + partialCharge`, 0 without a Charger."""
    buff = get_charger(player)
    return 0.0 if buff is None else buff.state.charges + buff.state.partial


def gain_charge(player, amount: float) -> None:
    """`Charger.gainCharge`."""
    st = ensure_charger(player).state
    cap = charge_cap(player)
    if st.charges < cap:
        st.partial += amount
        while st.partial >= 1.0:
            st.charges += 1
            st.partial -= 1.0
        if st.charges >= cap:
            st.partial = 0.0
            st.charges = cap


def spend_charge(player, amount: float) -> None:
    """`partialCharge -= use`, borrowing whole charges while it is negative."""
    st = ensure_charger(player).state
    st.partial -= amount
    while st.partial < 0 and st.charges > 0:
        st.charges -= 1
        st.partial += 1.0


@register
class WeaponCharger(BuffType):
    """Duelist: one weapon charge every 60 to 45 turns (`Charger.act`)."""

    key = CHARGER
    State = ChargerState

    def player_turn(self, game, player, buff):
        st = buff.state
        cap = charge_cap(player)
        if st.charges < cap:
            if regen_on(player):
                gain = 1.0 / (CHARGER_SLOWEST_TURNS_PER_CHARGE
                              - CHARGER_TURNS_PER_CHARGE_LOST_PER_MISSING * (cap - st.charges))
                if player.subclass_info.subclass == Subclass.CHAMPION:
                    gain *= CHARGER_CHAMPION_REGEN_FACTOR
                if has_buff(player.buffs, BRAWLERS_STANCE):
                    gain *= CHARGER_BRAWLERS_STANCE_REGEN_FACTOR
                st.partial += gain
            points = _pts(player, Talent.WEAPON_RECHARGING)
            # Java precedence: `points > 0 && Recharging || ArtifactRecharge`
            if (points > 0 and has_buff(player.buffs, "recharging")) or has_buff(player.buffs, "artifact_recharge"):
                st.partial += 1.0 / (WEAPON_RECHARGING_BASE_TURNS - WEAPON_RECHARGING_TURNS_PER_POINT * points)
            if st.partial >= 1.0:
                st.charges += 1
                st.partial -= 1.0
        else:
            st.partial = 0.0


# --- RingOfForce.BrawlersStance ---------------------------------------------

@dataclass(slots=True)
class BrawlersStanceState:
    active: bool = True
    min_turns_left: int = BRAWLERS_STANCE_MIN_TURNS


@register
class BrawlersStance(BuffType):
    key = BRAWLERS_STANCE
    State = BrawlersStanceState

    def player_turn(self, game, player, buff):
        st = buff.state
        st.min_turns_left -= 1
        if not st.active and st.min_turns_left <= 0:
            remove_buff(player.buffs, self.key)


def reset_brawlers_stance(player) -> None:
    """`BrawlersStance.reset`: active for at least 50 turns."""
    buff = add_buff(player.buffs, BRAWLERS_STANCE, PERMANENT_BUFF_DURATION, stack_mode="extend")
    buff.state.active = True
    buff.state.min_turns_left = BRAWLERS_STANCE_MIN_TURNS


# --- MonkEnergy -------------------------------------------------------------

@dataclass(slots=True)
class MonkEnergyState:
    energy: float = 0.0
    cooldown: int = 0


def energy_cap(player) -> int:
    """`MonkEnergy.energyCap`: 10 at base, 20 at level 30."""
    return max(MONK_ENERGY_CAP_MIN, MONK_ENERGY_CAP_BASE + player.level // 2)


def get_monk_energy(player) -> Optional[Any]:
    return get_buff(player.buffs, MONK_ENERGY)


def ensure_monk_energy(player) -> Any:
    buff = get_buff(player.buffs, MONK_ENERGY)
    if buff is None:
        buff = add_buff(player.buffs, MONK_ENERGY, PERMANENT_BUFF_DURATION, stack_mode="extend")
    return buff


def monk_energy_value(player) -> float:
    buff = get_monk_energy(player)
    return 0.0 if buff is None else buff.state.energy


def abilities_empowered(player) -> bool:
    """`MonkEnergy.abilitiesEmpowered`: 100%/80%/60% of the cap at +1/+2/+3."""
    buff = get_monk_energy(player)
    if buff is None:
        return False
    return buff.state.energy / energy_cap(player) >= MONK_EMPOWER_BASE - MONK_EMPOWER_PER_POINT * _pts(player, Talent.MONASTIC_VIGOR)


def _tier_bonus(tier: int, points: int) -> float:
    for max_tier, min_points, bonus in UNENCUMBERED_SPIRIT_TIER_BONUS:
        if tier <= max_tier and points >= min_points:
            return bonus
    return 0.0


def kill_energy(mob) -> float:
    props = getattr(mob, "properties", None) or ()
    if "BOSS" in props:
        return MONK_ENERGY_BOSS
    if "MINIBOSS" in props:
        return MONK_ENERGY_MINIBOSS
    if type(mob).__name__ in SMALL_FRY_MOBS:
        return MONK_ENERGY_SMALL
    return MONK_ENERGY_STANDARD


def gain_energy(player, mob) -> None:
    """`MonkEnergy.gainEnergy`: a kill's energy, Unencumbered Spirit scaling it
    by how light the worn armor and wielded weapon are."""
    if not regen_on(player):
        return
    buff = ensure_monk_energy(player)
    gain = kill_energy(mob)
    points = _pts(player, Talent.UNENCUMBERED_SPIRIT)
    multi = 1.0
    if points > 0:
        armor = player.belongings.armor
        if armor is not None:
            multi += _tier_bonus(armor.tier, points)
        weapon = player.belongings.weapon
        stance = get_buff(player.buffs, BRAWLERS_STANCE)
        if getattr(weapon, "kind", "") in MELEE_KINDS and not (stance is not None and stance.state.active):
            multi += _tier_bonus(weapon.tier, points)
    buff.state.energy += gain * multi
    if not has_buff(player.buffs, UNARMED_ABILITY_TRACKER):
        buff.state.energy = min(buff.state.energy, energy_cap(player))


def ability_used(player, cost: int) -> None:
    """`MonkEnergy.abilityUsed`: pay the ability, then Combined Energy."""
    buff = ensure_monk_energy(player)
    buff.state.energy = min(buff.state.energy - cost, energy_cap(player))
    points = _pts(player, Talent.COMBINED_ENERGY)
    if points > 0 and cost >= 5 - points:
        tracker = get_buff(player.buffs, COMBINED_ENERGY_TRACKER)
        if tracker is None or not tracker.state.wep_used:
            tracker = add_buff(player.buffs, COMBINED_ENERGY_TRACKER, COMBINED_ENERGY_WINDOW, stack_mode="extend")
            tracker.state.monk_used = True
        else:
            tracker.state.monk_used = True
            process_combined_energy(player)


def process_combined_energy(player) -> None:
    """`MonkEnergy.processCombinedEnergy`: +1 energy, the tracker is spent."""
    buff = ensure_monk_energy(player)
    buff.state.energy = min(buff.state.energy + 1, energy_cap(player))
    remove_buff(player.buffs, COMBINED_ENERGY_TRACKER)



@register
class MonkEnergyBuff(BuffType):
    key = MONK_ENERGY
    State = MonkEnergyState

    def player_turn(self, game, player, buff):
        if buff.state.cooldown > 0:
            buff.state.cooldown -= 1


# --- Monk ability trackers --------------------------------------------------

@register
class Focus(BuffType):
    """`MonkAbility.Focus.FocusBuff`: the next attack on the hero misses."""

    key = FOCUS
    hook_priority = {"parry": 0}

    def parry(self, defender, buff):
        remove_buff(defender.buffs, self.key)
        return "parried"


@register
class MeditateResistance(BuffType):
    """Damage the hero takes is cut to a fifth until her next action
    (`Char.attack` for attacks, `Hero.damage` for any other source)."""

    key = MEDITATE_RESISTANCE

    def attack_taken(self, defender, buff, dmg):
        return int(math.floor(dmg * MONK_MEDITATE_RESISTANCE + 0.5))

    def incoming_damage(self, entity, buff, amount, split):
        if entity._hit_by_attack:
            return amount
        return int(math.floor(amount * MONK_MEDITATE_RESISTANCE + 0.5))


@register
class MeditateRechargeDelay(BuffType):
    """`Meditate`'s delayed actor (`hero.cooldown() - 1`): Recharging and Artifact Recharge begin on the last turn of the rest."""

    key = MEDITATE_RECHARGE_DELAY

    def expire_player(self, game, player, buff, floor, floor_id):
        add_buff(player.buffs, "recharging", MONK_MEDITATE_RECHARGE, stack_mode="extend")
        add_buff(player.buffs, "artifact_recharge", MONK_MEDITATE_RECHARGE, stack_mode="extend")
        return False


# --- Talent trackers --------------------------------------------------------

@dataclass(slots=True)
class PatientStrikeState:
    pos: tuple = (0, 0)


@register
class PatientStrikeTracker(BuffType):
    """Waiting in place primes the next melee hit; moving away spends it."""

    key = PATIENT_STRIKE_TRACKER
    State = PatientStrikeState

    def player_turn(self, game, player, buff):
        if buff.state.pos != (player.pos.x, player.pos.y):
            remove_buff(player.buffs, self.key)


@dataclass(slots=True)
class SwiftEquipState:
    second_use: bool = False


@register
class SwiftEquipCooldown(BuffType):
    key = SWIFT_EQUIP_COOLDOWN
    State = SwiftEquipState


def swift_equip_ready(player) -> bool:
    """`hero.hasTalent(SWIFT_EQUIP)` with no cooldown running, or a second use left."""
    if _pts(player, Talent.SWIFT_EQUIP) <= 0:
        return False
    cooldown = get_buff(player.buffs, SWIFT_EQUIP_COOLDOWN)
    return cooldown is None or cooldown.state.second_use


@register
class LiquidAgilityEvasion(BuffType):
    """`LiquidAgilEVATracker`: 3x evasion (+1) or untouchable (+2) until the
    hero acts again."""

    key = LIQUID_AGILITY_EVASION
    hook_priority = {"evasion": 2, "parry": 2}

    def evasion(self, defender, buff, ev, ranged):
        return int(ev * LIQUID_AGILITY_TRIPLE) if buff.level == 1 else ev

    def parry(self, defender, buff):
        return "dodged" if buff.level >= 2 else None


@dataclass(slots=True)
class LiquidAgilityAccuracyState:
    uses: int = 0


@register
class LiquidAgilityAccuracy(BuffType):
    """`LiquidAgilACCTracker`: the next `uses` regular melee attacks land (+2)
    or are tripled in accuracy (+1)."""

    key = LIQUID_AGILITY_ACCURACY
    State = LiquidAgilityAccuracyState
    hook_priority = {"accuracy": 11}

    @staticmethod
    def _applies(attacker) -> bool:
        return (not has_buff(attacker.buffs, PRECISE_ASSAULT_TRACKER)
                and not has_buff(attacker.buffs, "spin_tracker")
                and not has_buff(attacker.buffs, "charged_shot"))

    def sure_hit(self, attacker, buff):
        return buff.level >= 2 and self._applies(attacker)

    def accuracy(self, attacker, buff, acc, ranged):
        if ranged or not self._applies(attacker):
            return acc
        return acc if buff.level >= 2 else int(acc * LIQUID_AGILITY_TRIPLE)

    def hero_attack_done(self, attacker, buff):
        if self._applies(attacker) and attacker.belongings._ability_weapon is None:
            buff.state.uses -= 1
        if buff.state.uses <= 0:
            remove_buff(attacker.buffs, self.key)


@register
class PreciseAssaultTracker(BuffType):
    """`PreciseAssaultTracker`: the first regular attack after a weapon
    ability is 2x/5x/infinite accuracy."""

    key = PRECISE_ASSAULT_TRACKER
    hook_priority = {"accuracy": 10}

    @staticmethod
    def _applies(attacker) -> bool:
        return not has_buff(attacker.buffs, "spin_tracker") and not has_buff(attacker.buffs, "charged_shot")

    def sure_hit(self, attacker, buff):
        return buff.level >= 3 and self._applies(attacker)

    def accuracy(self, attacker, buff, acc, ranged):
        if ranged or not self._applies(attacker):
            return acc
        return int(acc * PRECISE_ASSAULT_ACCURACY.get(buff.level, 2.0))

    def hero_attack_done(self, attacker, buff):
        if self._applies(attacker):
            remove_buff(attacker.buffs, self.key)


@register
class DeadlyFollowupTracker(BuffType):
    """A missile hit marked its target (`source_id`) for a stronger melee follow-up."""

    key = DEADLY_FOLLOWUP_TRACKER


@dataclass(slots=True)
class WeaponMemoryState:
    weapon: Optional[str] = None


@register
class VariedChargeTracker(BuffType):
    key = VARIED_CHARGE_TRACKER
    State = WeaponMemoryState


@register
class CombinedLethalityTracker(BuffType):
    key = COMBINED_LETHALITY_TRACKER
    State = WeaponMemoryState

    def attack_ko(self, attacker, buff, defender):
        """`Char.attack`: a different melee weapon finishes a foe wounded below
        0.4 x points/3 of its health (never a boss)."""
        weapon = attacker.belongings.attacking_weapon()
        if getattr(weapon, "kind", "") not in MELEE_KINDS or buff.state.weapon == weapon.id:
            return False
        ko = False
        if defender.is_alive and defender.faction != attacker.faction:
            props = getattr(defender, "properties", None) or ()
            if "BOSS" not in props and "MINIBOSS" not in props:
                ko = defender.hp / max(defender.max_hp, 1) <= (
                    COMBINED_LETHALITY_HP_FRACTION * _pts(attacker, Talent.COMBINED_LETHALITY) / 3.0)
        remove_buff(attacker.buffs, self.key)
        return ko



@dataclass(slots=True)
class CombinedEnergyState:
    monk_used: bool = False
    wep_used: bool = False


@register
class CombinedEnergyTracker(BuffType):
    key = COMBINED_ENERGY_TRACKER
    State = CombinedEnergyState


@register
class CounterAbilityTracker(BuffType):
    key = COUNTER_ABILITY_TRACKER
