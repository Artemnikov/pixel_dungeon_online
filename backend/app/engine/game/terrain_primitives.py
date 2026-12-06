# Copyright (C) 2026 ArtemNikov
#
"""Terrain-mutation primitives with zero GameInstance/entities coupling.

Split out of terrain_effects.py so entities/ (item/potion/artifact action
handlers) can import these at module scope instead of function-local --
these three touch only a duck-typed `floor` (grid/blob_areas/plants) plus
TileType, so unlike the rest of terrain_effects.py (which needs Player/
Entity/item classes from entities/) they have nothing that could create a
cycle.
"""
from typing import Optional, Tuple

from app.engine.dungeon.constants import TileType


GRASS_TILES = {TileType.FLOOR_GRASS, TileType.EMPTY_DECO, TileType.EMBERS,
               TileType.HIGH_GRASS, TileType.FURROWED_GRASS}


def plant_grass(floor, x: int, y: int, furrow: bool = False):
    """Plant grass at (x,y). Sets FURROWED_GRASS if furrow=True and regen off,
    else HIGH_GRASS. Only on empty/deco/embers/grass/furrowed tiles."""
    if not (0 <= x < floor.width and 0 <= y < floor.height):
        return
    t = floor.grid[y][x]
    if t not in GRASS_TILES:
        return
    if floor.plants and (x, y) in floor.plants:
        return
    if furrow:
        floor.grid[y][x] = TileType.FURROWED_GRASS
    else:
        floor.grid[y][x] = TileType.HIGH_GRASS


def _plant_seed_at(floor, pos: Tuple[int, int], plant_type: str):
    plant = {
        "pos": pos,
        "plant_type": plant_type,
        "triggered": False,
    }
    floor.plants[pos] = plant


def _create_gas(floor, pos: Tuple[int, int], strength: int, gas_type: str = "toxic_gas",
                gas_strength: int = 0, owner: Optional[str] = None):
    blob_id = f"{gas_type}_{pos[0]}_{pos[1]}"
    cells = set()
    volume = {}
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            nx, ny = pos[0] + dx, pos[1] + dy
            if 0 <= nx < floor.width and 0 <= ny < floor.height:
                if floor.flags and not floor.flags.solid[ny][nx]:
                    cells.add((nx, ny))
                    volume[(nx, ny)] = strength
    if cells:
        for bid in list(floor.blob_areas.keys()):
            b = floor.blob_areas[bid]
            if b.get("type") == gas_type and b.get("cells", set()) & cells:
                del floor.blob_areas[bid]
        floor.blob_areas[blob_id] = {"type": gas_type, "cells": cells, "volume": volume}
        if gas_strength:
            floor.blob_areas[blob_id]["strength"] = gas_strength
        if owner is not None:
            floor.blob_areas[blob_id]["owner"] = owner


def _create_fire_blob(floor, pos: Tuple[int, int], strength: int, blob_id: str, owner: Optional[str] = None) -> bool:
    """3x3 fire blob centered on pos (LiquidFlame.java shatter), skipping
    walls/impassable and water tiles. Returns True if any cells were placed,
    clearing overlapping fire blobs first. `owner` is the hero whose fire it is."""
    cx, cy = pos
    cells = set()
    volume = {}
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < floor.width and 0 <= ny < floor.height:
                if floor.flags.passable[ny][nx] if floor.flags else False:
                    if floor.grid[ny][nx] != TileType.FLOOR_WATER:
                        cells.add((nx, ny))
                        volume[(nx, ny)] = strength
    if not cells:
        return False
    for bid in list(floor.blob_areas.keys()):
        b = floor.blob_areas[bid]
        if b.get("type") == "fire" and b.get("cells", set()) & cells:
            del floor.blob_areas[bid]
    floor.blob_areas[blob_id] = {"type": "fire", "cells": cells, "volume": volume}
    if owner is not None:
        floor.blob_areas[blob_id]["owner"] = owner
    return True
