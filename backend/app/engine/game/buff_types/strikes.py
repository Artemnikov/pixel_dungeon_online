# Copyright (C) 2026 ArtemNikov
#
"""One-shot melee trackers: guaranteed parries and hits, accuracy boosts and
flat damage that a single landed strike spends."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register


@register
class FocusParry(BuffType):
    key = "focus_parry_buff"
    hook_priority = {"parry": 0}

    def parry(self, defender, buff):
        defender.remove_buff(self.key)
        return "parried"


@register
class GuardTracker(BuffType):
    key = "guard_tracker"
    hook_priority = {"parry": 1}

    def parry(self, defender, buff):
        return "blocked"

    def strike_landed(self, attacker, buff):
        attacker.remove_buff(self.key)


@register
class PreciseAssault(BuffType):
    key = "precise_assault_tracker"
    hook_priority = {"accuracy": 10}

    def sure_hit(self, attacker, buff):
        return buff.level >= 3

    def accuracy(self, attacker, buff, acc, ranged):
        return acc if ranged else int(acc * (5.0 if buff.level == 2 else 2.0))

    def strike_landed(self, attacker, buff):
        attacker.remove_buff(self.key)


@register
class LiquidAgilityAccuracy(BuffType):
    key = "liquid_agility_accuracy"
    hook_priority = {"accuracy": 11}

    def sure_hit(self, attacker, buff):
        return buff.level >= 2

    def accuracy(self, attacker, buff, acc, ranged):
        return int(acc * 3.0) if not ranged and buff.level == 1 else acc

    def strike_landed(self, attacker, buff):
        attacker.remove_buff(self.key)


@register
class ChargedShot(BuffType):
    key = "charged_shot"

    def sure_hit(self, attacker, buff):
        return True

    def strike_landed(self, attacker, buff):
        attacker.remove_buff(self.key)


@register
class SpinTracker(BuffType):
    key = "spin_tracker"

    def sure_hit(self, attacker, buff):
        return True

    def melee_bonus(self, attacker, buff, bonus):
        if buff.level <= 0:
            return bonus
        weapon = getattr(getattr(attacker, "belongings", None), "weapon", None)
        attacker.remove_buff(self.key)
        return bonus + buff.level * (8 + 2 * getattr(weapon, "level", 0))


@dataclass(slots=True)
class PhysicalEmpowerState:
    dmg: int = 0


@register
class PhysicalEmpower(BuffType):
    """Hero.damageRoll: adds `dmgBoost` and spends one of `left` hits."""
    key = "physical_empower"
    State = PhysicalEmpowerState

    def melee_bonus(self, attacker, buff, bonus):
        from app.engine.game.physical_empower import use_physical_empower
        return bonus + use_physical_empower(attacker)
