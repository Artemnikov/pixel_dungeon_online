# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `WaterOfAwareness.affectHero` / `affectItem` and the item bounce in `WellWater.affect`."""

import random

from app.engine.dungeon.constants import TileType
from app.engine.entities.items.potions import ELIXIR_BREW_KINDS
from app.engine.entities.scroll_predicates import is_unidentified_target
from app.engine.game.constants import AWARENESS_DURATION
from app.engine.entities.wands import Wand
from app.engine.game.shard_of_oblivion import observe_worn, ready_chosen

_NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def _notifier(game, hero):
    return lambda text: game.add_event("MESSAGE", {"text": text, "color": "positive"}, player_id=hero.id)


def awareness_well_at(floor, x: int, y: int):
    """The unused Well of Awareness at (x, y), if there is one."""
    return next((w for w in floor.generation_meta.get("magic_wells", [])
                 if w.get("pos") == (x, y) and not w.get("used") and w.get("water_type") == "awareness"), None)


def affect_hero(game, hero, floor, floor_id: int) -> None:
    """`affectHero`: the hero's worn items identify (`Belongings.observe`), every secret on the level is
    discovered, and `Awareness` lets the heaps' surroundings be observed."""
    from app.engine.game.visited_cells import refresh_visited

    observe_worn(hero, _notifier(game, hero))
    patches = []
    for (tx, ty), actual_tile in list(floor.hidden_doors.items()):
        floor.hidden_doors.pop((tx, ty))
        floor.grid[ty][tx] = actual_tile
        patches.append({"x": tx, "y": ty, "tile": actual_tile})
    for (tx, ty), trap in floor.traps.items():
        if trap.hidden:
            trap.hidden = False
            if floor.grid[ty][tx] == TileType.SECRET_TRAP:
                floor.grid[ty][tx] = TileType.TRAP
                patches.append({"x": tx, "y": ty, "tile": TileType.TRAP})
    if patches:
        game.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)
    hero.add_buff("awareness", duration=AWARENESS_DURATION)
    floor.rebuild_flags()
    refresh_visited(game, hero, floor)
    game.emit_drink(hero, "well_of_awareness")


def affect_item(game, hero, floor, floor_id: int, item, x: int, y: int) -> bool:
    """`WellWater.affect` for an item that landed on a Well of Awareness: an unidentified item is identified
    and the well is used up; an identified one is knocked to a random neighbouring cell."""
    well = awareness_well_at(floor, x, y)
    if well is None:
        return False
    if not is_unidentified_target(item, game) or item.kind in ELIXIR_BREW_KINDS:
        flags = floor.flags
        cells = [(x + dx, y + dy) for dx, dy in _NEIGHBOURS8
                 if 0 <= x + dx < floor.width and 0 <= y + dy < floor.height
                 and (flags.passable[y + dy][x + dx] or flags.avoid[y + dy][x + dx])]
        if cells:
            from app.engine.entities.base import Position
            nx, ny = random.choice(cells)
            item.pos = Position(x=nx, y=ny)
        return False
    if not ready_chosen(hero, item, _notifier(game, hero)):
        game.identify_kind(item, hero)
        if isinstance(item, Wand):
            item.identify()
    game.emit_drink(hero, "well_of_awareness")
    game._spend_well(floor, floor_id, well, x, y)
    return True
