# Copyright (C) 2026 ArtemNikov
#
"""Gnoll Sapper (actors/mobs/GnollSapper.java): rock throw / rockfall rotation
while its Geomancer partner is shielded, otherwise idling near its spawn."""

from __future__ import annotations

import random

from app.engine.entities.base import Position, chebyshev_distance, normal_int_range
from app.engine.entities.blacksmith_quest import GnollSapper, PendingBoulders
from app.engine.game.ai_gnoll_rocks import (
    prep_rock_throw_attack,
    prep_rockfall_attack,
    tick_gnoll_pending_abilities,
)
from app.engine.game.ai_spd_common import is_paralysed, visible_enemy
from app.engine.game.constants import (
    GAME_TURN_TICKS,
    GNOLL_ABILITY_TELEGRAPH_SECS,
    SAPPER_ABILITY_CD_MAX,
    SAPPER_ABILITY_CD_MIN,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    announce_targeted_cells,
    cell_near_barricade,
    sync_partner,
    telegraph_ticks,
    throttled_step_toward,
)
from app.engine.systems.spd_ballistica import STOP_SOLID, Ballistica


def update_gnoll_sapper(game, mob: GnollSapper, floor: FloorState, floor_id: int) -> bool:
    if mob.spawn_pos is None:
        mob.spawn_pos = (mob.pos.x, mob.pos.y)

    tick_gnoll_pending_abilities(game, mob, floor, floor_id)

    partner = sync_partner(mob, floor)
    if partner is not None and partner.faction != mob.faction:
        if getattr(partner, "partner_id", None) == mob.id:
            partner.partner_id = None
        mob.partner_id = None
        partner = None

    if is_paralysed(mob):
        return True

    target = visible_enemy(game, mob, floor, floor_id)
    if mob.ai_state in ("sleeping", "idle"):
        if target is None:
            return True
        mob.ai_state = "hunting"

    if target is not None:
        dist = game._get_distance(mob.pos, target.pos)
        if partner is not None and dist <= 3:
            if partner.ai_state in ("sleeping", "idle"):
                partner.ai_state = "hunting"
            if target.id != partner.id:
                partner.aggro_target_id = target.id
                partner.last_known_target_pos = Position(x=target.pos.x, y=target.pos.y)

        mob.ability_cooldown -= game.sim_ticks / GAME_TURN_TICKS
        if mob.ability_cooldown <= 0 and not mob.pending_boulders and not mob.pending_rockfall:
            target_near_barricade = cell_near_barricade(floor, target.pos.x, target.pos.y, include_self=False)
            aim = prep_rock_throw_attack(game, target, mob, floor, floor_id)
            if aim is not None and (target_near_barricade or mob.last_was_rockfall or random.randint(0, 1) == 0):
                mob.last_was_rockfall = False
                src = aim.source_pos
                wp = Ballistica(src, aim.collision_pos, STOP_SOLID, floor)
                warn_cells = list(wp.path[: wp.dist + 1])
                announce_targeted_cells(game, mob, warn_cells, floor_id, GNOLL_ABILITY_TELEGRAPH_SECS)
                mob.pending_boulders = PendingBoulders(
                    sources=[src],
                    target=(target.pos.x, target.pos.y),
                    ticks_left=telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
                )
                mob.ability_cooldown = float(normal_int_range(SAPPER_ABILITY_CD_MIN, SAPPER_ABILITY_CD_MAX))
                return True
            elif prep_rockfall_attack(game, target, mob, floor, floor_id, radius=2, avoid_barricades=True):
                mob.last_was_rockfall = True
                mob.ability_cooldown = float(normal_int_range(SAPPER_ABILITY_CD_MIN, SAPPER_ABILITY_CD_MAX))
                return True

        if dist <= 1:
            return False
        return True

    # Out of sight: stay within 3 tiles of spawn_pos.
    sp = mob.spawn_pos
    if chebyshev_distance(mob.pos.x, mob.pos.y, sp[0], sp[1]) > 3:
        throttled_step_toward(game, mob, floor, sp)
    return True
