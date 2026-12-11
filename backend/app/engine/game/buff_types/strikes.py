# Copyright (C) 2026 ArtemNikov
#
"""One-shot melee trackers: guaranteed parries and hits, accuracy boosts and
flat damage that a single landed strike spends."""

from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register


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
