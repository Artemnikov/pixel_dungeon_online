# Copyright (C) 2026 ArtemNikov
#
"""Buffs on the `Char.damage` path, run in `priority` order by
`Entity.buff_damage` for heroes and mobs alike. A hook returns the damage
left, or None when the hit is negated outright."""

from dataclasses import dataclass

from app.engine.entities.base import normal_int_range
from app.engine.entities.buff_type import BuffType, register
from app.engine.game.charm import charm_recover
from app.engine.game.rock_armor import absorb_rock_armor


class _Untouchable(BuffType):
    priority = 0

    def incoming_damage(self, entity, buff, amount, split):
        return None


@register
class TimeStasis(_Untouchable):
    """Timekeeper's Hourglass Stasis: suspended outside time."""
    key = "time_stasis"


@register
class SpawnProtection(_Untouchable):
    """Easy-mode invulnerability window after a resurrection."""
    key = "spawn_protection"


@register
class Invulnerability(_Untouchable):
    """Char.isInvulnerable."""
    key = "invulnerability"


@register
class ChallengeArena(BuffType):
    """ScrollOfChallenge.ChallengeArena: 67% damage taken inside it."""
    key = "challenge_arena"
    priority = 10
    hook_priority = {"player_turn": 3}

    def incoming_damage(self, entity, buff, amount, split):
        return int(amount * 0.67)

    def player_turn(self, game, player, buff):
        from app.engine.game.challenge_arena import challenge_arena_turn
        challenge_arena_turn(player)


@dataclass(slots=True)
class CharmState:
    ignore_next_hit: bool = False


@register
class Charm(BuffType):
    """Charm.recover: each hit taken cuts the charm."""
    key = "charm"
    priority = 20
    state_effect = "hearts"
    State = CharmState

    def incoming_damage(self, entity, buff, amount, split):
        charm_recover(entity)
        return amount


@dataclass(slots=True)
class RockArmorState:
    wand_level: int = 0


@register
class RockArmor(BuffType):
    """WandOfLivingEarth.RockArmor.absorb."""
    key = "rock_armor"
    priority = 30
    state_effect = "hearts"
    State = RockArmorState

    def incoming_damage(self, entity, buff, amount, split):
        return absorb_rock_armor(entity, amount)


@dataclass(slots=True)
class DeferredState:
    pool: int = 0
    ticks: int = 0


@register
class DeferredDamage(BuffType):
    """Viscosity.DeferedDamage: the pool released 10% per turn."""
    key = "deferred_damage"
    State = DeferredState


@register
class LifeLink(BuffType):
    """PowerOfMany LifeLink: half of each hit goes to the linked partner."""
    key = "life_link"
    priority = 40

    def incoming_damage(self, entity, buff, amount, split):
        if split:
            return amount
        partner = entity.life_link_partner()
        if partner is None or not getattr(partner, "is_alive", False):
            return amount
        shared = amount // 2
        partner.take_damage(shared, is_split_damage=True)
        return amount - shared


@register
class ArcaneArmor(BuffType):
    """ArcaneArmor: `NormalIntRange(0, level)` off damage in AntiMagic.RESISTS."""
    key = "arcane_armor"

    def magic_damage(self, entity, buff, amount):
        from app.engine.game.barkskin import arcane_armor_level
        level = arcane_armor_level(entity)
        if level > 0:
            amount -= normal_int_range(0, level)
        return amount
