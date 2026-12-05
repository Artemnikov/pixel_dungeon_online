# Copyright (C) 2026 ArtemNikov
#
"""Buffs of the Duelist's melee weapon abilities (items/weapon/melee/*.java)."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register
from app.engine.entities.buffs import remove_buff
from app.engine.entities.base import is_immune
from app.engine.game.constants import (
    CROSSBOW_KNOCKBACK,
    FLAIL_SPIN_BOOST,
    FLAIL_SPIN_BOOST_PER_LEVEL,
    WEAPON_AUGMENT_DAMAGE_FACTOR,
    WEAPON_AUGMENT_DELAY_FACTOR,
)

CLEAVE_TRACKER = "cleave_tracker"
GUARD_TRACKER = "guard_tracker"
SPIN_TRACKER = "spin_tracker"
CHARGED_SHOT = "charged_shot"
RUNIC_SLASH_TRACKER = "runic_slash_tracker"
HARVEST_BLEED_TRACKER = "harvest_bleed_tracker"
COMBO_STRIKE_TRACKER = "combo_hits_tracker"
DEFENSIVE_STANCE = "defensive_stance"
SWORD_DANCE = "sword_dance"


def augment_damage(weapon, dmg: int) -> int:
    """`Weapon.Augment.damageFactor`."""
    factor = WEAPON_AUGMENT_DAMAGE_FACTOR.get(getattr(weapon, "augment", None), 1.0)
    return int(dmg * factor + 0.5) if dmg >= 0 else -int(-dmg * factor + 0.5)


def augment_delay(weapon, delay: float) -> float:
    """`Weapon.Augment.delayFactor`."""
    return delay * WEAPON_AUGMENT_DELAY_FACTOR.get(getattr(weapon, "augment", None), 1.0)


def is_ranged_or_not_melee(attacker, kwargs) -> bool:
    return bool(kwargs.get("is_ranged")) or not _wielding(attacker, "Crossbow")


def _wielding(attacker, name: str) -> bool:
    weapon = attacker.belongings.attacking_weapon()
    return weapon is not None and weapon.name == name


@dataclass(slots=True)
class GuardState:
    has_blocked: bool = False


@register
class GuardTracker(BuffType):
    """`RoundShield.GuardTracker`: every attack on the hero misses; blocking ends it once she attacks."""

    key = GUARD_TRACKER
    State = GuardState
    hook_priority = {"parry": 1}

    def parry(self, defender, buff):
        buff.state.has_blocked = True
        return "guarded"


@register
class SpinTracker(BuffType):
    """`Flail.SpinAbilityTracker`: the next Flail attack cannot miss and
    deals 8 + 2 x level extra damage per spin (`buff.level` is the spins)."""

    key = SPIN_TRACKER
    hook_priority = {"melee_bonus": 5}

    def sure_hit(self, attacker, buff):
        return _wielding(attacker, "Flail")

    def melee_bonus(self, attacker, buff, bonus):
        if not _wielding(attacker, "Flail"):
            return bonus
        weapon = attacker.belongings.attacking_weapon()
        remove_buff(attacker.buffs, self.key)
        return bonus + buff.level * augment_damage(weapon, FLAIL_SPIN_BOOST + FLAIL_SPIN_BOOST_PER_LEVEL * attacker.get_effective_weapon_level(weapon))


@register
class ChargedShot(BuffType):
    """`Crossbow.ChargedShot`: the next Crossbow attack cannot miss and
    flings its target back."""

    key = CHARGED_SHOT

    def sure_hit(self, attacker, buff):
        return _wielding(attacker, "Crossbow")

    def attack_proc(self, attacker, buff, defender, damage, floor=None, add_event=None, **kwargs):
        """`Crossbow.proc`: a stronger elastic effect than the enchantment's."""
        if is_ranged_or_not_melee(attacker, kwargs):
            return
        remove_buff(attacker.buffs, self.key)
        if floor is None or not defender.is_alive:
            return
        from app.engine.entities.wands.base import knockback_char
        knockback_char(floor, defender, defender.pos.x - attacker.pos.x, defender.pos.y - attacker.pos.y,
                       CROSSBOW_KNOCKBACK, add_event=add_event, floor_id=attacker.floor_id)


@register
class RunicSlashTracker(BuffType):
    """`RunicBlade.RunicSlashTracker`: the next weapon enchantment proc is boosted (`buff.level` is the boost in half points)."""

    key = RUNIC_SLASH_TRACKER

    def enchant_factor(self, attacker, buff, chance):
        remove_buff(attacker.buffs, self.key)
        return chance + buff.level / 2.0


@register
class HarvestBleedTracker(BuffType):
    """`Sickle.HarvestBleedTracker`: the next damage this character takes
    becomes bleeding instead (`Char.damage`)."""

    key = HARVEST_BLEED_TRACKER
    hook_priority = {"incoming_damage": 100}

    def incoming_damage(self, entity, buff, amount, split):
        remove_buff(entity.buffs, self.key)
        if is_immune(entity, "bleeding"):
            return amount
        from app.engine.game.bleeding import apply_bleeding
        apply_bleeding(entity, amount)
        entity.buffs.get("bleeding").source_id = buff.source_id
        return None
