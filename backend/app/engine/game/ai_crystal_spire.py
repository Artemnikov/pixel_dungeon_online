# Copyright (C) 2026 ArtemNikov
#
"""Crystal Spire (actors/mobs/CrystalSpire.java): pickaxe interaction, the
telegraphed crystal waves and the death shatter."""

from __future__ import annotations

import math
import random
from typing import List, Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position, normal_int_range
from app.engine.entities.buffs import break_stationary_plant_buffs
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.game.boss_targets import arena_players, mob_fov
from app.engine.game.constants import (
    CRYSTAL_SPIRE_ABILITY_CD,
    CRYSTAL_SPIRE_AWAKEN_HITS,
    CRYSTAL_SPIRE_DAMAGE_MAX,
    CRYSTAL_SPIRE_DAMAGE_MIN,
    CRYSTAL_SPIRE_TELEGRAPH_SECS,
    CRYSTAL_SPIRE_WAVE_HP_THIRDS,
    GAME_TURN_TICKS,
)
from app.engine.game.floor_state import FloorState
from app.engine.game.mining_common import (
    NEIGHBOURS8,
    Cell,
    announce_targeted_cells,
    bfs_distance_map,
    find_char_at,
    in_bounds,
    is_cell_occupied,
    is_solid,
    spread_diamond_crystal,
    telegraph_ticks,
)
from app.engine.systems.spd_ballistica import WONT_STOP, Ballistica

LINE_ATTACK_LENGTH = 7


def _hp_below_thirds(mob, thirds: int) -> bool:
    return mob.hp < (thirds * mob.max_hp) / 3.0


def _spire_visible_player(game, mob, floor_id: int) -> Optional[Player]:
    fov = mob_fov(game, mob, floor_id)
    visible = [
        p for p in arena_players(game, floor_id)
        if not p.has_buff("time_stasis") and (p.pos.x, p.pos.y) in fov
    ]
    return min(visible, key=lambda p: game._get_distance(mob.pos, p.pos), default=None)


def _queue_waves(mob, cells: List[Cell], floor: FloorState) -> None:
    mob.targeted_cells.append(list(cells))
    for thirds in CRYSTAL_SPIRE_WAVE_HP_THIRDS:
        if not _hp_below_thirds(mob, thirds):
            return
        cells.extend(spread_diamond_crystal(cells, floor))
        mob.targeted_cells.append(list(cells))


def _spire_diamond_aoe(mob, target: Player, floor: FloorState) -> None:
    mob.targeted_cells.clear()
    aoe: List[Cell] = [(target.pos.x, target.pos.y)]
    aoe.extend(spread_diamond_crystal(aoe, floor))
    _queue_waves(mob, aoe, floor)


def _spire_line_attack(mob, target: Player, floor: FloorState) -> None:
    mob.targeted_cells.clear()
    aim = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), WONT_STOP, floor)
    line_cells: List[Cell] = []
    for cx, cy in aim.path[1:LINE_ATTACK_LENGTH + 1]:
        if is_solid(floor, cx, cy) and floor.grid[cy][cx] != TileType.MINE_CRYSTAL:
            break
        line_cells.append((cx, cy))
    if line_cells:
        _queue_waves(mob, line_cells, floor)


SPIRE_ATTACKS = (_spire_diamond_aoe, _spire_line_attack)


def _farthest_neighbour(game, floor: FloorState, floor_id: int, ch, cell: Cell, ref: Cell) -> Cell:
    cx, cy = cell
    move_pos = cell
    best_d = math.hypot(cx - ref[0], cy - ref[1])
    for dx, dy in NEIGHBOURS8:
        nx, ny = cx + dx, cy + dy
        if (
            not is_solid(floor, nx, ny)
            and not is_cell_occupied(game, floor, floor_id, nx, ny, exclude_id=ch.id)
        ):
            d = math.hypot(nx - ref[0], ny - ref[1])
            if d > best_d:
                best_d = d
                move_pos = (nx, ny)
    return move_pos


def _crystallise(game, mob, wave: List[Cell], floor: FloorState, floor_id: int) -> None:
    patches = []
    for cx, cy in wave:
        if not in_bounds(floor, cx, cy) or (cx, cy) == (mob.pos.x, mob.pos.y):
            continue
        if (cx, cy) == floor.branch_entrance_pos or floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
            continue
        floor.grid[cy][cx] = TileType.MINE_CRYSTAL
        patches.append({"x": cx, "y": cy, "tile": TileType.MINE_CRYSTAL})

    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)


def _push_back(game, ch, move_pos: Cell, floor: FloorState, floor_id: int) -> None:
    ch.pos = Position(x=move_pos[0], y=move_pos[1])
    break_stationary_plant_buffs(ch)
    game._invalidate_fov_cache()
    game.add_event("PUSH", {"target": ch.id, "x": move_pos[0], "y": move_pos[1]}, floor_id=floor_id)
    game._process_cell_press(floor, ch, floor_id)
    game._trigger_trap_if_needed(floor, ch, floor_id)


def _strike_char(game, mob, ch, nearest_player, floor: FloorState, floor_id: int) -> None:
    dmg = normal_int_range(CRYSTAL_SPIRE_DAMAGE_MIN, CRYSTAL_SPIRE_DAMAGE_MAX) + ch.crystal_wave_bonus_damage
    ch.on_crystal_wave_hit(game)

    taken = ch.take_damage(dmg)
    game.add_event("DAMAGE", {"target": ch.id, "amount": taken}, floor_id=floor_id)

    if not ch.is_alive:
        if isinstance(ch, MobEntity):
            game._finish_kill(mob, ch, floor, floor_id)
        return
    ref = ch.crystal_wave_push_from(mob, nearest_player)
    if ref is None:
        return
    cell = (ch.pos.x, ch.pos.y)
    move_pos = _farthest_neighbour(game, floor, floor_id, ch, cell, ref)
    if move_pos != cell:
        _push_back(game, ch, move_pos, floor, floor_id)


def _resolve_spire_wave(game, mob, wave: List[Cell], floor: FloorState, floor_id: int) -> None:
    _crystallise(game, mob, wave, floor, floor_id)

    nearest_player = game._find_nearest_player(mob.pos, floor_id)

    for cx, cy in wave:
        ch = find_char_at(game, floor, floor_id, cx, cy)
        if ch is None or ch.crystal_wave_immune:
            continue
        _strike_char(game, mob, ch, nearest_player, floor, floor_id)

    game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 700}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)


def _announce_wave(game, mob, floor_id: int) -> None:
    announce_targeted_cells(game, mob, mob.targeted_cells[0], floor_id, CRYSTAL_SPIRE_TELEGRAPH_SECS)
    mob.pending_wave_ticks = telegraph_ticks(game, CRYSTAL_SPIRE_TELEGRAPH_SECS)


def update_crystal_spire(game, mob, floor: FloorState, floor_id: int) -> None:
    if mob.targeted_cells:
        mob.pending_wave_ticks -= game.sim_ticks
        if mob.pending_wave_ticks <= 0:
            wave = mob.targeted_cells.pop(0)
            _resolve_spire_wave(game, mob, wave, floor, floor_id)
            if mob.targeted_cells:
                _announce_wave(game, mob, floor_id)
        return

    if mob.hits < CRYSTAL_SPIRE_AWAKEN_HITS:
        return

    target = _spire_visible_player(game, mob, floor_id)
    if target is None:
        return

    mob.ability_cooldown -= game.sim_ticks / GAME_TURN_TICKS
    if mob.ability_cooldown <= 0:
        SPIRE_ATTACKS[random.randint(0, 1)](mob, target, floor)

        if mob.targeted_cells and mob.targeted_cells[0]:
            _announce_wave(game, mob, floor_id)

        mob.ability_cooldown += CRYSTAL_SPIRE_ABILITY_CD


def _hum(game, player, floor_id: int) -> None:
    game.add_event(
        "MESSAGE",
        {"text": "The crystal spire hums with an ominous resonance..."},
        floor_id=floor_id,
        player_id=player.id,
    )
    game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 700}, floor_id=floor_id)


def _awaken(game, mob, floor_id: int) -> None:
    mob.faction = Faction.DUNGEON
    mob.ai_state = "hunting"
    mob.ability_cooldown = 1.0
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
    game.add_event(
        "MESSAGE",
        {"text": "The crystal spire shudders violently and awakens!"},
        floor_id=floor_id,
    )


def _rouse_followers(game, mob, player, floor: FloorState) -> None:
    spire_cell = (mob.pos.x, mob.pos.y)
    dist_map = bfs_distance_map(floor, spire_cell, allow_crystals=True)
    for other in floor.mobs.values():
        if other.is_alive:
            other.on_spire_roused(game, spire_cell, dist_map, player)


def spire_pickaxe_strike(game, mob, player, floor: FloorState, dmg: int, next_attack_in_ms: int) -> bool:
    floor_id = floor.floor_id
    taken = mob.take_pickaxe_damage(dmg)
    mob.ability_cooldown -= taken / 10.0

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

    if mob.is_alive:
        game.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
    if not mob.is_alive:
        game._finish_kill(player, mob, floor, floor_id)

    mob.hits += 1
    if mob.hits == 1:
        _hum(game, player, floor_id)
    if mob.hits == CRYSTAL_SPIRE_AWAKEN_HITS:
        _awaken(game, mob, floor_id)
    if mob.hits >= CRYSTAL_SPIRE_AWAKEN_HITS:
        _rouse_followers(game, mob, player, floor)

    return True


def spire_death_effects(game, mob, floor: FloorState, floor_id: int) -> None:
    game.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
    game.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)

    spire_fov = set(game.get_visible_tiles(mob.pos, radius=game._view_distance(mob), floor_id=floor_id))
    patches = []
    for cx, cy in spire_fov:
        if 0 <= cx < floor.width and 0 <= cy < floor.height and floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
            floor.grid[cy][cx] = TileType.FLOOR
            patches.append({"x": cx, "y": cy, "tile": TileType.FLOOR})
    if patches:
        floor.rebuild_flags()
        game._invalidate_fov_cache()
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

    for other in list(floor.mobs.values()):
        if other.is_alive and other.id != mob.id and (other.pos.x, other.pos.y) in spire_fov:
            other.on_spire_death(game, floor, floor_id)
