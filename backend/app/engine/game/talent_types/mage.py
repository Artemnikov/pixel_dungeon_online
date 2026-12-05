"""Mage talents (SPD `Talent` entries and their call sites).

Soul Eater, Soul Siphon and Necromancer's Minions have no hooks of their own:
SPD reads them where a Soul-Marked mob is hit or dies, which is the
`SoulMark` buff (`game/buff_types/mage.py`).
"""

import random

from app.engine.entities.buffs import add_buff, get_buff, remove_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.eating_time import MealTalent
from app.engine.entities.wands import Wand
from app.engine.game.buff_types.mage import (
    EmpoweredStrikeTracker,
    aware_of,
    empower_scroll,
    empower_wands,
)
from app.engine.game.artifact_charge import charge_artifacts
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.charm import set_barrier
from app.engine.game.constants import (
    ARCANE_VISION_BASE_DURATION,
    ARCANE_VISION_DURATION_PER_LEVEL,
    BACKUP_BARRIER_BASE_SHIELD,
    BACKUP_BARRIER_SHIELD_PER_LEVEL,
    EMPOWERED_STRIKE_DAMAGE_PER_LEVEL,
    EMPOWERED_STRIKE_DURATION,
    EMPOWERING_MEAL_BASE_DAMAGE,
    EMPOWERING_MEAL_CHARGES,
    ENERGIZING_MEAL_BASE_DURATION,
    ENERGIZING_MEAL_DURATION_PER_LEVEL,
    EXCESS_CHARGE_SHIELD_PER_LEVEL,
    LINGERING_MAGIC_DURATION,
    LINGERING_MAGIC_MAX_BONUS,
    MYSTICAL_CHARGE_TURNS_PER_LEVEL,
    PERMANENT_BUFF_DURATION,
    SHIELD_BATTERY_FULL_RANK_MULT,
    SHIELD_BATTERY_HT_PER_CHARGE,
)

WAND_PRESERVATION_COUNTER = "wand_preservation_counter"
LINGERING_MAGIC_TRACKER = "lingering_magic_tracker"


@register
class EmpoweringMeal(TalentType):
    key = Talent.EMPOWERING_MEAL
    hook_priority = {"on_food_eaten": 3}

    def on_food_eaten(self, hero, pts, game, food_item):
        empower_wands(hero, EMPOWERING_MEAL_BASE_DAMAGE + pts, EMPOWERING_MEAL_CHARGES)
        game.add_event("ENERGY_BURST", {"player": hero.id}, floor_id=hero.floor_id)


@register
class EnergizingMeal(MealTalent):
    key = Talent.ENERGIZING_MEAL
    hook_priority = {"on_food_eaten": 5}

    def on_food_eaten(self, hero, pts, game, food_item):
        duration = ENERGIZING_MEAL_BASE_DURATION + ENERGIZING_MEAL_DURATION_PER_LEVEL * pts
        add_buff(hero.buffs, "recharging", duration=duration, stack_mode="extend")


@register
class ScholarsIntuition(TalentType):
    """Wands identify three times as fast; at two points on the first zap."""

    key = Talent.SCHOLARS_INTUITION

    def wand_id_speed(self, hero, pts, mult):
        return mult * (1.0 + 2.0 * pts)

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        if pts == 2:
            wand.identify()


@register
class LingeringMagic(TalentType):
    """A zap lingers: the next hit deals a little more damage."""

    key = Talent.LINGERING_MAGIC

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        add_buff(hero.buffs, LINGERING_MAGIC_TRACKER, duration=LINGERING_MAGIC_DURATION, level=1, stack_mode="extend")

    def on_attack_proc(self, hero, pts, dmg, enemy, surprise=False, missile=False, spirit_arrow=False):
        if remove_buff(hero.buffs, LINGERING_MAGIC_TRACKER) is not None:
            return dmg + random.randint(pts, LINGERING_MAGIC_MAX_BONUS)
        return dmg


def _backup_barrier(hero, pts):
    set_barrier(hero, BACKUP_BARRIER_BASE_SHIELD + BACKUP_BARRIER_SHIELD_PER_LEVEL * pts)


@register_for("mage")
class BackupBarrier(TalentType):
    """The staff's wand shields its Mage when the zap is its last charge."""

    key = Talent.BACKUP_BARRIER

    def before_wand_zap(self, hero, pts, game, wand, in_staff):
        if in_staff and wand.charges == wand.charges_per_cast():
            _backup_barrier(hero, pts)


@register
class MetamorphedBackupBarrier(TalentType):
    """Metamorphosis: the hero's highest-level wand shields them on its last charge."""

    key = Talent.BACKUP_BARRIER

    def before_wand_zap(self, hero, pts, game, wand, in_staff):
        if wand.charges != wand.charges_per_cast():
            return
        if all(item.level <= wand.level for item in hero.belongings.all_items() if isinstance(item, Wand)):
            _backup_barrier(hero, pts)


@register
class InscribedPower(TalentType):
    key = Talent.INSCRIBED_POWER

    def on_scroll_used(self, hero, pts, game, factor):
        empower_scroll(hero, int(factor * (1 + pts)))


@register_for("mage")
class WandPreservation(TalentType):
    """Imbuing a staff keeps the old wand (once, or once a level at two points)."""

    key = Talent.WAND_PRESERVATION

    def staff_wand_preserved(self, hero, pts, preserved, old_wand):
        if get_buff(hero.buffs, WAND_PRESERVATION_COUNTER) is not None:
            return preserved
        add_buff(hero.buffs, WAND_PRESERVATION_COUNTER, duration=PERMANENT_BUFF_DURATION, level=1)
        old_wand.level = 0
        old_wand.update_max_charges()
        return True

    def on_level_gained(self, hero, pts):
        if pts == 2:
            remove_buff(hero.buffs, WAND_PRESERVATION_COUNTER)


@register
class ArcaneVision(TalentType):
    """Wands show what they hit for a while."""

    key = Talent.ARCANE_VISION

    def on_wand_proc(self, hero, pts, game, target, wand_level, charges_used):
        aware_of(hero, target.id, ARCANE_VISION_BASE_DURATION + ARCANE_VISION_DURATION_PER_LEVEL * pts)


@register
class ShieldBattery(TalentType):
    """Zapping a wand at yourself turns its charges into a shield."""

    key = Talent.SHIELD_BATTERY

    def wand_self_target(self, hero, pts, handled, game, wand):
        if hero.has_buff("magic_immune"):
            game.add_event("MESSAGE", {"text": "Your magic fizzles out!"}, player_id=hero.id)
            hero.last_attack_time = 0.0
            game.refund_hero_turn(hero)
            return True
        shield = hero.get_total_max_hp() * (SHIELD_BATTERY_HT_PER_CHARGE * wand.charges)
        if pts == 2:
            shield *= SHIELD_BATTERY_FULL_RANK_MULT
        set_barrier(hero, java_round(shield))
        wand.charges = 0
        game.add_event("ENERGY_BURST", {"player": hero.id}, floor_id=hero.floor_id)
        game.add_event("PLAY_SOUND", {"sound": "CHARGEUP"}, floor_id=hero.floor_id, source_player_id=hero.id)
        return True


@register
class DesperatePower(TalentType):
    """A wand on its last charge casts at a higher level."""

    key = Talent.DESPERATE_POWER

    def wand_buffed_lvl(self, hero, pts, lvl, wand):
        return lvl + pts if wand.charges == 1 else lvl


@register
class AllyWarp(TalentType):
    """Allies within two tiles per point can be swapped with from afar."""

    key = Talent.ALLY_WARP

    def ally_interact_range(self, hero, pts, value):
        return max(value, 2 * pts)


@register
class EmpoweredStrike(TalentType):
    """A zap from the staff's wand empowers the next staff hit."""

    key = Talent.EMPOWERED_STRIKE

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        if in_staff:
            add_buff(hero.buffs, EmpoweredStrikeTracker.key, duration=EMPOWERED_STRIKE_DURATION, level=1,
                     stack_mode="extend")

    def staff_proc(self, hero, pts, damage, enemy, game):
        if get_buff(hero.buffs, EmpoweredStrikeTracker.key) is None:
            return damage
        return java_round(damage * (1.0 + pts * EMPOWERED_STRIKE_DAMAGE_PER_LEVEL))


@register
class MysticalCharge(TalentType):
    """Staff hits recharge the hero's artifacts."""

    key = Talent.MYSTICAL_CHARGE

    def staff_proc(self, hero, pts, damage, enemy, game):
        charge_artifacts(game, hero, pts * MYSTICAL_CHARGE_TURNS_PER_LEVEL)
        return damage


@register
class ExcessCharge(TalentType):
    """Zapping a fully charged staff wand shields the hero."""

    key = Talent.EXCESS_CHARGE

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        if in_staff and wand.charges >= wand.max_charges:
            set_barrier(hero, java_round(wand.buffed_lvl() * EXCESS_CHARGE_SHIELD_PER_LEVEL * pts))
