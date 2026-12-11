# Copyright (C) 2026 ArtemNikov
#
"""Per-hero `Level.visited` and the sensed cells that feed it (`Dungeon.observe`).

`FloorState.visited` maps a player id to a `w*h` bytearray of the cells that hero
has seen on that floor. `Level.mapped` stays the shared `FloorState.mapped_tiles`.
"""
from __future__ import annotations

import base64
from typing import Any, Optional, Set, Tuple


Cells = Set[Tuple[int, int]]


def mind_vision_cells(game: Any, player: Any, floor: Any) -> Cells:
    """Cells `Level.updateFieldOfView` senses outside the shadowcast (heroMindFov)."""
    from app.engine.entities.trinkets import EyeOfNewt, trinket_level
    from app.engine.game.buff_types.mage import aware_char_ids
    from app.engine.game.cleric_spell_base import life_linked_ally

    cells: Cells = set()

    def add_3x3(x: int, y: int) -> None:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                cells.add((x + dx, y + dy))

    eon_lvl = trinket_level(player, "eye_of_newt")
    if eon_lvl >= 0:
        mv_radius = EyeOfNewt.mind_vision_radius(eon_lvl)
        for m in floor.mobs.values():
            if not m.is_alive:
                continue
            for dx in range(-mv_radius, mv_radius + 1):
                for dy in range(-mv_radius, mv_radius + 1):
                    cells.add((m.pos.x + dx, m.pos.y + dy))
    if player.has_buff("awareness"):
        for item in floor.items.values():
            if item.pos is not None:
                add_3x3(item.pos.x, item.pos.y)
    ra = player.get_buff("revealed_area")
    if ra is not None and ra.state.depth == floor.floor_id:
        add_3x3(ra.state.x, ra.state.y)
    for char_id in aware_char_ids(player):
        aware = floor.mobs.get(char_id)
        if aware is not None and aware.is_alive:
            add_3x3(aware.pos.x, aware.pos.y)
    sense_range = player.talents.fold("mind_vision_range", 0)
    sensing_ally = life_linked_ally(game, player) if player.has_buff("divine_sense") else None
    if sensing_ally is not None and not sensing_ally.has_buff("divine_sense"):
        sensing_ally = None
    if sense_range >= 1:
        for m in floor.mobs.values():
            if m.is_alive and (
                max(abs(m.pos.x - player.pos.x), abs(m.pos.y - player.pos.y)) <= sense_range
                or (sensing_ally is not None
                    and max(abs(m.pos.x - sensing_ally.pos.x), abs(m.pos.y - sensing_ally.pos.y)) <= sense_range)
            ):
                add_3x3(m.pos.x, m.pos.y)
    if player.has_buff("mind_vision"):
        for m in floor.mobs.values():
            if m.is_alive:
                add_3x3(m.pos.x, m.pos.y)
    return cells


def record_visited(floor: Any, player: Any, seen: Cells) -> None:
    """`Dungeon.observe`: OR the hero's field of view into `visited`, plus the 3x3 around her."""
    visited = floor.visited.get(player.id)
    if visited is None or len(visited) != floor.width * floor.height:
        visited = floor.visited[player.id] = bytearray(floor.width * floor.height)
    w, h = floor.width, floor.height
    for x, y in seen:
        if 0 <= x < w and 0 <= y < h:
            visited[y * w + x] = 1
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            x, y = player.pos.x + dx, player.pos.y + dy
            if 0 <= x < w and 0 <= y < h:
                visited[y * w + x] = 1


def refresh_visited(game: Any, player: Any, floor: Any) -> None:
    """Bring `visited` up to the hero's present field of view."""
    from app.engine.game.boss_targets import player_fov
    record_visited(floor, player, player_fov(game, player) | mind_vision_cells(game, player, floor))


def is_visited_or_mapped(game: Any, player: Any, floor: Any, x: int, y: int) -> bool:
    """`level.visited[cell] || level.mapped[cell]` for this hero."""
    refresh_visited(game, player, floor)
    visited = floor.visited.get(player.id)
    if visited is not None and len(visited) == floor.width * floor.height and visited[y * floor.width + x]:
        return True
    return bool(floor.mapped) and (x, y) in floor.mapped_tiles


def pack_visited(floor: Any, player_id: str) -> Optional[str]:
    """This hero's `visited` as a row-major, LSB-first bitset, base64-encoded."""
    visited = floor.visited.get(player_id)
    if visited is None or len(visited) != floor.width * floor.height:
        return None
    packed = bytearray((len(visited) + 7) >> 3)
    for i, v in enumerate(visited):
        if v:
            packed[i >> 3] |= 1 << (i & 7)
    return base64.b64encode(bytes(packed)).decode("ascii")


def clear_visited(floor: Any, player_id: Optional[str] = None) -> None:
    """`BArray.setFalse(level.visited)` for one hero, or for everyone."""
    if player_id is None:
        floor.visited.clear()
    else:
        floor.visited.pop(player_id, None)
