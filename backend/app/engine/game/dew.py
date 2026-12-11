# Copyright (C) 2026 ArtemNikov
#
"""Dew drops healing and shielding the hero (SPD `Dewdrop.consumeDew`,
`Waterskin.execute`)."""

import math

from app.engine.game.buff_types.warrior import java_round
from app.engine.game.charm import inc_barrier
from app.engine.game.constants import DEW_HEAL_FRACTION

_DROP_EPSILON = 0.01


def _barrier(hero) -> int:
    shield = hero.get_shield("barrier")
    return shield.amount if shield is not None else 0


def _max_shield(hero) -> int:
    return java_round(hero.get_total_max_hp() * hero.talents.fold("dew_shield_fraction", 0.0))


def consume_dew(game, hero, quantity: int, force: bool) -> bool:
    """`Dewdrop.consumeDew`: `quantity` drops heal 5% of health each; what a full heal
    leaves over becomes a barrier with Shielding Dew. False when it would do nothing and
    is not `force`d."""
    max_hp = hero.get_total_max_hp()
    effect = java_round(max_hp * DEW_HEAL_FRACTION * quantity)
    heal = min(max_hp - hero.hp, effect)
    shield = 0
    max_shield = _max_shield(hero)
    if max_shield > 0:
        shield = min(effect - heal, max_shield - _barrier(hero))
    if heal <= 0 and shield <= 0:
        return force
    if heal > 0:
        hero.hp += heal
        game.add_event("HEAL", {"target": hero.id, "amount": heal, "x": hero.pos.x, "y": hero.pos.y},
                       floor_id=hero.floor_id)
    if shield > 0:
        inc_barrier(hero, shield)
    return True


def drops_to_drink(hero, volume: int) -> int:
    """`Waterskin.execute(AC_DRINK)`: the drops that heal the hero, plus those that fill the shield."""
    max_hp = hero.get_total_max_hp()
    drops_needed = (1.0 - hero.hp / max_hp) / DEW_HEAL_FRACTION
    fraction = hero.talents.fold("dew_shield_fraction", 0.0)
    max_shield = _max_shield(hero)
    if max_shield > 0:
        missing = (1.0 - _barrier(hero) / max_shield) * fraction
        if missing > 0:
            drops_needed += missing / DEW_HEAL_FRACTION
    return max(1, min(math.ceil(drops_needed - _DROP_EPSILON), volume))
