# Copyright (C) 2026 ArtemNikov
#
"""The two blobs of the Cleric's tier 3 spells: `WallOfLight.LightWall` and `HallowedGround.HallowedTerrain`.

Like every blob in `floor.blob_areas`: `cells` plus a per-cell `volume` (SPD `cur`). Both lose one volume per
SPD turn from the turn they are seeded; the light wall is solid while it lasts, the hallowed terrain heals and
shields allies and cripples enemies standing in it.
"""
from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Set, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.talent_enum import Talent
from app.engine.game.buff_types.cleric_t3 import HALLOWED_FURROW_TRACKER
from app.engine.game.charm import inc_barrier
from app.engine.game.constants import (
    HALLOWED_FURROW_LIMIT,
    HALLOWED_GROUND_BARRIER,
    HALLOWED_GROUND_BARRIER_CAP,
    HALLOWED_GROUND_CHANCE_BASE,
    HALLOWED_GROUND_CHANCE_PER_POINT,
    HALLOWED_GROUND_ROOTS,
    PERMANENT_BUFF_DURATION,
)
from app.engine.game.locked_floor import regen_on

LIGHT_WALL = "light_wall"
HALLOWED_TERRAIN = "hallowed_ground"
LIFE_LINK_SPELL_BUFF = "life_link_spell"
Cell = Tuple[int, int]
_GRASSABLE = (TileType.FLOOR, TileType.EMBERS, TileType.EMPTY_DECO)


def _pts(hero: Any, talent: str) -> int:
    return hero.talents.points(talent)


def max_hp_of(ch: Any) -> int:
    return ch.get_total_max_hp() if hasattr(ch, "get_total_max_hp") else ch.max_hp


def shielding(ch: Any) -> int:
    return sum(s.amount for s in ch.shields)


def is_ally_of(owner: Any, ch: Any) -> bool:
    return ch is owner or ch.faction == owner.faction


def chars_at(floor: Any, players: Dict[str, Any]) -> Dict[Cell, Any]:
    """`Actor.findChar` over a floor: its living mobs and the players standing on it."""
    found: Dict[Cell, Any] = {}
    for mob in floor.mobs.values():
        if mob.is_alive:
            found[(mob.pos.x, mob.pos.y)] = mob
    for player in players.values():
        if player.floor_id == floor.floor_id and player.is_alive and not getattr(player, "is_downed", False):
            found[(player.pos.x, player.pos.y)] = player
    return found


def is_powered_by(ch: Any, owner: Any) -> bool:
    buff = ch.get_buff("power_of_many")
    return buff is not None and buff.source_id == owner.id


def powered_ally_on(floor: Any, owner: Any) -> Optional[Any]:
    """`PowerOfMany.getPoweredAlly`: the hero's ally carrying `PowerBuff`."""
    return next((m for m in floor.mobs.values() if m.is_alive and is_powered_by(m, owner)), None)


def life_linked_pair(floor: Any, owner: Any, chars: List[Any]) -> List[Any]:
    """`affected` plus the hero's or her life-linked powered ally, whichever the area missed."""
    ally = powered_ally_on(floor, owner)
    if ally is None or not ally.has_buff(LIFE_LINK_SPELL_BUFF):
        return chars
    has_owner = any(c is owner for c in chars)
    has_ally = any(c is ally for c in chars)
    if has_owner and not has_ally:
        return chars + [ally]
    if has_ally and not has_owner:
        return chars + [owner]
    return chars


def _seed(floor: Any, blob_id: str, kind: str, owner_id: str, cell: Cell, amount: int) -> Dict[str, Any]:
    blob = floor.blob_areas.get(blob_id)
    if blob is None:
        blob = {"type": kind, "cells": set(), "volume": {}, "owner": owner_id, "floor_id": floor.floor_id,
                "tick_counter": 0}
        floor.blob_areas[blob_id] = blob
    blob["cells"].add(cell)
    blob["volume"][cell] = blob["volume"].get(cell, 0) + amount
    return blob


def blob_cells_event(blob_id: str, blob: Dict[str, Any]) -> Dict[str, Any]:
    cells = [(c[0], c[1], v) for c, v in blob["volume"].items() if v > 0]
    return {"id": blob_id, "type": blob["type"], "cells": cells}


def light_wall_id(owner_id: str) -> str:
    return f"{LIGHT_WALL}_{owner_id}"


def hallowed_id(owner_id: str) -> str:
    return f"{HALLOWED_TERRAIN}_{owner_id}"


def light_wall_volume(floor: Any, owner_id: str) -> int:
    """`blobs.get(LightWall.class).volume` of the hero's wall."""
    blob = floor.blob_areas.get(light_wall_id(owner_id))
    return sum(v for c, v in blob["volume"].items() if c in blob["cells"]) if blob else 0


def hero_light_wall_volume(hero: Any) -> int:
    """The same, from the hero alone (the wall she last raised, if it is still on her floor)."""
    blob = getattr(hero, "_light_wall", None)
    if blob is None or blob["floor_id"] != hero.floor_id:
        return 0
    return sum(v for c, v in blob["volume"].items() if c in blob["cells"])


def seed_light_wall(floor: Any, owner_id: str, cell: Cell, amount: int) -> None:
    _seed(floor, light_wall_id(owner_id), LIGHT_WALL, owner_id, cell, amount)
    floor.rebuild_flags()


def clear_light_wall(floor: Any, owner_id: str) -> Optional[str]:
    """`LightWall.fullyClear`; returns the cleared blob's id."""
    blob_id = light_wall_id(owner_id)
    if blob_id not in floor.blob_areas:
        return None
    blob = floor.blob_areas.pop(blob_id)
    blob["cells"].clear()
    blob["volume"].clear()
    floor.rebuild_flags()
    return blob_id


def seed_hallowed(floor: Any, owner_id: str, cell: Cell, amount: int) -> None:
    _seed(floor, hallowed_id(owner_id), HALLOWED_TERRAIN, owner_id, cell, amount)


def hallowed_effect(ch: Any, owner: Any, cast: bool) -> List[Dict[str, Any]]:
    """`HallowedGround.affectChar` (`cast`) or `HallowedTerrain.affectChar` (every turn); returns events."""
    events: List[Dict[str, Any]] = []
    if is_ally_of(owner, ch):
        if ch is owner or ch.hp == max_hp_of(ch):
            amount = min(HALLOWED_GROUND_BARRIER, HALLOWED_GROUND_BARRIER_CAP - shielding(ch)) if cast else 1
            inc_barrier(ch, amount)
        elif cast:
            barrier = max(HALLOWED_GROUND_BARRIER - (max_hp_of(ch) - ch.hp), 0)
            healed = HALLOWED_GROUND_BARRIER - barrier
            ch.hp += healed
            events.append({"type": "HEAL", "data": {"target": ch.id, "amount": healed}})
            if barrier > 0:
                inc_barrier(ch, barrier)
        else:
            ch.hp += 1
            events.append({"type": "HEAL", "data": {"target": ch.id, "amount": 1}})
    elif not getattr(ch, "flying", False):
        if cast:
            ch.add_buff("illuminated", PERMANENT_BUFF_DURATION, stack_mode="extend")
            ch.add_buff("roots", HALLOWED_GROUND_ROOTS, stack_mode="stack")
        elif not ch.has_buff("roots"):
            ch.add_buff("cripple", 1.0, stack_mode="extend")
    return events


def evolve_light_wall(floor: Any, blob_id: str, blob: Dict[str, Any], ticks: int, events: List[dict]) -> None:
    """`LightWall.evolve`: one volume per turn; the cells go back to the terrain's flags when it runs out."""
    from app.engine.game.blobs import _turn_elapsed
    turns = _turn_elapsed(blob, ticks, first_immediate=True)
    if not turns:
        return
    volume = blob["volume"]
    for cell in list(volume):
        volume[cell] -= turns
        if volume[cell] <= 0:
            del volume[cell]
            blob["cells"].discard(cell)
    blob["cells"] &= set(volume)
    if volume:
        return
    del floor.blob_areas[blob_id]
    floor.rebuild_flags()
    events.append({"type": "BLOB_DEPLETED", "data": {"id": blob_id}})


def evolve_hallowed_ground(floor: Any, blob_id: str, blob: Dict[str, Any], players: Dict[str, Any],
                           ticks: int, events: List[dict]) -> None:
    from app.engine.game.blobs import _turn_elapsed
    for _ in range(_turn_elapsed(blob, ticks, first_immediate=True)):
        if blob_id not in floor.blob_areas:
            return
        _hallowed_turn(floor, blob_id, blob, players, events)


def _fire_cells(floor: Any) -> Set[Cell]:
    cells: Set[Cell] = set()
    for other in floor.blob_areas.values():
        if other.get("type") == "fire":
            volume = other.get("volume", {})
            cells |= {tuple(c) for c in other.get("cells", ()) if volume.get(tuple(c), 1) > 0}
    return cells


def _hallowed_turn(floor: Any, blob_id: str, blob: Dict[str, Any], players: Dict[str, Any],
                   events: List[dict]) -> None:
    """`HallowedTerrain.evolve`."""
    owner = players.get(blob.get("owner"))
    if owner is None:
        del floor.blob_areas[blob_id]
        events.append({"type": "BLOB_DEPLETED", "data": {"id": blob_id}})
        return
    chance = HALLOWED_GROUND_CHANCE_BASE + HALLOWED_GROUND_CHANCE_PER_POINT * _pts(owner, Talent.HALLOWED_GROUND)
    fire = _fire_cells(floor)
    chars = chars_at(floor, players)
    volume: Dict[Cell, int] = blob["volume"]
    patches: List[dict] = []
    affected: List[Any] = []
    new_volume: Dict[Cell, int] = {}
    furrow = owner.get_buff(HALLOWED_FURROW_TRACKER)
    for cell in sorted(volume):
        if volume[cell] <= 0:
            continue
        if cell in fire:
            continue
        x, y = cell
        tile = floor.grid[y][x]
        if tile == TileType.FLOOR_GRASS:
            if random.randrange(chance) == 0:
                worn = furrow is not None and furrow.state.count > HALLOWED_FURROW_LIMIT
                tile = TileType.FURROWED_GRASS if not regen_on(owner) or worn else TileType.HIGH_GRASS
                floor.grid[y][x] = tile
                patches.append({"x": x, "y": y, "tile": tile})
        elif tile in _GRASSABLE:
            floor.grid[y][x] = TileType.FLOOR_GRASS
            patches.append({"x": x, "y": y, "tile": TileType.FLOOR_GRASS})
        ch = chars.get(cell)
        if ch is not None:
            affected.append(ch)
        if volume[cell] - 1 > 0:
            new_volume[cell] = volume[cell] - 1
    blob["volume"] = new_volume
    blob["cells"] = set(new_volume)
    if patches:
        floor.rebuild_flags()
        events.append({"type": "MAP_PATCH", "data": {"tiles": patches}})
    if new_volume:
        tracker = owner.add_buff(HALLOWED_FURROW_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")
        tracker.state.count += 1
    for ch in life_linked_pair(floor, owner, affected):
        events.extend(hallowed_effect(ch, owner, cast=False))
    if new_volume:
        events.append({"type": "BLOB_UPDATE", "data": blob_cells_event(blob_id, blob)})
    else:
        del floor.blob_areas[blob_id]
        events.append({"type": "BLOB_DEPLETED", "data": {"id": blob_id}})
