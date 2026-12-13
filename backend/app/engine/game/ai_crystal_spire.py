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
from app.engine.entities.blacksmith_quest import (
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
)
from app.engine.entities.buffs import break_stationary_plant_buffs
from app.engine.entities.player import Mob as MobEntity, Player
from app.engine.game.ai_spd_common import beckon
from app.engine.game.boss_targets import arena_players, mob_fov
from app.engine.game.constants import (
    BLACKSMITH_QUEST_HIT_SCORE_PENALTY,
    CRYSTAL_SPIRE_ABILITY_CD,
    CRYSTAL_SPIRE_DAMAGE_MAX,
    CRYSTAL_SPIRE_DAMAGE_MIN,
    CRYSTAL_SPIRE_GUARDIAN_BONUS_DAMAGE,
    CRYSTAL_SPIRE_GUARDIAN_CRIPPLE_SECS,
    CRYSTAL_SPIRE_TELEGRAPH_SECS,
    CRYSTAL_SPIRE_WAVE2_HP_THIRDS,
    CRYSTAL_SPIRE_WAVE3_HP_THIRDS,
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
from app.engine.game.run_score import QUEST_BLACKSMITH
from app.engine.systems.spd_ballistica import WONT_STOP, Ballistica


def _hp_below_thirds(mob: CrystalSpire, thirds: int) -> bool:
    return mob.hp < (thirds * mob.max_hp) / 3.0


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
    aoe.extend(spread_diamond_crystal(aoe, floor))
    mob.targeted_cells.append(list(aoe))
    if _hp_below_thirds(mob, CRYSTAL_SPIRE_WAVE2_HP_THIRDS):
        aoe.extend(spread_diamond_crystal(aoe, floor))
        mob.targeted_cells.append(list(aoe))
        if _hp_below_thirds(mob, CRYSTAL_SPIRE_WAVE3_HP_THIRDS):
            aoe.extend(spread_diamond_crystal(aoe, floor))
            mob.targeted_cells.append(list(aoe))


def _spire_line_attack(mob: CrystalSpire, target: Player, floor: FloorState) -> None:
    mob.targeted_cells.clear()
    aim = Ballistica((mob.pos.x, mob.pos.y), (target.pos.x, target.pos.y), WONT_STOP, floor)
    line_cells: List[Cell] = []
    for cx, cy in aim.path[1:8]:
        if not is_solid(floor, cx, cy) or floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
            line_cells.append((cx, cy))
        else:
            break
    if not line_cells:
        return
    mob.targeted_cells.append(list(line_cells))
    if _hp_below_thirds(mob, CRYSTAL_SPIRE_WAVE2_HP_THIRDS):
        line_cells.extend(spread_diamond_crystal(line_cells, floor))
        mob.targeted_cells.append(list(line_cells))
        if _hp_below_thirds(mob, CRYSTAL_SPIRE_WAVE3_HP_THIRDS):
            line_cells.extend(spread_diamond_crystal(line_cells, floor))
            mob.targeted_cells.append(list(line_cells))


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


def _resolve_spire_wave(game, mob: CrystalSpire, wave: List[Cell], floor: FloorState, floor_id: int) -> None:
    patches = []
    for cx, cy in wave:
        if not in_bounds(floor, cx, cy):
            continue
        if (cx, cy) == (mob.pos.x, mob.pos.y):
            continue
        if floor.branch_entrance_pos is not None and (cx, cy) == floor.branch_entrance_pos:
            continue
        ch = find_char_at(game, floor, floor_id, cx, cy)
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
        ch = find_char_at(game, floor, floor_id, cx, cy)
        if ch is None or isinstance(ch, (CrystalWisp, CrystalSpire)):
            continue
        dmg = normal_int_range(CRYSTAL_SPIRE_DAMAGE_MIN, CRYSTAL_SPIRE_DAMAGE_MAX)
        if isinstance(ch, CrystalGuardian):
            dmg += CRYSTAL_SPIRE_GUARDIAN_BONUS_DAMAGE
            ch.add_buff("cripple", duration=CRYSTAL_SPIRE_GUARDIAN_CRIPPLE_SECS, level=1, stack_mode="extend")
        elif isinstance(ch, Player):
            game.add_quest_score(QUEST_BLACKSMITH, BLACKSMITH_QUEST_HIT_SCORE_PENALTY)

        taken = ch.take_damage(dmg)
        game.add_event("DAMAGE", {"target": ch.id, "amount": taken}, floor_id=floor_id)

        if ch.is_alive:
            move_pos = (cx, cy)
            if isinstance(ch, CrystalGuardian) and nearest_player is not None:
                ref = (nearest_player.pos.x, nearest_player.pos.y)
                move_pos = _farthest_neighbour(game, floor, floor_id, ch, (cx, cy), ref)
            elif "IMMOVABLE" not in (getattr(ch, "properties", None) or ()):
                ref = (mob.pos.x, mob.pos.y)
                move_pos = _farthest_neighbour(game, floor, floor_id, ch, (cx, cy), ref)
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


def kill_guardian_from_spire(game, guardian: CrystalGuardian, floor: FloorState, floor_id: int) -> None:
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


def update_crystal_spire(game, mob: CrystalSpire, floor: FloorState, floor_id: int) -> bool:
    if mob.targeted_cells:
        mob.pending_wave_ticks -= game.sim_ticks
        if mob.pending_wave_ticks <= 0:
            wave = mob.targeted_cells.pop(0)
            _resolve_spire_wave(game, mob, wave, floor, floor_id)
            if mob.targeted_cells:
                announce_targeted_cells(game, mob, mob.targeted_cells[0], floor_id, CRYSTAL_SPIRE_TELEGRAPH_SECS)
                mob.pending_wave_ticks = telegraph_ticks(game, CRYSTAL_SPIRE_TELEGRAPH_SECS)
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
            announce_targeted_cells(game, mob, mob.targeted_cells[0], floor_id, CRYSTAL_SPIRE_TELEGRAPH_SECS)
            mob.pending_wave_ticks = telegraph_ticks(game, CRYSTAL_SPIRE_TELEGRAPH_SECS)

        mob.ability_cooldown += CRYSTAL_SPIRE_ABILITY_CD

    return True


def spire_pickaxe_strike(game, mob: CrystalSpire, player, floor: FloorState, dmg: int, next_attack_in_ms: int) -> bool:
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
    else:
        game._finish_kill(player, mob, floor, floor_id)

    mob.hits += 1
    if mob.hits == 1:
        game.add_event(
            "MESSAGE",
            {"text": "The crystal spire hums with an ominous resonance..."},
            floor_id=floor_id,
            player_id=player.id,
        )
        game.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 700}, floor_id=floor_id)
    elif mob.hits >= 3:
        if mob.hits == 3:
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

        affecting_guardians = False
        spire_cell = (mob.pos.x, mob.pos.y)
        for other in floor.mobs.values():
            if not other.is_alive:
                continue
            if isinstance(other, CrystalWisp):
                if other.ai_state != "hunting":
                    beckon(game, other, spire_cell)
            elif isinstance(other, CrystalGuardian):
                if other.ai_state != "hunting":
                    affecting_guardians = True

        if affecting_guardians:
            dist_map = bfs_distance_map(floor, spire_cell, allow_crystals=True)
            for other in floor.mobs.values():
                if not other.is_alive or not isinstance(other, CrystalGuardian):
                    continue
                d = dist_map.get((other.pos.x, other.pos.y), 999)
                if other.ai_state in ("sleeping", "idle"):
                    other.ai_state = "hunting"
                    other.aggro_target_id = player.id
                    beckon(game, other, spire_cell)
                    if d < 20:
                        other.add_buff("paralysis", duration=float(20 - d), level=1, stack_mode="extend")
                elif other.ai_state != "hunting":
                    other.ai_state = "hunting"
                    other.aggro_target_id = player.id
                    beckon(game, other, spire_cell)
                    if d > 8 and d < 999:
                        other.add_buff("haste", duration=float(round((d - 8) / 2.0)), level=1, stack_mode="extend")

    return True


def spire_death_effects(game, mob: CrystalSpire, floor: FloorState, floor_id: int) -> None:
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
        if not other.is_alive or other.id == mob.id:
            continue
        if (other.pos.x, other.pos.y) in spire_fov:
            if isinstance(other, CrystalGuardian):
                kill_guardian_from_spire(game, other, floor, floor_id)
            elif isinstance(other, CrystalWisp):
                other.add_buff("blindness", duration=5.0, level=1, stack_mode="extend")
