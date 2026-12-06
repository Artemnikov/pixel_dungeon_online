"""Duelist talents (SPD `Talent` entries and their call sites)."""

import random
import uuid

from app.engine.entities.buffs import add_buff, get_buff, has_buff, remove_buff
from app.engine.entities.degrade import degraded_level
from app.engine.entities.items.equip import KindOfWeapon, MeleeWeapon
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.shard_of_oblivion import identify, identify_or_ready, passive_id_disabled
from app.engine.game.buff_types.duelist import (
    AGGRESSIVE_BARRIER_COOLDOWN,
    COMBINED_ENERGY_TRACKER,
    COMBINED_LETHALITY_TRACKER,
    COUNTER_ABILITY_TRACKER,
    DEADLY_FOLLOWUP_TRACKER,
    LETHAL_HASTE_COOLDOWN,
    LIQUID_AGILITY_ACCURACY,
    LIQUID_AGILITY_EVASION,
    PATIENT_STRIKE_TRACKER,
    PRECISE_ASSAULT_TRACKER,
    SWIFT_EQUIP_COOLDOWN,
    VARIED_CHARGE_TRACKER,
    ensure_charger,
    gain_charge,
    process_combined_energy,
    swift_equip_ready,
)
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.charm import set_barrier
from app.engine.game.constants import (
    AGGRESSIVE_BARRIER_HP_THRESHOLD,
    COMBINED_ENERGY_WINDOW,
    COUNTER_ABILITY_PER_POINT,
    DEADLY_FOLLOWUP_DURATION,
    DEADLY_FOLLOWUP_PER_POINT,
    FOCUSED_MEAL_DUELIST_CHARGE_DIVISOR,
    LIQUID_AGILITY_ACCURACY_DURATION,
    LETHAL_HASTE_COOLDOWN_TURNS,
    PERMANENT_BUFF_DURATION,
    PRECISE_ASSAULT_EXTRA_DURATION,
    PRECISE_ASSAULT_PASSIVE_PER_POINT,
    STRENGTHENING_MEAL_DAMAGE,
    SWIFT_EQUIP_COOLDOWN_TURNS,
    VARIED_CHARGE_PER_POINT,
    WEAPON_RECHARGING_DAMAGE_BASE,
    WEAPON_RECHARGING_DAMAGE_PER_POINT,
    AGGRESSIVE_BARRIER_COOLDOWN_TURNS,
)
from app.engine.game.eating_time import MealTalent
from app.engine.game.greater_haste import apply_greater_haste
from app.engine.game.physical_empower import set_physical_empower


@register
class StrengtheningMeal(TalentType):
    """Eating grants 3 bonus damage on the next 2/3 attacks."""

    key = Talent.STRENGTHENING_MEAL
    hook_priority = {"on_food_eaten": 9}

    def on_food_eaten(self, hero, pts, game, food_item):
        set_physical_empower(hero, STRENGTHENING_MEAL_DAMAGE, 1 + pts)


@register
class AdventurersIntuition(TalentType):
    """Weapons identify 2.5x/at once, armor 1.75x/2.5x as fast as use."""

    key = Talent.ADVENTURERS_INTUITION

    def weapon_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 1.5 * pts)

    def armor_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 0.75 * pts)

    def on_item_equipped(self, hero, pts, item):
        if pts == 2 and isinstance(item, KindOfWeapon):
            identify_or_ready(hero, item)

    def on_upgraded(self, hero, pts, game):
        weapon = hero.belongings.weapon
        if pts == 2 and weapon is not None and not passive_id_disabled(hero):
            identify(weapon)


@register
class PatientStrike(TalentType):
    """Waiting in place primes the next melee hit for 1-2 / 2 more damage."""

    key = Talent.PATIENT_STRIKE

    def on_rest(self, hero, pts, game):
        tracker = add_buff(hero.buffs, PATIENT_STRIKE_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        tracker.state.pos = (hero.pos.x, hero.pos.y)

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False, missile=False, spirit_arrow=False):
        if missile or not has_buff(hero.buffs, PATIENT_STRIKE_TRACKER):
            return dmg
        remove_buff(hero.buffs, PATIENT_STRIKE_TRACKER)
        return dmg + random.randint(pts, 2)


@register
class AggressiveBarrier(TalentType):
    """Non-Duelists: attacking at half health or less shields 3/5 (50-turn cooldown)."""

    key = Talent.AGGRESSIVE_BARRIER

    def on_attack_started(self, hero, pts, game, target):
        if has_buff(hero.buffs, AGGRESSIVE_BARRIER_COOLDOWN):
            return
        if hero.hp / max(hero.get_total_max_hp(), 1) <= AGGRESSIVE_BARRIER_HP_THRESHOLD:
            set_barrier(hero, 1 + 2 * pts)
            add_buff(hero.buffs, AGGRESSIVE_BARRIER_COOLDOWN, AGGRESSIVE_BARRIER_COOLDOWN_TURNS, stack_mode="extend")


@register_for("duelist")
class DuelistAggressiveBarrier(TalentType):
    """Duelist: using a weapon ability at half health or less shields 3/5."""

    key = Talent.AGGRESSIVE_BARRIER

    def before_ability_used(self, hero, pts, game, weapon):
        if hero.hp / max(hero.get_total_max_hp(), 1) <= AGGRESSIVE_BARRIER_HP_THRESHOLD:
            set_barrier(hero, 1 + 2 * pts)


@register
class FocusedMeal(MealTalent):
    """Non-Duelists: bonus damage on the next hit (lvl/3 | lvl/2)."""

    key = Talent.FOCUSED_MEAL
    hook_priority = {"on_food_eaten": 10}

    def on_food_eaten(self, hero, pts, game, food_item):
        set_physical_empower(hero, java_round(hero.level / (4.0 - pts)), 1)


@register_for("duelist")
class DuelistFocusedMeal(MealTalent):
    """Duelist: +0.67 | +1.0 weapon charge."""

    key = Talent.FOCUSED_MEAL
    hook_priority = {"on_food_eaten": 10}

    def on_food_eaten(self, hero, pts, game, food_item):
        gain_charge(hero, (pts + 1) / FOCUSED_MEAL_DUELIST_CHARGE_DIVISOR)


@register
class LiquidAgility(TalentType):
    """Drinking or throwing a potion triples evasion until the next action and
    makes the next regular attack(s) 3x/always accurate."""

    key = Talent.LIQUID_AGILITY
    hook_priority = {"on_potion_used": 1}

    def on_potion_used(self, hero, pts, game, potion_item, cell, factor):
        add_buff(hero.buffs, LIQUID_AGILITY_EVASION, game.hero_cooldown(hero) + max(0.0, factor - 1),
                 level=pts, stack_mode="extend")
        if factor >= 0.5:
            tracker = add_buff(hero.buffs, LIQUID_AGILITY_ACCURACY, LIQUID_AGILITY_ACCURACY_DURATION,
                               level=pts, stack_mode="extend")
            tracker.state.uses = java_round(factor)


@register
class WeaponRecharging(TalentType):
    """Non-Duelists: while wands or artifacts recharge, melee hits deal 2.5%
    (+2.5% per point) more damage."""

    key = Talent.WEAPON_RECHARGING

    def hero_damage_roll(self, hero, pts, dmg):
        if has_buff(hero.buffs, "recharging") or has_buff(hero.buffs, "artifact_recharge"):
            return java_round(dmg * WEAPON_RECHARGING_DAMAGE_BASE + WEAPON_RECHARGING_DAMAGE_PER_POINT * pts)
        return dmg


@register_for("duelist")
class DuelistWeaponRecharging(TalentType):
    """Duelist: the Charger recharges faster (see `WeaponCharger`)."""

    key = Talent.WEAPON_RECHARGING


@register
class LethalHaste(TalentType):
    """Mob.die (non-Duelist, e.g. metamorphed): Greater Haste with a
    100-turn LethalHasteCooldown."""

    key = Talent.LETHAL_HASTE
    hook_priority = {"on_kill": 2}

    def on_kill(self, hero, pts, game, target, floor_id):
        if has_buff(hero.buffs, LETHAL_HASTE_COOLDOWN):
            return
        add_buff(hero.buffs, LETHAL_HASTE_COOLDOWN, LETHAL_HASTE_COOLDOWN_TURNS, stack_mode="extend")
        apply_greater_haste(hero, 2 + 2 * pts)


@register_for("duelist")
class DuelistLethalHaste(TalentType):
    """Duelist: killing an enemy with a weapon ability grants Greater Haste (3/5 turns)."""

    key = Talent.LETHAL_HASTE

    def on_ability_kill(self, hero, pts, game, killed):
        if killed.faction != hero.faction:
            apply_greater_haste(hero, 2 + 2 * pts)


@register
class SwiftEquip(TalentType):
    """Equipping a weapon takes no time, once (twice at +2) every 19 turns."""

    key = Talent.SWIFT_EQUIP

    def equip_time(self, hero, pts, value, item):
        if isinstance(item, KindOfWeapon) and hero.belongings.backpack.find(item.id) is not None and swift_equip_ready(hero):
            return 0.0
        return value

    def on_item_equipped(self, hero, pts, item):
        if not isinstance(item, KindOfWeapon) or not swift_equip_ready(hero):
            return
        cooldown = get_buff(hero.buffs, SWIFT_EQUIP_COOLDOWN)
        if cooldown is None:
            cooldown = add_buff(hero.buffs, SWIFT_EQUIP_COOLDOWN, SWIFT_EQUIP_COOLDOWN_TURNS)
            cooldown.state.second_use = pts == 2
        elif cooldown.state.second_use:
            cooldown.state.second_use = False


@register
class PreciseAssaultPassive(TalentType):
    """Non-Duelists: +10% accuracy per point."""

    key = Talent.PRECISE_ASSAULT

    def hero_accuracy(self, hero, pts, acc, ranged):
        return acc if ranged else int(acc * (1.0 + PRECISE_ASSAULT_PASSIVE_PER_POINT * pts))


@register_for("duelist")
class PreciseAssault(TalentType):
    """Duelist: after a weapon ability the next regular attack has 2x/5x/infinite accuracy."""

    key = Talent.PRECISE_ASSAULT

    def after_ability_used(self, hero, pts, game, weapon):
        add_buff(hero.buffs, PRECISE_ASSAULT_TRACKER, game.hero_cooldown(hero) + PRECISE_ASSAULT_EXTRA_DURATION,
                 level=pts, stack_mode="extend")


@register
class DeadlyFollowup(TalentType):
    """A thrown weapon hit marks its target: melee hits on it for 5 turns deal +10%/20% damage."""

    key = Talent.DEADLY_FOLLOWUP

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False, missile=False, spirit_arrow=False):
        if enemy.faction == hero.faction:
            return dmg
        if missile:
            if not spirit_arrow:
                tracker = add_buff(hero.buffs, DEADLY_FOLLOWUP_TRACKER, DEADLY_FOLLOWUP_DURATION, stack_mode="extend")
                tracker.source_id = enemy.id
            return dmg
        tracker = get_buff(hero.buffs, DEADLY_FOLLOWUP_TRACKER)
        if tracker is not None and tracker.source_id == enemy.id:
            return java_round(dmg * (1.0 + DEADLY_FOLLOWUP_PER_POINT * pts))
        return dmg


@register
class VariedCharge(TalentType):
    """Champion: using abilities of two different weapons in a row restores 1/6 charge per point."""

    key = Talent.VARIED_CHARGE

    def after_ability_used(self, hero, pts, game, weapon):
        tracker = get_buff(hero.buffs, VARIED_CHARGE_TRACKER)
        if tracker is None or tracker.state.weapon is None or tracker.state.weapon == weapon.name:
            tracker = add_buff(hero.buffs, VARIED_CHARGE_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
            tracker.state.weapon = weapon.name
        else:
            remove_buff(hero.buffs, VARIED_CHARGE_TRACKER)
            gain_charge(hero, pts * VARIED_CHARGE_PER_POINT)


@register
class TwinUpgrades(TalentType):
    """Champion: a weapon takes on the other's upgrades when it is 2/1/0 tiers lower."""

    key = Talent.TWIN_UPGRADES

    def weapon_buffed_lvl(self, hero, pts, lvl, weapon, other):
        if (isinstance(weapon, MeleeWeapon) and isinstance(other, MeleeWeapon)
                and weapon.tier + (3 - pts) <= other.tier):
            other_lvl = degraded_level(other, other.level)
            if other_lvl > lvl:
                return other_lvl
        return lvl


@register
class CombinedLethality(TalentType):
    """Champion: a second weapon's ability or attack executes a foe at 13%/27%/40% health."""

    key = Talent.COMBINED_LETHALITY

    def after_ability_used(self, hero, pts, game, weapon):
        tracker = get_buff(hero.buffs, COMBINED_LETHALITY_TRACKER)
        if tracker is None or tracker.state.weapon is None or tracker.state.weapon == weapon.id:
            tracker = add_buff(hero.buffs, COMBINED_LETHALITY_TRACKER, game.hero_cooldown(hero), stack_mode="extend")
            tracker.state.weapon = weapon.id
        else:
            remove_buff(hero.buffs, COMBINED_LETHALITY_TRACKER)


@register
class UnencumberedSpirit(TalentType):
    """Monk: light armor and weapons earn more energy per kill; +3 gifts cloth armor and gloves."""

    key = Talent.UNENCUMBERED_SPIRIT

    def on_upgraded(self, hero, pts, game):
        if pts != 3:
            return
        from app.engine.entities.items.actions import _floor_drop
        from app.engine.entities.items.equip import ClothArmor, make_named_melee_weapon

        for item in (ClothArmor(id=str(uuid.uuid4()), level_known=True, cursed_known=True),
                     make_named_melee_weapon("Gloves", id=str(uuid.uuid4()), level_known=True, cursed_known=True)):
            if not hero.belongings.backpack.collect(item):
                _floor_drop(game, hero, item, hero.pos.x, hero.pos.y)


@register
class MonasticVigor(TalentType):
    """Monk: abilities are empowered at 100%/80%/60% of the energy cap (see `abilities_empowered`)."""

    key = Talent.MONASTIC_VIGOR


@register
class CombinedEnergy(TalentType):
    """Monk: a weapon ability and a costly Monk ability within 5 turns refund 1 energy."""

    key = Talent.COMBINED_ENERGY

    def after_ability_used(self, hero, pts, game, weapon):
        tracker = get_buff(hero.buffs, COMBINED_ENERGY_TRACKER)
        if tracker is None or not tracker.state.monk_used:
            tracker = add_buff(hero.buffs, COMBINED_ENERGY_TRACKER, COMBINED_ENERGY_WINDOW, stack_mode="extend")
            tracker.state.wep_used = True
        else:
            tracker.state.wep_used = True
            process_combined_energy(hero)


@register
class CounterAbility(TalentType):
    """Feint: a struck afterimage refunds 3/8 charge per point on the next weapon ability."""

    key = Talent.COUNTER_ABILITY

    def after_ability_used(self, hero, pts, game, weapon):
        if has_buff(hero.buffs, COUNTER_ABILITY_TRACKER):
            ensure_charger(hero)
            gain_charge(hero, pts * COUNTER_ABILITY_PER_POINT)
            remove_buff(hero.buffs, COUNTER_ABILITY_TRACKER)
