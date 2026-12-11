# Copyright (C) 2026 ArtemNikov
#
"""Power of Many buffs: `PowerOfMany.PowerBuff`, `BeamingRay.BeamingRayBoost`,
`LifeLinkSpell.LifeLinkSpellBuff`, the `LifeLink` pact between hero and ally and
`Stasis.StasisBuff`."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.engine.entities.buff_type import BuffType, register
from app.engine.game.buff_types.warrior import java_round
from app.engine.game.constants import (
    BEAMING_RAY_BOOST_BASE,
    BEAMING_RAY_BOOST_PER_POINT,
    LIFE_LINK_ALLY_DAMAGE_BASE,
    LIFE_LINK_ALLY_DAMAGE_PER_POINT,
    POWER_OF_MANY_ATTACK_MULT,
    POWER_OF_MANY_DAMAGE_TAKEN,
    POWER_OF_MANY_MULT_PRIORITY,
)

POWER_BUFF = "power_of_many"
BEAMING_RAY_BOOST = "beaming_ray_boost"
LIFE_LINK_SPELL_BUFF = "life_link_spell"
LIFE_LINK_PACT = "life_link_pact"
STASIS_BUFF = "stasis"
LIFE_LINK_PRIORITY = 40
POWER_DAMAGE_PRIORITY = 50


@dataclass(slots=True)
class BoostState:
    """`BeamingRayBoost.object` (the foe it strikes harder) and the Beaming Ray
    points of the cast."""
    target_id: Optional[str] = None
    points: int = 0


@dataclass(slots=True)
class LinkSpellState:
    """The Life Link points of the cast (`Char.damage` reads them)."""
    points: int = 0


@dataclass(slots=True)
class PactState:
    """`LifeLink.object`: the character this one shares damage with."""
    partner: Any = None


@dataclass(slots=True)
class StasisState:
    """`StasisBuff.stasisAlly`: the ally kept out of the level."""
    ally: Any = None
    buffs: list = field(default_factory=list)


@register
class PowerBuff(BuffType):
    """`PowerOfMany.PowerBuff`: +25% damage dealt, -25% damage taken, and it
    cannot run out while a Beaming Ray boost or Life Link spell buff is on."""
    key = POWER_BUFF
    hook_priority = {"attack_mult": POWER_OF_MANY_MULT_PRIORITY, "incoming_damage": POWER_DAMAGE_PRIORITY}

    def _expire(self, game, entity, buff, floor, floor_id) -> bool:
        if entity.has_buff(BEAMING_RAY_BOOST) or entity.has_buff(LIFE_LINK_SPELL_BUFF):
            entity.buffs.add(self.key, 1.0, buff.level, buff.source_id, buff.stack_mode)
            return False
        if getattr(entity, "type", "") == "light_ally" and entity.is_alive:
            from app.engine.game.buff_types.expiry import _kill
            return _kill(game, entity, floor, floor_id)
        return False

    expire_mob = _expire
    expire_player = _expire

    def attack_mult(self, attacker, buff, dmg, defender):
        boost = attacker.get_buff(BEAMING_RAY_BOOST)
        if boost is not None and defender is not None and boost.state.target_id == defender.id:
            return java_round(dmg * (BEAMING_RAY_BOOST_BASE + BEAMING_RAY_BOOST_PER_POINT * boost.state.points))
        return java_round(dmg * POWER_OF_MANY_ATTACK_MULT)

    def incoming_damage(self, entity, buff, amount, split):
        linked = entity.get_buff(LIFE_LINK_SPELL_BUFF)
        if linked is not None:
            factor = LIFE_LINK_ALLY_DAMAGE_BASE - LIFE_LINK_ALLY_DAMAGE_PER_POINT * linked.state.points
        else:
            factor = POWER_OF_MANY_DAMAGE_TAKEN
        return java_round(amount * factor)


@register
class BeamingRayBoost(BuffType):
    """`BeamingRay.BeamingRayBoost`: the ally strikes `State.target_id` harder (see `PowerBuff`)."""
    key = BEAMING_RAY_BOOST
    State = BoostState


@register
class LifeLinkSpellBuff(BuffType):
    """`LifeLinkSpell.LifeLinkSpellBuff`: marks the ally the Cleric's spells duplicate onto."""
    key = LIFE_LINK_SPELL_BUFF
    State = LinkSpellState


@register
class LifeLinkPact(BuffType):
    """`LifeLink` (the buff the Life Link spell puts on hero and ally): each side
    of the pact takes half of a hit, rounded up. The Dwarf King's own link is
    the separate `life_link` buff."""
    key = LIFE_LINK_PACT
    priority = LIFE_LINK_PRIORITY
    State = PactState

    def incoming_damage(self, entity, buff, amount, split):
        partner = buff.state.partner
        if partner is None or not partner.is_alive:
            entity.buffs.discard(self.key)
            return amount
        if split:
            return amount
        half = -(-amount // 2)
        partner.take_damage(half, is_split_damage=True)
        if not partner.is_alive:
            if hasattr(partner, "split_death"):
                partner.split_death = True
            entity.buffs.discard(self.key)
        return half


@register
class StasisBuff(BuffType):
    """`Stasis.StasisBuff`: holds the Light Ally out of the level; when it
    runs out the ally steps out beside the hero."""
    key = STASIS_BUFF
    State = StasisState

    def expire_player(self, game, entity, buff, floor, floor_id):
        from app.engine.game.cleric_power_of_many import release_stasis_ally
        release_stasis_ally(game, entity, buff)
        return False
