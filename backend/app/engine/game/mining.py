# Copyright (C) 2026 ArtemNikov
#
"""Troll Blacksmith MiningLevel Pickaxe mining and boss-strike mechanics
(Hero.actMine, CrystalSpire.interact, GnollGeomancer.interact)."""

from __future__ import annotations

import time
import uuid
from typing import Optional

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position, chebyshev_distance, normal_int_range
from app.engine.entities.blacksmith_quest import (
    CrystalGuardian,
    CrystalSpire,
    CrystalWisp,
    GnollGeomancer,
    GnollGuard,
    GnollSapper,
)
from app.engine.entities.items.consumables import DarkGold
from app.engine.entities.items.equip import MeleeWeapon
from app.engine.game.ai_mining import _bfs_distance_map, _sync_partner, carve_rock_and_dash
from app.engine.game.ai_spd_common import beckon
from app.engine.game.buff_types.weapon_abilities import augment_damage
from app.engine.game.constants import (
    HUNGER_STARVING,
    MINING_BASE_HUNGER,
    MINING_WALL_EXTRA_HUNGER,
    is_mining_floor,
)
from app.engine.game.visited_cells import refresh_visited
from app.engine.systems.combat import _dispel_stealth

_NEIGHBOURS8 = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)

MINEABLE_TILES = frozenset({
    TileType.WALL,
    TileType.WALL_DECO,
    TileType.MINE_CRYSTAL,
    TileType.MINE_BOULDER,
})


def is_pickaxe(item) -> bool:
    return isinstance(item, MeleeWeapon) and getattr(item, "name", "") == "Pickaxe"


def is_mineable_tile(tile: int) -> bool:
    return tile in MINEABLE_TILES


class MiningMixin:
    def player_has_pickaxe(self, player) -> Optional[MeleeWeapon]:
        for item in player.belongings.all_items():
            if is_pickaxe(item):
                return item
        return None

    def is_mineable_tile(self, tile: int) -> bool:
        return is_mineable_tile(tile)

    def _mine_tile(self, player, floor, nx: int, ny: int) -> bool:
        if not is_mining_floor(floor.floor_id):
            return False
        if not (0 < nx < floor.width - 1 and 0 < ny < floor.height - 1):
            return False
        tile = floor.grid[ny][nx]
        if not is_mineable_tile(tile):
            return False
        if self.player_has_pickaxe(player) is None:
            return False

        step_dur = player.get_step_duration()
        player.action_until = max(player.action_until, time.time() + step_dur)
        self.spend_hero(player, 1.0)

        floor_id = floor.floor_id
        patches = []
        shattered_crystals = False

        crystal_adjacent = False
        for dx, dy in _NEIGHBOURS8:
            cx, cy = nx + dx, ny + dy
            if 0 < cx < floor.width - 1 and 0 < cy < floor.height - 1:
                if floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
                    crystal_adjacent = True
                    break

        if tile == TileType.WALL_DECO:
            crystal_adjacent = False
            player.hunger = min(HUNGER_STARVING + 50.0, player.hunger + MINING_BASE_HUNGER)
            floor.grid[ny][nx] = TileType.EMPTY_DECO
            patches.append({"x": nx, "y": ny, "tile": TileType.EMPTY_DECO})

            gold = DarkGold(id=str(uuid.uuid4()), quantity=1)
            if not player.belongings.backpack.collect(gold):
                gold.pos = Position(x=player.pos.x, y=player.pos.y)
                floor.items[gold.id] = gold
            else:
                total_gold = sum(
                    it.quantity for it in player.belongings.all_items() if isinstance(it, DarkGold)
                )
                if total_gold > 0 and total_gold % 5 == 0:
                    self.add_event(
                        "MESSAGE",
                        {"text": f"You now have {total_gold} dark gold ore."},
                        floor_id=floor_id,
                        player_id=player.id,
                    )
            self.add_event("PLAY_SOUND", {"sound": "EVOKE", "x": nx, "y": ny}, floor_id=floor_id)

        elif tile == TileType.WALL:
            player.hunger = min(
                HUNGER_STARVING + 50.0,
                player.hunger + MINING_BASE_HUNGER + MINING_WALL_EXTRA_HUNGER,
            )
            floor.grid[ny][nx] = TileType.EMPTY_DECO
            patches.append({"x": nx, "y": ny, "tile": TileType.EMPTY_DECO})
            self.add_event("PLAY_SOUND", {"sound": "MINE", "x": nx, "y": ny}, floor_id=floor_id)

        elif tile == TileType.MINE_CRYSTAL:
            player.hunger = min(HUNGER_STARVING + 50.0, player.hunger + MINING_BASE_HUNGER)
            floor.grid[ny][nx] = TileType.FLOOR
            patches.append({"x": nx, "y": ny, "tile": TileType.FLOOR})
            self.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": nx, "y": ny}, floor_id=floor_id)

        elif tile == TileType.MINE_BOULDER:
            player.hunger = min(HUNGER_STARVING + 50.0, player.hunger + MINING_BASE_HUNGER)
            floor.grid[ny][nx] = TileType.EMPTY_DECO
            patches.append({"x": nx, "y": ny, "tile": TileType.EMPTY_DECO})
            self.add_event("PLAY_SOUND", {"sound": "MINE", "x": nx, "y": ny}, floor_id=floor_id)

        if crystal_adjacent:
            for dx, dy in _NEIGHBOURS8:
                cx, cy = nx + dx, ny + dy
                if 0 < cx < floor.width - 1 and 0 < cy < floor.height - 1:
                    if floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
                        floor.grid[cy][cx] = TileType.FLOOR
                        patches.append({"x": cx, "y": cy, "tile": TileType.FLOOR})
                        shattered_crystals = True

        self.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)
        if shattered_crystals:
            self.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": nx, "y": ny}, floor_id=floor_id)

        floor.rebuild_flags()
        self._invalidate_fov_cache()
        refresh_visited(self, player, floor)

        if shattered_crystals:
            for mob in floor.mobs.values():
                if not mob.is_alive or not isinstance(mob, (CrystalWisp, CrystalGuardian)):
                    continue
                if isinstance(mob, CrystalGuardian) and mob.recovering:
                    continue
                if chebyshev_distance(mob.pos.x, mob.pos.y, nx, ny) <= 8:
                    if mob.ai_state in ("sleeping", "idle"):
                        mob.ai_state = "wandering"
                    mob.last_known_target_pos = Position(x=nx, y=ny)
                    beckon(self, mob, (nx, ny))

        return True

    def _strike_mine_boss_with_pickaxe(self, player, mob, floor) -> bool:
        floor_id = floor.floor_id
        pickaxe = self.player_has_pickaxe(player)
        if pickaxe is None:
            self.add_event(
                "MESSAGE",
                {"text": "You need a pickaxe to break through this!"},
                floor_id=floor_id,
                player_id=player.id,
            )
            return False

        cooldown = float(getattr(pickaxe, "attack_cooldown", 1.0))
        if not self.attack_ready(player, cooldown):
            return False

        now = time.time()
        player.last_attack_time = now
        self.spend_hero(player, cooldown)
        _dispel_stealth(player)

        lvl = pickaxe.buffed_lvl()
        raw_roll = normal_int_range(pickaxe.dmg_min(lvl), pickaxe.dmg_max(lvl))
        dmg = max(1, augment_damage(pickaxe, raw_roll))
        next_attack_in_ms = round(max(0.0, now + cooldown - time.time()) * 1000)

        self.add_event("PLAY_SOUND", {"sound": "MINE", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)

        if isinstance(mob, CrystalSpire):
            taken = mob.take_pickaxe_damage(dmg)
            mob.ability_cooldown -= taken / 10.0

            self.add_event(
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
                self.add_event("DAMAGE", {"target": mob.id, "amount": taken}, floor_id=floor_id)

            if mob.is_alive:
                self.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            else:
                self._finish_kill(player, mob, floor, floor_id)

            mob.hits += 1
            if mob.hits == 1:
                self.add_event(
                    "MESSAGE",
                    {"text": "The crystal spire hums with an ominous resonance..."},
                    floor_id=floor_id,
                    player_id=player.id,
                )
                self.add_event("SCREEN_SHAKE", {"intensity": 1, "duration_ms": 700}, floor_id=floor_id)
            elif mob.hits >= 3:
                if mob.hits == 3:
                    mob.faction = Faction.DUNGEON
                    mob.ai_state = "hunting"
                    mob.ability_cooldown = 1.0
                    self.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
                    self.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)
                    self.add_event(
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
                            beckon(self, other, spire_cell)
                    elif isinstance(other, CrystalGuardian):
                        if other.ai_state != "hunting":
                            affecting_guardians = True

                if affecting_guardians:
                    dist_map = _bfs_distance_map(floor, spire_cell, allow_crystals=True)
                    for other in floor.mobs.values():
                        if not other.is_alive or not isinstance(other, CrystalGuardian):
                            continue
                        d = dist_map.get((other.pos.x, other.pos.y), 999)
                        if other.ai_state in ("sleeping", "idle"):
                            other.ai_state = "hunting"
                            other.aggro_target_id = player.id
                            beckon(self, other, spire_cell)
                            if d < 20:
                                other.add_buff("paralysis", duration=float(20 - d), level=1, stack_mode="extend")
                        elif other.ai_state != "hunting":
                            other.ai_state = "hunting"
                            other.aggro_target_id = player.id
                            beckon(self, other, spire_cell)
                            if d > 8 and d < 999:
                                other.add_buff("haste", duration=float(round((d - 8) / 2.0)), level=1, stack_mode="extend")

            return True

        if isinstance(mob, GnollGeomancer) and mob.rock_armor > 0:
            was_sleeping = mob.ai_state == "sleeping"
            live_partner = _sync_partner(mob, floor)
            if live_partner is not None:
                taken = 0
                self.add_event(
                    "MESSAGE",
                    {"text": "The gnoll geomancer is shielded by its sapper!"},
                    floor_id=floor_id,
                    player_id=player.id,
                )
            else:
                taken = mob.take_pickaxe_damage(dmg, was_sleeping=was_sleeping)

            self.add_event(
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
                self.add_event("DAMAGE", {"target": mob.id, "amount": taken}, floor_id=floor_id)

            mob.hits += 1
            if mob.hits == 1:
                self.add_event(
                    "MESSAGE",
                    {"text": "The gnoll geomancer stirs inside its rocky shell..."},
                    floor_id=floor_id,
                    player_id=player.id,
                )
            if mob.hits == 3:
                was_sleeping = False
                self.add_event(
                    "MESSAGE",
                    {"text": "The gnoll geomancer bursts awake!"},
                    floor_id=floor_id,
                )
                carve_rock_and_dash(self, mob, floor, floor_id)
                mob.ai_state = "hunting"
                mob.aggro_target_id = player.id
                for other in floor.mobs.values():
                    if not other.is_alive:
                        continue
                    if isinstance(other, GnollGuard):
                        other.ai_state = "hunting"
                        other.aggro_target_id = player.id
                        if _sync_partner(other, floor) is None:
                            beckon(self, other, (mob.pos.x, mob.pos.y))
                    elif isinstance(other, GnollSapper):
                        other.ai_state = "hunting"
                        other.aggro_target_id = player.id

            if was_sleeping:
                mob.ai_state = "sleeping"

            return True

        return False
