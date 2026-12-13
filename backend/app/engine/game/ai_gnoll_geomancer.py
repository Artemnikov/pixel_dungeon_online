# Copyright (C) 2026 ArtemNikov
#
"""Gnoll Geomancer (actors/mobs/GnollGeomancer.java): pickaxe interaction,
rock throw / rockfall rotation, the carving dash and the death collapse."""

from __future__ import annotations

import math
import random
import uuid
from typing import List, Optional, Set

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position, chebyshev_distance, normal_int_range
from app.engine.entities.blacksmith_quest import (
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
    PendingBoulders,
)
from app.engine.entities.items.consumables import DarkGold
from app.engine.game.ai_gnoll_rocks import (
    prep_rock_throw_attack,
    prep_rockfall_attack,
    tick_gnoll_pending_abilities,
)
from app.engine.game.ai_spd_common import beckon, is_paralysed, visible_enemy
from app.engine.game.constants import (
    GAME_TURN_TICKS,
    GEOMANCER_ABILITY_CD_MAX,
    GEOMANCER_ABILITY_CD_MIN,
    GEOMANCER_DASH_RANGE,
    GNOLL_ABILITY_TELEGRAPH_SECS,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    NEIGHBOURS8,
    Cell,
    announce_targeted_cells,
    cell_near_barricade,
    inside_map,
    is_cell_occupied,
    is_solid,
    spread_diamond_inside,
    sync_partner,
    telegraph_ticks,
)
from app.engine.systems.spd_ballistica import STOP_SOLID, STOP_TARGET, Ballistica


def _init_sapper_spawns(mob: GnollGeomancer, floor: FloorState) -> None:
    if mob.sapper_spawns is not None:
        return
    spawns: List[Optional[Cell]] = []
    for m in floor.mobs.values():
        if isinstance(m, GnollSapper):
            sp = m.spawn_pos if m.spawn_pos is not None else (m.pos.x, m.pos.y)
            m.spawn_pos = sp
            spawns.append(sp)
            if len(spawns) == 3:
                break
    mob.sapper_spawns = spawns


def _find_sapper_by_spawn(floor: FloorState, spawn_pos: Cell) -> Optional[GnollSapper]:
    for m in floor.mobs.values():
        if isinstance(m, GnollSapper) and m.is_alive:
            sp = m.spawn_pos if m.spawn_pos is not None else (m.pos.x, m.pos.y)
            if sp == spawn_pos:
                return m
    return None


def carve_rock_and_dash(game, mob: GnollGeomancer, floor: FloorState, floor_id: int) -> bool:
    _init_sapper_spawns(mob, floor)
    spawns = mob.sapper_spawns or []

    closest_idx = -1
    closest_pos: Optional[Cell] = None
    closest_alive = False
    for i, sp in enumerate(spawns):
        if sp is None:
            continue
        sapper_alive = _find_sapper_by_spawn(floor, sp) is not None
        if closest_pos is None:
            closest_idx, closest_pos, closest_alive = i, sp, sapper_alive
            continue
        d_cheb = chebyshev_distance(mob.pos.x, mob.pos.y, sp[0], sp[1])
        d_true = math.hypot(sp[0] - mob.pos.x, sp[1] - mob.pos.y)
        best_true = math.hypot(closest_pos[0] - mob.pos.x, closest_pos[1] - mob.pos.y)
        if (sapper_alive and not closest_alive and d_cheb <= 16) or d_true < best_true:
            closest_idx, closest_pos, closest_alive = i, sp, sapper_alive

    if closest_pos is None:
        return False

    dash_pos = closest_pos
    path = Ballistica((mob.pos.x, mob.pos.y), dash_pos, STOP_TARGET, floor)
    if path.dist > GEOMANCER_DASH_RANGE:
        dash_pos = path.path[GEOMANCER_DASH_RANGE]

    if is_cell_occupied(game, floor, floor_id, dash_pos[0], dash_pos[1], exclude_id=mob.id) or dash_pos in floor.traps:
        candidates = [
            (dash_pos[0] + dx, dash_pos[1] + dy)
            for dx, dy in NEIGHBOURS8
            if inside_map(floor, dash_pos[0] + dx, dash_pos[1] + dy)
            and not is_cell_occupied(game, floor, floor_id, dash_pos[0] + dx, dash_pos[1] + dy, exclude_id=mob.id)
            and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.traps
        ]
        if candidates:
            dash_pos = random.choice(candidates)

    spawns[closest_idx] = None

    path = Ballistica((mob.pos.x, mob.pos.y), dash_pos, STOP_TARGET, floor)
    cells: List[Cell] = list(path.path[: path.dist + 1])
    for _ in range(3):
        cells.extend(spread_diamond_inside(cells, floor))
    exterior_cells = spread_diamond_inside(cells, floor)

    patches = []
    if floor.flags is None:
        floor.rebuild_flags()

    for cx, cy in cells:
        if not inside_map(floor, cx, cy):
            continue
        t = floor.grid[cy][cx]
        if t == TileType.WALL_DECO:
            gold = DarkGold(id=str(uuid.uuid4()), quantity=1, pos=Position(x=cx, y=cy))
            floor.items[gold.id] = gold
            floor.grid[cy][cx] = TileType.EMPTY_DECO
            patches.append({"x": cx, "y": cy, "tile": TileType.EMPTY_DECO})
        elif floor.flags.solid[cy][cx]:
            new_tile = TileType.MINE_BOULDER if random.randrange(3) == 0 else TileType.EMPTY_DECO
            floor.grid[cy][cx] = new_tile
            patches.append({"x": cx, "y": cy, "tile": new_tile})
        elif t in (TileType.HIGH_GRASS, TileType.FURROWED_GRASS):
            floor.grid[cy][cx] = TileType.FLOOR_GRASS
            patches.append({"x": cx, "y": cy, "tile": TileType.FLOOR_GRASS})

    for cx, cy in exterior_cells:
        if not inside_map(floor, cx, cy):
            continue
        near_entrance = (
            floor.branch_entrance_pos is not None
            and chebyshev_distance(cx, cy, floor.branch_entrance_pos[0], floor.branch_entrance_pos[1]) <= 1
        )
        if (
            not floor.flags.solid[cy][cx]
            and floor.grid[cy][cx] != TileType.FLOOR_WOOD
            and not near_entrance
            and (cx, cy) not in floor.traps
            and (cx, cy) not in floor.plants
            and not is_cell_occupied(game, floor, floor_id, cx, cy)
        ):
            floor.grid[cy][cx] = TileType.MINE_BOULDER
            patches.append({"x": cx, "y": cy, "tile": TileType.MINE_BOULDER})

    if floor.grid[dash_pos[1]][dash_pos[0]] != TileType.EMPTY_DECO and is_solid(floor, dash_pos[0], dash_pos[1]):
        floor.grid[dash_pos[1]][dash_pos[0]] = TileType.EMPTY_DECO
        patches.append({"x": dash_pos[0], "y": dash_pos[1], "tile": TileType.EMPTY_DECO})

    floor.rebuild_flags()
    game._invalidate_fov_cache()
    if patches:
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)
    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": dash_pos[0], "y": dash_pos[1]}, floor_id=floor_id)

    mob.pos = Position(x=dash_pos[0], y=dash_pos[1])
    mob.ability_cooldown = 1.0
    game.add_event("PUSH", {"target": mob.id, "x": dash_pos[0], "y": dash_pos[1]}, floor_id=floor_id)

    if closest_alive:
        sapper = _find_sapper_by_spawn(floor, closest_pos)
        if sapper is not None:
            old_partner = floor.mobs.get(sapper.partner_id) if sapper.partner_id else None
            if old_partner is not None and getattr(old_partner, "partner_id", None) == sapper.id:
                old_partner.partner_id = None
            sapper.partner_id = mob.id
            mob.partner_id = sapper.id

            if chebyshev_distance(sapper.pos.x, sapper.pos.y, dash_pos[0], dash_pos[1]) > 3:
                cands = [
                    (dash_pos[0] + dx, dash_pos[1] + dy)
                    for dx, dy in NEIGHBOURS8
                    if inside_map(floor, dash_pos[0] + dx, dash_pos[1] + dy)
                    and not is_solid(floor, dash_pos[0] + dx, dash_pos[1] + dy)
                    and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.traps
                    and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.plants
                    and not is_cell_occupied(game, floor, floor_id, dash_pos[0] + dx, dash_pos[1] + dy)
                ]
                if cands:
                    new_sp = random.choice(cands)
                    cands.remove(new_sp)
                    sapper.pos = Position(x=new_sp[0], y=new_sp[1])
                    sapper.spawn_pos = new_sp
                    game.add_event("PUSH", {"target": sapper.id, "x": new_sp[0], "y": new_sp[1]}, floor_id=floor_id)
                    if isinstance(old_partner, GnollGuard) and old_partner.is_alive and cands:
                        guard_pos = random.choice(cands)
                        old_partner.pos = Position(x=guard_pos[0], y=guard_pos[1])
                        game.add_event("PUSH", {"target": old_partner.id, "x": guard_pos[0], "y": guard_pos[1]}, floor_id=floor_id)
    return True


def update_gnoll_geomancer(game, mob: GnollGeomancer, floor: FloorState, floor_id: int) -> bool:
    _init_sapper_spawns(mob, floor)
    partner = sync_partner(mob, floor)

    if mob.pending_dash:
        mob.pending_dash = False
        carve_rock_and_dash(game, mob, floor, floor_id)

    tick_gnoll_pending_abilities(game, mob, floor, floor_id)

    if mob.ai_state == "sleeping":
        return True

    if is_paralysed(mob):
        return True

    target = visible_enemy(game, mob, floor, floor_id)
    if target is None:
        return True

    if partner is not None and isinstance(partner, GnollSapper):
        partner.ai_state = "hunting"
        partner.aggro_target_id = target.id

    dt_turns = game.sim_ticks / GAME_TURN_TICKS
    dist = game._get_distance(mob.pos, target.pos)
    if (dist > 2 or partner is not None) and mob.rock_armor > 0 and not target.has_buff("paralysis"):
        dt_turns *= 2.0
    mob.ability_cooldown -= dt_turns

    if mob.ability_cooldown <= 0 and not mob.pending_boulders and not mob.pending_rockfall:
        target_near_barricade = cell_near_barricade(floor, target.pos.x, target.pos.y, include_self=False)
        hp_bracket = max(1, mob.max_hp // 3)
        cur_bracket = min(2, mob.hp // hp_bracket)

        aim = prep_rock_throw_attack(game, target, mob, floor, floor_id)
        if aim is not None and (target_near_barricade or mob.last_was_rockfall or random.randint(0, 1) == 0):
            mob.last_was_rockfall = False
            max_boulders = max(1, 3 - cur_bracket)
            sources: List[Cell] = []
            warn_cells: List[Cell] = []
            warn_seen: Set[Cell] = set()
            used: Set[Cell] = set()

            cur_aim = aim
            for _ in range(max_boulders):
                if cur_aim is None:
                    break
                src = cur_aim.source_pos
                sources.append(src)
                used.add(src)
                wp = Ballistica(src, cur_aim.collision_pos, STOP_SOLID, floor)
                for c in wp.path[: wp.dist + 1]:
                    if c not in warn_seen:
                        warn_seen.add(c)
                        warn_cells.append(c)
                cur_aim = prep_rock_throw_attack(game, target, mob, floor, floor_id, exclude_cells=used)

            if warn_cells:
                announce_targeted_cells(game, mob, warn_cells, floor_id, GNOLL_ABILITY_TELEGRAPH_SECS)
            mob.pending_boulders = PendingBoulders(
                sources=sources,
                target=(target.pos.x, target.pos.y),
                ticks_left=telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
            )
            mob.ability_cooldown = float(normal_int_range(GEOMANCER_ABILITY_CD_MIN, GEOMANCER_ABILITY_CD_MAX))
        else:
            radius = max(2, 6 - 2 * cur_bracket)
            prep_rockfall_attack(game, target, mob, floor, floor_id, radius=radius, avoid_barricades=True)
            mob.last_was_rockfall = True
            mob.ability_cooldown = float(normal_int_range(GEOMANCER_ABILITY_CD_MIN, GEOMANCER_ABILITY_CD_MAX))

    return True


def geomancer_pickaxe_strike(game, mob: GnollGeomancer, player, floor: FloorState, dmg: int, next_attack_in_ms: int) -> bool:
    floor_id = floor.floor_id
    was_sleeping = mob.ai_state == "sleeping"
    live_partner = sync_partner(mob, floor)
    if live_partner is not None:
        taken = 0
        game.add_event(
            "MESSAGE",
            {"text": "The gnoll geomancer is shielded by its sapper!"},
            floor_id=floor_id,
            player_id=player.id,
        )
    else:
        taken = mob.take_pickaxe_damage(dmg, was_sleeping=was_sleeping)

    game.add_event(
        "ATTACK",
        {
            "source": player.id,
            "target": mob.id,
            "damage": taken,
            "surprise": False,
            "crit": False,
            "grim_proc": False,
            "next_attack_in_ms": next_attack_in_ms,
        },
        floor_id=floor_id,
    )
    if taken > 0:
        game.add_event("DAMAGE", {"target": mob.id, "amount": taken}, floor_id=floor_id)

    mob.hits += 1
    if mob.hits == 1:
        game.add_event(
            "MESSAGE",
            {"text": "The gnoll geomancer stirs inside its rocky shell..."},
            floor_id=floor_id,
            player_id=player.id,
        )
    if mob.hits == 3:
        was_sleeping = False
        game.add_event(
            "MESSAGE",
            {"text": "The gnoll geomancer bursts awake!"},
            floor_id=floor_id,
        )
        carve_rock_and_dash(game, mob, floor, floor_id)
        mob.ai_state = "hunting"
        mob.aggro_target_id = player.id
        for other in floor.mobs.values():
            if not other.is_alive:
                continue
            if isinstance(other, GnollGuard):
                other.ai_state = "hunting"
                other.aggro_target_id = player.id
                if sync_partner(other, floor) is None:
                    beckon(game, other, (mob.pos.x, mob.pos.y))
            elif isinstance(other, GnollSapper):
                other.ai_state = "hunting"
                other.aggro_target_id = player.id

    if was_sleeping:
        mob.ai_state = "sleeping"

    return True


def geomancer_death_effects(game, mob: GnollGeomancer, floor: FloorState, floor_id: int) -> None:
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)

    patches = []
    for y in range(floor.height):
        for x in range(floor.width):
            if floor.grid[y][x] == TileType.MINE_BOULDER and math.hypot(x - mob.pos.x, y - mob.pos.y) <= 6.0:
                floor.grid[y][x] = TileType.EMPTY_DECO
                patches.append({"x": x, "y": y, "tile": TileType.EMPTY_DECO})
    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)
