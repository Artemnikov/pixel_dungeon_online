# Copyright (C) 2026 ArtemNikov
#
"""Port of com.shatteredpixel.shatteredpixeldungeon.levels.rooms.quest.BlacksmithRoom."""

from __future__ import annotations

from app.engine.dungeon.spd_levelgen import generator as gen
from app.engine.dungeon.spd_levelgen import terrain
from app.engine.dungeon.spd_levelgen.geom import Point
from app.engine.dungeon.spd_levelgen.mob_spawner import GenMob
from app.engine.dungeon.spd_levelgen.painter import Painter
from app.engine.dungeon.spd_levelgen.room import DoorType, Room
from app.engine.dungeon.spd_levelgen.room_types import SizeCategory, StandardRoom
from app.engine.dungeon.spd_levelgen.traps import BurningTrap
from app.engine.dungeon.spd_random import SPDRandom


class BlacksmithRoom(StandardRoom):
    def __init__(self) -> None:
        super().__init__()
        self.size_cat = SizeCategory.NORMAL

    def min_width(self) -> int:
        return max(super().min_width(), 6)

    def min_height(self) -> int:
        return max(super().min_height(), 6)

    def paint(self, level, rng: SPDRandom) -> None:
        Painter.fill(level, self, terrain.WALL)
        Painter.fill(level, self, 1, terrain.TRAP)

        for door in self.connected.values():
            door.set(DoorType.REGULAR)
            Painter.draw_inside(level, self, door, 2, terrain.EMPTY)

        Painter.fill(level, self, 2, terrain.EMPTY_SP)

        categories = ("ARMOR", "WEAPON", "MISSILE")
        gen_state = level.run_state.generator_state if level.run_state is not None else None
        for _ in range(2):
            while True:
                pos = level.point_to_cell(self.random(rng))
                if level.map[pos] == terrain.EMPTY_SP and level.heaps.get(pos) is None:
                    break
            cat = categories[rng.IntMax(len(categories))]
            if gen_state is not None:
                item = gen._dispatch_random_category(gen_state, rng, level.depth, cat)
            else:
                item = frozenset({"Armor"}) if cat == "ARMOR" else frozenset({"Weapon"})
            level.drop(item, pos)

        while True:
            npc_pos = level.point_to_cell(self.random(rng, 2))
            if level.heaps.get(npc_pos) is None:
                break
        level.mobs.append(GenMob(cls_name="Blacksmith", pos=npc_pos, depth=level.depth))

        while True:
            entrance_pos = level.point_to_cell(self.random(rng, 2))
            if entrance_pos != npc_pos and level.heaps.get(entrance_pos) is None:
                break

        w = level.width()
        ex, ey = entrance_pos % w, entrance_pos // w
        level.custom_tiles.append({
            "texture": "caves_quest",
            "x": ex,
            "y": ey,
            "w": 1,
            "h": 1,
            "tiles": [[0]],
        })

        level.branch_exit_cell = entrance_pos
        Painter.set(level, entrance_pos, terrain.EXIT)

        for p in self.get_points():
            cell = level.point_to_cell(p)
            if level.map[cell] == terrain.TRAP:
                level.set_trap(BurningTrap().reveal(), cell)

    def can_connect(self, r: Room) -> bool:
        if r.is_exit():
            return False
        return super().can_connect(r)

    def can_place_character(self, p: Point, level) -> bool:
        if level.map[level.point_to_cell(p)] == terrain.EXIT:
            return False
        return super().can_place_character(p, level)

    def can_place_item(self, p: Point, level) -> bool:
        if level.map[level.point_to_cell(p)] == terrain.EXIT:
            return False
        return super().can_place_item(p, level)
