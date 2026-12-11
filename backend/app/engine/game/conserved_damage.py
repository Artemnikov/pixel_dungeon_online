# Copyright (C) 2026 ArtemNikov
#
"""Port of the upkeep of SPD `Kinetic.ConservedDamage`: each turn the conserved
damage loses `max(2.5%, 0.1)` of itself, until none is left."""

from app.engine.game.constants import TICKS_PER_TURN


def tick_conserved_damage(game, entity) -> None:
    if entity.conserved_damage <= 0:
        entity.conserved_ticks = 0
        return
    entity.conserved_ticks += game.sim_ticks
    while entity.conserved_ticks >= TICKS_PER_TURN:
        entity.conserved_ticks -= TICKS_PER_TURN
        entity.conserved_damage -= max(entity.conserved_damage * 0.025, 0.1)
        if entity.conserved_damage <= 0:
            entity.conserved_damage = 0.0
            entity.conserved_ticks = 0
            return
