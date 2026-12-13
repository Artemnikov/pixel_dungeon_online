# Copyright (C) 2026 ArtemNikov
#
"""AI and combat ability handlers for the 6 Troll Blacksmith MiningLevel mobs:
CrystalSpire, CrystalGuardian, CrystalWisp, GnollGeomancer, GnollSapper, GnollGuard.
"""

from __future__ import annotations

import math
import random
import time
import uuid
from collections import deque
from typing import Dict, List, Optional, Sequence, Set, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position, chebyshev_distance, normal_int_range
from app.engine.entities.blacksmith_quest import (
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
)
from app.engine.entities.buffs import break_stationary_plant_buffs
from app.engine.entities.char_speed import time_scale
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.game.ai_ranged_common import ranged_accuracy_roll, ranged_death_check
from app.engine.game.ai_spd_common import (
    beckon,
    interrupt_players_near,
    is_paralysed,
    mob_attack_cooldown,
    mob_speed,
    visible_enemy,
)
from app.engine.game.boss_targets import arena_players, mob_fov
from app.engine.game.constants import (
    AUTO_MOVE_INTERVAL,
    CRYSTAL_SPIRE_ABILITY_CD,
    CRYSTAL_SPIRE_TELEGRAPH_SECS,
    GAME_LOOP_HZ,
    GAME_TURN_TICKS,
    GNOLL_ABILITY_TELEGRAPH_SECS,
    TARGETED_CELLS_COLOR_RED,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.pin_cushion import drop_stuck_items
from app.engine.game.run_score import QUEST_BLACKSMITH
from app.engine.game.throw_char import throw_along
from app.engine.systems.spd_ballistica import (
    MAGIC_BOLT,
    PROJECTILE,
    STOP_SOLID,
    STOP_TARGET,
    WONT_STOP,
    Ballistica,
    char_lookup,
)

Cell = Tuple[int, int]

_NEIGHBOURS4: Tuple[Cell, ...] = ((0, -1), (1, 0), (0, 1), (-1, 0))
_NEIGHBOURS8: Tuple[Cell, ...] = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)
_NEIGHBOURS9: Tuple[Cell, ...] = ((0, 0),) + _NEIGHBOURS8


def _inside_map(floor: FloorState, x: int, y: int) -> bool:
    return 0 < x < floor.width - 1 and 0 < y < floor.height - 1


def _in_bounds(floor: FloorState, x: int, y: int) -> bool:
    return 0 <= x < floor.width and 0 <= y < floor.height


def _is_solid(floor: FloorState, x: int, y: int) -> bool:
    if not _in_bounds(floor, x, y):
        return True
    if floor.flags is None:
        floor.rebuild_flags()
    return bool(floor.flags.solid[y][x])


def _is_passable(floor: FloorState, x: int, y: int) -> bool:
    if not _in_bounds(floor, x, y):
        return False
    if floor.flags is None:
        floor.rebuild_flags()
    return bool(floor.flags.passable[y][x])


def _bfs_distance_map(
    floor: FloorState,
    origin: Cell,
    *,
    allow_crystals: bool = False,
    flying: bool = False,
) -> Dict[Cell, int]:
    if floor.flags is None:
        floor.rebuild_flags()
    dist: Dict[Cell, int] = {origin: 0}
    queue = deque([origin])
    while queue:
        x, y = queue.popleft()
        d = dist[(x, y)]
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not _in_bounds(floor, nx, ny):
                continue
            ok = floor.flags.passable[ny][nx]
            if not ok and flying and floor.flags.avoid[ny][nx]:
                ok = True
            if not ok and allow_crystals and floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                ok = True
            if ok:
                dist[(nx, ny)] = d + 1
                queue.append((nx, ny))
    return dist


def _bfs_next_step(
    floor: FloorState,
    start: Cell,
    goal: Cell,
    *,
    allow_crystals: bool = False,
    flying: bool = False,
    exclude_mob_id: Optional[str] = None,
) -> Optional[Cell]:
    if start == goal:
        return None
    if floor.flags is None:
        floor.rebuild_flags()
    occupied = {
        (m.pos.x, m.pos.y)
        for m in floor.mobs.values()
        if m.is_alive and m.id != exclude_mob_id
    }
    queue = deque([(start[0], start[1], None)])
    visited = {start}
    while queue:
        x, y, first_step = queue.popleft()
        if (x, y) == goal:
            return first_step
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in visited or not _in_bounds(floor, nx, ny):
                continue
            if (nx, ny) != goal and (nx, ny) in occupied:
                continue
            ok = floor.flags.passable[ny][nx]
            if not ok and flying and floor.flags.avoid[ny][nx]:
                ok = True
            if not ok and allow_crystals and floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                ok = True
            if not ok:
                continue
            visited.add((nx, ny))
            queue.append((nx, ny, first_step if first_step is not None else (dx, dy)))
        if len(visited) > 600:
            break
    return None


def _telegraph_ticks(game, secs: float) -> int:
    if getattr(game, "game_mode", None) == "turnbased":
        return GAME_TURN_TICKS
    return max(1, int(round(secs * GAME_LOOP_HZ)))


def _is_cell_occupied(game, floor: FloorState, floor_id: int, x: int, y: int, exclude_id: Optional[str] = None) -> bool:
    for p in arena_players(game, floor_id):
        if p.id != exclude_id and p.pos.x == x and p.pos.y == y:
            return True
    for m in floor.mobs.values():
        if m.is_alive and m.id != exclude_id and m.pos.x == x and m.pos.y == y:
            return True
    return False


def _find_char_at(game, floor: FloorState, floor_id: int, x: int, y: int):
    for p in arena_players(game, floor_id):
        if p.pos.x == x and p.pos.y == y:
            return p
    for m in floor.mobs.values():
        if m.is_alive and m.pos.x == x and m.pos.y == y:
            return m
    return None


def _spread_diamond_crystal(current: Sequence[Cell], floor: FloorState) -> List[Cell]:
    seen = set(current)
    spread: List[Cell] = []
    for x, y in current:
        for dx, dy in _NEIGHBOURS4:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not _in_bounds(floor, nx, ny):
                continue
            if not _is_solid(floor, nx, ny) or floor.grid[ny][nx] == TileType.MINE_CRYSTAL:
                seen.add((nx, ny))
                spread.append((nx, ny))
    return spread


def _spread_diamond_inside(current: Sequence[Cell], floor: FloorState) -> List[Cell]:
    seen = set(current)
    spread: List[Cell] = []
    for x, y in current:
        for dx, dy in _NEIGHBOURS4:
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen or not _inside_map(floor, nx, ny):
                continue
            seen.add((nx, ny))
            spread.append((nx, ny))
    return spread


# ---------------------------------------------------------------------------
# CrystalSpire
# ---------------------------------------------------------------------------

def _spire_visible_player(game, mob: CrystalSpire, floor_id: int) -> Optional[Player]:
    fov = mob_fov(game, mob, floor_id)
    best = None
    best_dist = None
    for p in arena_players(game, floor_id):
        if p.has_buff("time_stasis"):
            continue
        if (p.pos.x, p.pos.y) not in fov:
            continue
        d = game._get_distance(mob.pos, p.pos)
        if best is None or d < best_dist:
            best, best_dist = p, d
    return best


def _spire_diamond_aoe(mob: CrystalSpire, target: Player, floor: FloorState) -> None:
    mob.targeted_cells.clear()
    aoe: List[Cell] = [(target.pos.x, target.pos.y)]
    aoe.extend(_spread_diamond_crystal(aoe, floor))
    mob.targeted_cells.append(list(aoe))
    if mob.hp < (2 * mob.max_hp) / 3.0:
        aoe.extend(_spread_diamond_crystal(aoe, floor))
        mob.targeted_cells.append(list(aoe))
        if mob.hp < mob.max_hp / 3.0:
            aoe.extend(_spread_diamond_crystal(aoe, floor))
            mob.targeted_cells.append(list(aoe))


def _spire_line_attack(mob: CrystalSpire, target: Player, floor: FloorState) -> None:
    mob.targeted_cells.clear()
    aim = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), WONT_STOP, floor)
    line_cells: List[Cell] = []
    for cx, cy in aim.path[1:8]:
        if not _is_solid(floor, cx, cy) or floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
            line_cells.append((cx, cy))
        else:
            break
    if not line_cells:
        return
    mob.targeted_cells.append(list(line_cells))
    if mob.hp < (2 * mob.max_hp) / 3.0:
        line_cells.extend(_spread_diamond_crystal(line_cells, floor))
        mob.targeted_cells.append(list(line_cells))
        if mob.hp < mob.max_hp / 3.0:
            line_cells.extend(_spread_diamond_crystal(line_cells, floor))
            mob.targeted_cells.append(list(line_cells))


def _resolve_spire_wave(game, mob: CrystalSpire, wave: List[Cell], floor: FloorState, floor_id: int) -> None:
    patches = []
    for cx, cy in wave:
        if not _in_bounds(floor, cx, cy):
            continue
        if (cx, cy) == (mob.pos.x, mob.pos.y):
            continue
        if floor.branch_entrance_pos is not None and (cx, cy) == floor.branch_entrance_pos:
            continue
        ch = _find_char_at(game, floor, floor_id, cx, cy)
        if isinstance(ch, CrystalSpire):
            continue
        if floor.grid[cy][cx] != TileType.MINE_CRYSTAL:
            floor.grid[cy][cx] = TileType.MINE_CRYSTAL
            patches.append({"x": cx, "y": cy, "tile": TileType.MINE_CRYSTAL})

    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

    nearest_player = game._find_nearest_player(mob.pos, floor_id)

    for cx, cy in wave:
        ch = _find_char_at(game, floor, floor_id, cx, cy)
        if ch is None or isinstance(ch, (CrystalWisp, CrystalSpire)):
            continue
        dmg = normal_int_range(6, 15)
        if isinstance(ch, CrystalGuardian):
            dmg += 12
            ch.add_buff("cripple", duration=30.0, level=1, stack_mode="extend")
        elif isinstance(ch, Player):
            game.add_quest_score(QUEST_BLACKSMITH, -100)

        taken = ch.take_damage(dmg)
        game.add_event("DAMAGE", {"target": ch.id, "amount": taken}, floor_id=floor_id)

        if ch.is_alive:
            move_pos = (cx, cy)
            if isinstance(ch, CrystalGuardian) and nearest_player is not None:
                ref = (nearest_player.pos.x, nearest_player.pos.y)
                best_d = math.hypot(cx - ref[0], cy - ref[1])
                for dx, dy in _NEIGHBOURS8:
                    nx, ny = cx + dx, cy + dy
                    if (
                        not _is_solid(floor, nx, ny)
                        and not _is_cell_occupied(game, floor, floor_id, nx, ny, exclude_id=ch.id)
                    ):
                        d = math.hypot(nx - ref[0], ny - ref[1])
                        if d > best_d:
                            best_d = d
                            move_pos = (nx, ny)
            elif "IMMOVABLE" not in (getattr(ch, "properties", None) or ()):
                ref = (mob.pos.x, mob.pos.y)
                best_d = math.hypot(cx - ref[0], cy - ref[1])
                for dx, dy in _NEIGHBOURS8:
                    nx, ny = cx + dx, cy + dy
                    if (
                        not _is_solid(floor, nx, ny)
                        and not _is_cell_occupied(game, floor, floor_id, nx, ny, exclude_id=ch.id)
                    ):
                        d = math.hypot(nx - ref[0], ny - ref[1])
                        if d > best_d:
                            best_d = d
                            move_pos = (nx, ny)
            if move_pos != (cx, cy):
                ch.pos = Position(x=move_pos[0], y=move_pos[1])
                break_stationary_plant_buffs(ch)
                game._invalidate_fov_cache()
                game.add_event("PUSH", {"target": ch.id, "x": move_pos[0], "y": move_pos[1]}, floor_id=floor_id)
                game._process_cell_press(floor, ch, floor_id)
                game._trigger_trap_if_needed(floor, ch, floor_id)
        elif isinstance(ch, MobEntity):
            game._finish_kill(mob, ch, floor, floor_id)

    game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)


def _kill_guardian_from_spire(game, guardian: CrystalGuardian, floor: FloorState, floor_id: int) -> None:
    if not guardian.is_alive:
        return
    guardian.kill_from_spire()
    guardian.die(
        floor_mobs=floor.mobs,
        tile_x=guardian.pos.x,
        tile_y=guardian.pos.y,
        players=list(game._players_on_floor(floor_id)),
    )
    game.add_event("DEATH", {"target": guardian.id}, floor_id=floor_id)
    game.handle_mob_death(guardian, floor, floor_id)


def _update_crystal_spire(game, mob: CrystalSpire, floor: FloorState, floor_id: int) -> bool:
    if mob.targeted_cells:
        mob.pending_wave_ticks -= game.sim_ticks
        if mob.pending_wave_ticks <= 0:
            wave = mob.targeted_cells.pop(0)
            _resolve_spire_wave(game, mob, wave, floor, floor_id)
            if mob.targeted_cells:
                next_wave = mob.targeted_cells[0]
                game.add_event(
                    "TARGETED_CELLS",
                    {
                        "mob": mob.id,
                        "cells": [[x, y] for x, y in next_wave],
                        "color": TARGETED_CELLS_COLOR_RED,
                        "duration": CRYSTAL_SPIRE_TELEGRAPH_SECS,
                    },
                    floor_id=floor_id,
                )
                interrupt_players_near(game, floor_id, next_wave)
                mob.pending_wave_ticks = _telegraph_ticks(game, CRYSTAL_SPIRE_TELEGRAPH_SECS)
        return True

    if mob.hits < 3:
        return True

    target = _spire_visible_player(game, mob, floor_id)
    if target is None:
        return True

    mob.ability_cooldown -= game.sim_ticks / GAME_TURN_TICKS
    if mob.ability_cooldown <= 0:
        if random.randint(0, 1) == 0:
            _spire_diamond_aoe(mob, target, floor)
        else:
            _spire_line_attack(mob, target, floor)

        if mob.targeted_cells and mob.targeted_cells[0]:
            wave0 = mob.targeted_cells[0]
            game.add_event(
                "TARGETED_CELLS",
                {
                    "mob": mob.id,
                    "cells": [[x, y] for x, y in wave0],
                    "color": TARGETED_CELLS_COLOR_RED,
                    "duration": CRYSTAL_SPIRE_TELEGRAPH_SECS,
                },
                floor_id=floor_id,
            )
            interrupt_players_near(game, floor_id, wave0)
            mob.pending_wave_ticks = _telegraph_ticks(game, CRYSTAL_SPIRE_TELEGRAPH_SECS)

        mob.ability_cooldown += CRYSTAL_SPIRE_ABILITY_CD

    return True


# ---------------------------------------------------------------------------
# CrystalGuardian
# ---------------------------------------------------------------------------

def _update_crystal_guardian(game, mob: CrystalGuardian, floor: FloorState, floor_id: int) -> bool:
    if mob.recovering:
        if mob.pin_cushion:
            drop_stuck_items(mob, floor)
        mob.recover_ticks += game.sim_ticks
        while mob.recover_ticks >= GAME_TURN_TICKS and mob.recovering:
            mob.recover_ticks -= GAME_TURN_TICKS
            heal = min(5, mob.max_hp - mob.hp)
            if heal > 0:
                mob.hp += heal
                game.add_event(
                    "HEAL",
                    {"target": mob.id, "amount": heal, "x": mob.pos.x, "y": mob.pos.y},
                    floor_id=floor_id,
                )
            if mob.hp >= mob.max_hp:
                mob.hp = mob.max_hp
                mob.recovering = False
                mob.recover_ticks = 0
        return True

    if floor.flags is None:
        floor.rebuild_flags()
    if _in_bounds(floor, mob.pos.x, mob.pos.y) and not floor.flags.open_space[mob.pos.y][mob.pos.x]:
        mob.speed = 0.25
    else:
        mob.speed = 1.0

    if mob.ai_state in ("sleeping", "idle"):
        target = visible_enemy(game, mob, floor, floor_id)
        if target is None:
            return True
        dist_map = _bfs_distance_map(floor, (target.pos.x, target.pos.y), allow_crystals=False)
        if (mob.pos.x, mob.pos.y) not in dist_map:
            return True
        mob.ai_state = "hunting"

    if is_paralysed(mob):
        return True

    if mob.ai_state == "hunting":
        target = visible_enemy(game, mob, floor, floor_id)
        goal: Optional[Cell] = None
        if target is not None:
            if game._get_distance(mob.pos, target.pos) <= 1:
                return False
            goal = (target.pos.x, target.pos.y)
        elif mob.last_known_target_pos is not None:
            goal = (mob.last_known_target_pos.x, mob.last_known_target_pos.y)
        else:
            wander_targets = getattr(game, "_mob_wander_targets", {})
            if mob.id in wander_targets:
                goal = wander_targets[mob.id]

        if goal is not None and goal != (mob.pos.x, mob.pos.y):
            normal_dist = _bfs_distance_map(floor, goal, allow_crystals=False).get((mob.pos.x, mob.pos.y))
            direct = chebyshev_distance(mob.pos.x, mob.pos.y, goal[0], goal[1])
            if normal_dist is None or normal_dist > 2 * direct:
                move_times = getattr(game, "_mob_move_times", None)
                if move_times is None:
                    move_times = game._mob_move_times = {}
                now = time.time()
                move_interval = 2 * AUTO_MOVE_INTERVAL / max(0.1, mob_speed(mob)) / time_scale(mob)
                if now - move_times.get(mob.id, 0.0) >= move_interval:
                    step = _bfs_next_step(
                        floor,
                        (mob.pos.x, mob.pos.y),
                        goal,
                        allow_crystals=True,
                        exclude_mob_id=mob.id,
                    )
                    if step is not None:
                        move_times[mob.id] = now
                        game.move_entity(mob.id, step[0], step[1])
                        return True
                else:
                    return True

    return False


# ---------------------------------------------------------------------------
# CrystalWisp
# ---------------------------------------------------------------------------

def _crystal_wisp_zap(game, mob: CrystalWisp, target, floor_id: int) -> None:
    if getattr(mob, "invisible", 0) > 0:
        mob.invisible = 0
    mob.last_attack_time = time.time()

    game.add_event(
        "RANGED_ATTACK",
        {
            "source": mob.id,
            "x": mob.pos.x,
            "y": mob.pos.y,
            "target_x": target.pos.x,
            "target_y": target.pos.y,
            "projectile": "light_missile",
            "beam_type": "light_beam",
            "crit": False,
            "grim_proc": False,
            "sound": "ZAP",
        },
        floor_id=floor_id,
    )
    game.add_event("PLAY_SOUND", {"sound": "ZAP", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)

    if not ranged_accuracy_roll(game, mob, target, floor_id):
        return

    dmg = round(normal_int_range(5, 10) * getattr(mob, "asc_mod", 1.0))
    dealt = target.take_magic_damage(dmg)
    game.add_event(
        "ATTACK",
        {
            "source": mob.id,
            "target": target.id,
            "damage": dealt,
            "surprise": False,
            "crit": False,
            "grim_proc": False,
        },
        floor_id=floor_id,
    )
    game.add_event("DAMAGE", {"target": target.id, "amount": dealt}, floor_id=floor_id)
    ranged_death_check(game, target, floor_id)


def _update_crystal_wisp(game, mob: CrystalWisp, floor: FloorState, floor_id: int) -> bool:
    if is_paralysed(mob):
        return True

    target = visible_enemy(game, mob, floor, floor_id)
    if target is not None and mob.ai_state in ("sleeping", "idle", "wandering"):
        mob.ai_state = "hunting"

    if target is not None:
        dist = game._get_distance(mob.pos, target.pos)
        if dist <= 1:
            return False
        finder = char_lookup(game, floor, floor_id)
        aim = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), MAGIC_BOLT, floor, finder)
        if aim.collision_pos == (target.pos.x, target.pos.y):
            cooldown = mob_attack_cooldown(mob)
            if game.attack_ready(mob, cooldown):
                _crystal_wisp_zap(game, mob, target, floor_id)
            return True

    # Phase through MINE_CRYSTAL when chasing or moving toward beckon/last-seen goal.
    goal: Optional[Cell] = None
    if target is not None:
        goal = (target.pos.x, target.pos.y)
    elif mob.ai_state == "hunting" and mob.last_known_target_pos is not None:
        goal = (mob.last_known_target_pos.x, mob.last_known_target_pos.y)
    else:
        wander_targets = getattr(game, "_mob_wander_targets", {})
        if mob.id in wander_targets:
            goal = wander_targets[mob.id]

    if goal is not None and goal != (mob.pos.x, mob.pos.y):
        normal_step = game._get_next_step_to(mob.pos, Position(x=goal[0], y=goal[1]), floor_id=floor_id, flying=True)
        if normal_step is None:
            move_times = getattr(game, "_mob_move_times", None)
            if move_times is None:
                move_times = game._mob_move_times = {}
            now = time.time()
            move_interval = 2 * AUTO_MOVE_INTERVAL / max(0.1, mob_speed(mob)) / time_scale(mob)
            if now - move_times.get(mob.id, 0.0) >= move_interval:
                step = _bfs_next_step(
                    floor,
                    (mob.pos.x, mob.pos.y),
                    goal,
                    allow_crystals=True,
                    flying=True,
                    exclude_mob_id=mob.id,
                )
                if step is not None:
                    move_times[mob.id] = now
                    game.move_entity(mob.id, step[0], step[1])
                    return True
            else:
                return True

    return False


# ---------------------------------------------------------------------------
# GnollGeomancer & GnollSapper shared rock abilities
# ---------------------------------------------------------------------------

def _cell_near_barricade(floor: FloorState, x: int, y: int, include_self: bool = True) -> bool:
    offsets = _NEIGHBOURS9 if include_self else _NEIGHBOURS8
    for dx, dy in offsets:
        nx, ny = x + dx, y + dy
        if not _in_bounds(floor, nx, ny):
            continue
        if floor.grid[ny][nx] == TileType.BARRICADE:
            return True
        if floor.branch_entrance_pos is not None and (nx, ny) == floor.branch_entrance_pos:
            return True
    return False


def _prep_rock_throw_attack(
    game,
    target,
    source: MobEntity,
    floor: FloorState,
    floor_id: int,
    exclude_cells: Optional[Set[Cell]] = None,
) -> Optional[Ballistica]:
    fov = mob_fov(game, source, floor_id)
    excluded: Set[Cell] = set(exclude_cells or ())
    for m in floor.mobs.values():
        if not m.is_alive:
            continue
        pb = getattr(m, "pending_boulders", None)
        if pb:
            for c in pb.get("sources", ()):
                excluded.add((c[0], c[1]))

    finder = char_lookup(game, floor, floor_id)
    candidates: List[Cell] = []
    for cx, cy in fov:
        if (cx, cy) in excluded:
            continue
        if not _in_bounds(floor, cx, cy) or floor.grid[cy][cx] != TileType.MINE_BOULDER:
            continue
        aim = Ballistica((cx, cy), (target.pos.x, target.pos.y), PROJECTILE, floor, finder)
        if aim.collision_pos == (target.pos.x, target.pos.y):
            candidates.append((cx, cy))

    if not candidates:
        return None

    best = min(candidates, key=lambda c: math.hypot(c[0] - target.pos.x, c[1] - target.pos.y))
    return Ballistica(best, (target.pos.x, target.pos.y), PROJECTILE, floor, finder)


def _do_rock_throw_attack(
    game,
    source: MobEntity,
    sources: List[Cell],
    target_pos: Cell,
    floor: FloorState,
    floor_id: int,
) -> None:
    knocked: Set[str] = set()
    patches = []

    for sx, sy in sources:
        if not _in_bounds(floor, sx, sy) or floor.grid[sy][sx] != TileType.MINE_BOULDER:
            continue
        floor.grid[sy][sx] = TileType.FLOOR
        patches.append({"x": sx, "y": sy, "tile": TileType.FLOOR})
        floor.rebuild_flags()
        game._invalidate_fov_cache()

        finder = char_lookup(game, floor, floor_id)
        rock_path = Ballistica((sx, sy), target_pos, MAGIC_BOLT, floor, finder)
        ix, iy = rock_path.collision_pos

        game.add_event(
            "RANGED_ATTACK",
            {
                "source": source.id,
                "x": sx,
                "y": sy,
                "target_x": ix,
                "target_y": iy,
                "projectile": "boulder",
                "crit": False,
                "grim_proc": False,
                "sound": "ROCKS",
            },
            floor_id=floor_id,
        )
        game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": ix, "y": iy}, floor_id=floor_id)

        ch = _find_char_at(game, floor, floor_id, ix, iy)
        if ch is not None and not isinstance(ch, GnollGeomancer):
            dmg = normal_int_range(6, 12)
            taken = ch.take_damage(dmg)
            game.add_event("DAMAGE", {"target": ch.id, "amount": taken}, floor_id=floor_id)
            if isinstance(ch, Player):
                game.add_quest_score(QUEST_BLACKSMITH, -100)
                game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
            else:
                game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 500}, floor_id=floor_id)

            if ch.is_alive:
                para_dur = 10.0 if isinstance(ch, GnollGuard) else 3.0
                ch.add_buff("paralysis", duration=para_dur, level=1, stack_mode="extend")
                if ch.id not in knocked and len(rock_path.path) > rock_path.dist + 1:
                    next_cell = rock_path.path[rock_path.dist + 1]
                    throw_along(
                        game, floor, floor_id, ch, next_cell, 1,
                        False, False, game.add_event,
                    )
                    knocked.add(ch.id)
            elif isinstance(ch, MobEntity):
                game._finish_kill(source, ch, floor, floor_id)
        elif ch is None:
            game.trigger_trap_at(floor, ix, iy, floor_id)

    if patches:
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)


def _prep_rockfall_attack(
    game,
    target,
    source: MobEntity,
    floor: FloorState,
    floor_id: int,
    radius: int,
    avoid_barricades: bool = True,
) -> bool:
    rcx, rcy = target.pos.x, target.pos.y

    safe_cell: Optional[Cell] = None
    for _ in range(40):
        ox, oy = random.choice(_NEIGHBOURS8)
        cand = (rcx + ox, rcy + oy)
        if not _in_bounds(floor, cand[0], cand[1]) or cand == (source.pos.x, source.pos.y):
            continue
        if _is_solid(floor, cand[0], cand[1]) and random.randrange(5) != 0:
            continue
        if cand in floor.traps and random.randrange(5) != 0:
            continue
        safe_cell = cand
        break

    if safe_cell is None:
        fallback = [
            (rcx + ox, rcy + oy)
            for ox, oy in _NEIGHBOURS8
            if _in_bounds(floor, rcx + ox, rcy + oy) and (rcx + ox, rcy + oy) != (source.pos.x, source.pos.y)
        ]
        safe_cell = random.choice(fallback) if fallback else (rcx, rcy)

    rock_cells: List[Cell] = []
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            cx, cy = rcx + dx, rcy + dy
            if not _inside_map(floor, cx, cy):
                continue
            if avoid_barricades and _cell_near_barricade(floor, cx, cy, include_self=True):
                continue
            if _is_solid(floor, cx, cy) or (cx, cy) == safe_cell:
                continue
            ch = _find_char_at(game, floor, floor_id, cx, cy)
            if isinstance(ch, GnollGeomancer):
                continue
            if isinstance(source, GnollGeomancer) and isinstance(ch, GnollSapper):
                continue
            d = max(abs(dx), abs(dy))
            if random.randrange(1 + d // 2) == 0:
                rock_cells.append((cx, cy))

    if rock_cells:
        game.add_event(
            "TARGETED_CELLS",
            {
                "mob": source.id,
                "cells": [[x, y] for x, y in rock_cells],
                "color": TARGETED_CELLS_COLOR_RED,
                "duration": GNOLL_ABILITY_TELEGRAPH_SECS,
            },
            floor_id=floor_id,
        )
        interrupt_players_near(game, floor_id, rock_cells)

    source.pending_rockfall = {
        "cells": rock_cells,
        "ticks_left": _telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
    }
    return True


def _resolve_rockfall(game, source: MobEntity, cells: List[Cell], floor: FloorState, floor_id: int) -> None:
    patches = []
    for cx, cy in cells:
        if not _in_bounds(floor, cx, cy):
            continue
        ch = _find_char_at(game, floor, floor_id, cx, cy)
        if ch is not None and not isinstance(ch, GnollGeomancer):
            dmg = normal_int_range(6, 12)
            taken = ch.take_damage(dmg)
            game.add_event("DAMAGE", {"target": ch.id, "amount": taken}, floor_id=floor_id)
            if isinstance(ch, Player):
                game.add_quest_score(QUEST_BLACKSMITH, -100)
            if ch.is_alive:
                para_dur = 10.0 if isinstance(ch, GnollGuard) else 3.0
                ch.add_buff("paralysis", duration=para_dur, level=1, stack_mode="extend")
            elif isinstance(ch, MobEntity):
                game._finish_kill(source, ch, floor, floor_id)
        elif ch is None:
            near_entrance = (
                floor.branch_entrance_pos is not None
                and chebyshev_distance(cx, cy, floor.branch_entrance_pos[0], floor.branch_entrance_pos[1]) <= 1
            )
            if (
                not _is_solid(floor, cx, cy)
                and floor.grid[cy][cx] != TileType.FLOOR_WOOD
                and not near_entrance
                and (cx, cy) not in floor.traps
                and (cx, cy) not in floor.plants
                and random.randrange(3) == 0
            ):
                floor.grid[cy][cx] = TileType.MINE_BOULDER
                patches.append({"x": cx, "y": cy, "tile": TileType.MINE_BOULDER})

    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": source.pos.x, "y": source.pos.y}, floor_id=floor_id)


def _tick_gnoll_pending_abilities(game, mob: MobEntity, floor: FloorState, floor_id: int) -> None:
    pb = getattr(mob, "pending_boulders", None)
    if pb:
        pb["ticks_left"] -= game.sim_ticks
        if pb["ticks_left"] <= 0:
            mob.pending_boulders = None
            _do_rock_throw_attack(
                game,
                mob,
                [tuple(c) for c in pb.get("sources", ())],
                tuple(pb["target"]),
                floor,
                floor_id,
            )

    pr = getattr(mob, "pending_rockfall", None)
    if pr:
        pr["ticks_left"] -= game.sim_ticks
        if pr["ticks_left"] <= 0:
            mob.pending_rockfall = None
            _resolve_rockfall(game, mob, [tuple(c) for c in pr.get("cells", ())], floor, floor_id)


# ---------------------------------------------------------------------------
# GnollGeomancer
# ---------------------------------------------------------------------------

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
    if path.dist > 12:
        dash_pos = path.path[12]

    if _is_cell_occupied(game, floor, floor_id, dash_pos[0], dash_pos[1], exclude_id=mob.id) or dash_pos in floor.traps:
        candidates = [
            (dash_pos[0] + dx, dash_pos[1] + dy)
            for dx, dy in _NEIGHBOURS8
            if _inside_map(floor, dash_pos[0] + dx, dash_pos[1] + dy)
            and not _is_cell_occupied(game, floor, floor_id, dash_pos[0] + dx, dash_pos[1] + dy, exclude_id=mob.id)
            and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.traps
        ]
        if candidates:
            dash_pos = random.choice(candidates)

    spawns[closest_idx] = None

    path = Ballistica((mob.pos.x, mob.pos.y), dash_pos, STOP_TARGET, floor)
    cells: List[Cell] = list(path.path[: path.dist + 1])
    for _ in range(3):
        cells.extend(_spread_diamond_inside(cells, floor))
    exterior_cells = _spread_diamond_inside(cells, floor)

    patches = []
    if floor.flags is None:
        floor.rebuild_flags()

    for cx, cy in cells:
        if not _inside_map(floor, cx, cy):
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
        if not _inside_map(floor, cx, cy):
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
            and not _is_cell_occupied(game, floor, floor_id, cx, cy)
        ):
            floor.grid[cy][cx] = TileType.MINE_BOULDER
            patches.append({"x": cx, "y": cy, "tile": TileType.MINE_BOULDER})

    if floor.grid[dash_pos[1]][dash_pos[0]] != TileType.EMPTY_DECO and _is_solid(floor, dash_pos[0], dash_pos[1]):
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
                    for dx, dy in _NEIGHBOURS8
                    if _inside_map(floor, dash_pos[0] + dx, dash_pos[1] + dy)
                    and not _is_solid(floor, dash_pos[0] + dx, dash_pos[1] + dy)
                    and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.traps
                    and (dash_pos[0] + dx, dash_pos[1] + dy) not in floor.plants
                    and not _is_cell_occupied(game, floor, floor_id, dash_pos[0] + dx, dash_pos[1] + dy)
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


def _maybe_flush_geomancer_dash(game, target, floor: FloorState, floor_id: int) -> None:
    if isinstance(target, GnollGeomancer) and target.is_alive and target.pending_dash:
        target.pending_dash = False
        carve_rock_and_dash(game, target, floor, floor_id)


def _sync_partner(mob, floor: FloorState) -> Optional[MobEntity]:
    if not mob.partner_id:
        return None
    partner = floor.mobs.get(mob.partner_id)
    if partner is None or not partner.is_alive:
        mob.partner_id = None
        return None
    return partner


def _update_gnoll_geomancer(game, mob: GnollGeomancer, floor: FloorState, floor_id: int) -> bool:
    _init_sapper_spawns(mob, floor)
    partner = _sync_partner(mob, floor)

    if mob.pending_dash:
        mob.pending_dash = False
        carve_rock_and_dash(game, mob, floor, floor_id)

    _tick_gnoll_pending_abilities(game, mob, floor, floor_id)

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
        target_near_barricade = _cell_near_barricade(floor, target.pos.x, target.pos.y, include_self=False)
        hp_bracket = max(1, mob.max_hp // 3)
        cur_bracket = min(2, mob.hp // hp_bracket)

        aim = _prep_rock_throw_attack(game, target, mob, floor, floor_id)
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
                cur_aim = _prep_rock_throw_attack(game, target, mob, floor, floor_id, exclude_cells=used)

            if warn_cells:
                game.add_event(
                    "TARGETED_CELLS",
                    {
                        "mob": mob.id,
                        "cells": [[x, y] for x, y in warn_cells],
                        "color": TARGETED_CELLS_COLOR_RED,
                        "duration": GNOLL_ABILITY_TELEGRAPH_SECS,
                    },
                    floor_id=floor_id,
                )
                interrupt_players_near(game, floor_id, warn_cells)
            mob.pending_boulders = {
                "sources": sources,
                "target": (target.pos.x, target.pos.y),
                "ticks_left": _telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
            }
            mob.ability_cooldown = float(normal_int_range(3, 5))
        else:
            radius = max(2, 6 - 2 * cur_bracket)
            _prep_rockfall_attack(game, target, mob, floor, floor_id, radius=radius, avoid_barricades=True)
            mob.last_was_rockfall = True
            mob.ability_cooldown = float(normal_int_range(3, 5))

    return True


# ---------------------------------------------------------------------------
# GnollSapper
# ---------------------------------------------------------------------------

def _update_gnoll_sapper(game, mob: GnollSapper, floor: FloorState, floor_id: int) -> bool:
    if mob.spawn_pos is None:
        mob.spawn_pos = (mob.pos.x, mob.pos.y)

    _tick_gnoll_pending_abilities(game, mob, floor, floor_id)

    partner = _sync_partner(mob, floor)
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
            target_near_barricade = _cell_near_barricade(floor, target.pos.x, target.pos.y, include_self=False)
            aim = _prep_rock_throw_attack(game, target, mob, floor, floor_id)
            if aim is not None and (target_near_barricade or mob.last_was_rockfall or random.randint(0, 1) == 0):
                mob.last_was_rockfall = False
                src = aim.source_pos
                wp = Ballistica(src, aim.collision_pos, STOP_SOLID, floor)
                warn_cells = list(wp.path[: wp.dist + 1])
                game.add_event(
                    "TARGETED_CELLS",
                    {
                        "mob": mob.id,
                        "cells": [[x, y] for x, y in warn_cells],
                        "color": TARGETED_CELLS_COLOR_RED,
                        "duration": GNOLL_ABILITY_TELEGRAPH_SECS,
                    },
                    floor_id=floor_id,
                )
                interrupt_players_near(game, floor_id, warn_cells)
                mob.pending_boulders = {
                    "sources": [src],
                    "target": (target.pos.x, target.pos.y),
                    "ticks_left": _telegraph_ticks(game, GNOLL_ABILITY_TELEGRAPH_SECS),
                }
                mob.ability_cooldown = float(normal_int_range(4, 6))
                return True
            elif _prep_rockfall_attack(game, target, mob, floor, floor_id, radius=2, avoid_barricades=True):
                mob.last_was_rockfall = True
                mob.ability_cooldown = float(normal_int_range(4, 6))
                return True

        if dist <= 1:
            return False
        return True

    # Out of sight: stay within 3 tiles of spawn_pos.
    sp = mob.spawn_pos
    if chebyshev_distance(mob.pos.x, mob.pos.y, sp[0], sp[1]) > 3:
        move_times = getattr(game, "_mob_move_times", None)
        if move_times is None:
            move_times = game._mob_move_times = {}
        now = time.time()
        move_interval = 2 * AUTO_MOVE_INTERVAL / max(0.1, mob_speed(mob)) / time_scale(mob)
        if now - move_times.get(mob.id, 0.0) >= move_interval:
            step = _bfs_next_step(floor, (mob.pos.x, mob.pos.y), sp, exclude_mob_id=mob.id)
            if step is not None:
                move_times[mob.id] = now
                game.move_entity(mob.id, step[0], step[1])
    return True


# ---------------------------------------------------------------------------
# GnollGuard
# ---------------------------------------------------------------------------

def _gnoll_guard_can_spear_reach(game, mob: GnollGuard, target, floor: FloorState, floor_id: int) -> bool:
    dist = game._get_distance(mob.pos, target.pos)
    if dist != 2:
        return False
    finder = char_lookup(game, floor, floor_id)
    b1 = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), PROJECTILE, floor, finder)
    if b1.collision_pos != (target.pos.x, target.pos.y):
        return False
    b2 = Ballistica((target.pos.x, target.pos.y), (mob.pos.x, mob.pos.y), PROJECTILE, floor, finder)
    return b2.collision_pos == (mob.pos.x, mob.pos.y)


def _update_gnoll_guard(game, mob: GnollGuard, floor: FloorState, floor_id: int) -> bool:
    partner = _sync_partner(mob, floor)
    if is_paralysed(mob):
        return True

    if mob.ai_state in ("sleeping", "idle"):
        return False

    target = visible_enemy(game, mob, floor, floor_id)
    if target is not None and _gnoll_guard_can_spear_reach(game, mob, target, floor, floor_id):
        cooldown = mob_attack_cooldown(mob)
        if game.attack_ready(mob, cooldown):
            mob._spear_reach_attack = True
            try:
                game.move_entity(mob.id, target.pos.x - mob.pos.x, target.pos.y - mob.pos.y)
            finally:
                mob._spear_reach_attack = False
        return True

    if target is None and mob.ai_state == "wandering" and partner is not None:
        beckon(game, mob, (partner.pos.x, partner.pos.y))

    return False
