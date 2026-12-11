# Copyright (C) 2026 ArtemNikov
#
"""Cleric tier 3 buffs (`actors/hero/spells/{AuraOfProtection,Smite,HolyLance,HallowedGround}.java`)."""
from dataclasses import dataclass

from app.engine.entities.buff_type import BuffType, register
from app.engine.game.constants import SMITE_ENCHANT_BOOST

AURA_OF_PROTECTION = "aura_of_protection"
SMITE_TRACKER = "smite_tracker"
LANCE_COOLDOWN = "lance_cooldown"
HALLOWED_FURROW_TRACKER = "hallowed_furrow_tracker"


@register
class AuraBuff(BuffType):
    """`AuraOfProtection.AuraBuff`: the damage reduction and glyph power live where SPD reads
    it (`game/cleric_spells_t3.aura_of_protection_*`)."""

    key = AURA_OF_PROTECTION


@register
class SmiteTracker(BuffType):
    """`Smite.SmiteTracker`: the strike's enchantment procs are three times as likely
    (`Enchantment.genericProcChanceMultiplier`)."""

    key = SMITE_TRACKER

    def enchant_factor(self, attacker, buff, chance):
        return chance + SMITE_ENCHANT_BOOST

    def weapon_proc(self, attacker, buff, defender, became_ally):
        """`Weapon.proc`: the strike's bonus holy damage (`Smite.bonusDmg`)."""
        if not became_ally:
            from app.engine.game.cleric_spells_t3 import smite_bonus_damage
            defender.take_magic_damage(smite_bonus_damage(attacker, defender))


@register
class LanceCooldown(BuffType):
    key = LANCE_COOLDOWN


@dataclass(slots=True)
class FurrowState:
    count: float = 0.0


@register
class HallowedFurrowTracker(BuffType):
    """`HallowedGround.HallowedFurrowTracker`: turns of hallowed ground that grew grass;
    experience (`Hero.earnExp`) counts it back down."""

    key = HALLOWED_FURROW_TRACKER
    State = FurrowState

    def exp_gained(self, entity, buff, percent):
        buff.state.count -= percent * 100.0
        if buff.state.count <= 0:
            entity.remove_buff(self.key)
