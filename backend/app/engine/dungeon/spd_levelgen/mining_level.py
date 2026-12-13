# Copyright (C) 2026 ArtemNikov
#
"""Port of MiningLevel, MiningLevelPainter, and the five Mine*Room subclasses
(levels/MiningLevel.java, levels/painters/MiningLevelPainter.java,
levels/rooms/quest/Mine{Entrance,Giant,Large,Small,Secret}Room.java)."""

from __future__ import annotations

import math
from collections import deque
from typing import List, Optional, Tuple

from app.engine.dungeon.spd_levelgen import graph, terrain
from app.engine.dungeon.spd_levelgen.builders import FigureEightBuilder
from app.engine.dungeon.spd_levelgen.caves_painter import CavesPainter
from app.engine.dungeon.spd_levelgen.geom import Point, Rect, build_distance_map_limited, gate
from app.engine.dungeon.spd_levelgen.level import Feeling, GenLevel
from app.engine.dungeon.spd_levelgen.mob_spawner import GenMob
from app.engine.dungeon.spd_levelgen.painter import Painter
from app.engine.dungeon.spd_levelgen.room import DoorType, Room
from app.engine.dungeon.spd_levelgen.room_types import SecretRoom, SizeCategory, StandardRoom
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, RunState
from app.engine.dungeon.spd_levelgen.standard_rooms_base import PatchRoom, _neighbours4, _neighbours8
from app.engine.dungeon.spd_levelgen.traps import GnollRockfallTrap
from app.engine.dungeon.spd_random import SPDRandom
from app.engine.mechanics.shadowcaster import cast_shadow

_CIRCLE8_OFFSETS = (
    (-1, -1), (0, -1), (1, -1), (1, 0),
    (1, 1), (0, 1), (-1, 1), (-1, 0),
)


def _inside_map(level: GenLevel, cell: int) -> bool:
    w = level.width()
    l = level.length()
    return w <= cell < l - w and (cell % w) != 0 and (cell % w) != w - 1


def _point_distance(a: Point, b: Point) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _lock_gnoll_doors(room: Room, rng: SPDRandom) -> List[Point]:
    for n, d in room.connected.items():
        if d is None:
            continue
        if not isinstance(n, SecretRoom) and d.type == DoorType.REGULAR:
            if rng.IntMax(10) == 0:
                d.type = DoorType.EMPTY
            else:
                d.type = DoorType.WALL
            d.lock_type_changes(True)
    return [d for d in room.connected.values() if d is not None and d.type == DoorType.WALL]


class _MineCaveRoom(PatchRoom):
    def size_cat_probs(self) -> List[float]:
        return [4.0, 2.0, 1.0]

    def min_height(self) -> int:
        return max(5, super().min_height())

    def min_width(self) -> int:
        return max(5, super().min_width())

    def _fill(self) -> float:
        scale = min(self.width() * self.height(), 18 * 18)
        return 0.30 + scale / 1024.0

    def _clustering(self) -> int:
        return 3

    def _ensure_path(self) -> bool:
        return len(self.connected) > 0

    def _clean_edges(self) -> bool:
        return True

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        Painter.fill(level, self, terrain.WALL)
        Painter.fill(level, self, 1, terrain.EMPTY)
        for door in self.connected.values():
            if door is not None:
                door.set(DoorType.REGULAR)

        self._setup_patch(level, rng)
        self._fill_patch(level, terrain.WALL)


class MineEntrance(_MineCaveRoom):
    def __init__(self) -> None:
        super().__init__()
        self.size_cat = SizeCategory.NORMAL

    def size_cat_probs(self) -> List[float]:
        return [1.0, 0.0, 0.0]

    def min_width(self) -> int:
        return max(super().min_width(), 7)

    def min_height(self) -> int:
        return max(super().min_height(), 7)

    def is_entrance(self) -> bool:
        return True

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        super().paint(level, rng)

        w = level.width()
        neighbours8 = _neighbours8(w)
        neighbours9 = (0,) + neighbours8

        while True:
            entrance = level.point_to_cell(self.random(rng, 3))
            valid = (self.height() == 7 and self.width() == 7) or any(
                level.map[entrance + nb] != terrain.WALL for nb in neighbours9
            )
            if valid and level.find_mob(entrance) is None:
                break

        Painter.set(level, entrance, terrain.ENTRANCE)
        for nb in neighbours8:
            Painter.set(level, entrance + nb, terrain.EMPTY)

        level.entrance_cell = entrance
        level.branch_entrance_cell = entrance

        ex, ey = entrance % w, entrance // w
        level.custom_tiles.append({
            "texture": "caves_quest",
            "x": ex - 1,
            "y": ey - 1,
            "w": 3,
            "h": 3,
            "tiles": [
                [8, 9, 10],
                [16, 17, 18],
                [24, 25, 26],
            ],
        })

        quest_type = getattr(level, "quest_type", BlacksmithQuestState.CRYSTAL)
        if quest_type == BlacksmithQuestState.CRYSTAL:
            for _ in range((self.width() * self.height()) // 2):
                r = self.random(rng, 1)
                rcell = level.point_to_cell(r)
                if level.distance(rcell, entrance) > 1 and level.map[rcell] != terrain.WALL:
                    Painter.set(level, r, terrain.MINE_CRYSTAL)
        elif quest_type == BlacksmithQuestState.GNOLL:
            doors = _lock_gnoll_doors(self, rng)
            for p in self.get_points():
                cell = level.point_to_cell(p)
                if level.distance(cell, entrance) > 1 and level.map[cell] == terrain.EMPTY:
                    dist = 1000.0
                    for d in doors:
                        dist = min(dist, _point_distance(p, d))
                    dist = gate(1.0, dist - 0.5, 5.0)
                    val = rng.FloatMax(dist * dist)
                    if val <= 0.75 or dist <= 1.0:
                        Painter.set(level, cell, terrain.MINE_BOULDER)
                    elif val <= 5.0 and dist <= 3.0:
                        Painter.set(level, cell, terrain.EMPTY_DECO)


class MineGiantRoom(_MineCaveRoom):
    def __init__(self) -> None:
        super().__init__()
        self.size_cat = SizeCategory.GIANT

    def size_cat_probs(self) -> List[float]:
        return [0.0, 0.0, 1.0]

    def _fill(self) -> float:
        return 0.70

    def mob_spawn_weight(self) -> int:
        return 1

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        super().paint(level, rng)

        quest_type = getattr(level, "quest_type", BlacksmithQuestState.CRYSTAL)
        if quest_type == BlacksmithQuestState.CRYSTAL:
            Painter.fill_ellipse(level, self, 3, terrain.EMPTY)
            for _ in range((self.width() * self.height()) // 2):
                r = self.random(rng, 1)
                if level.map[level.point_to_cell(r)] != terrain.WALL:
                    Painter.set(level, r, terrain.MINE_CRYSTAL)

            p = self.center(rng)
            pos = level.point_to_cell(p)
            level.mobs.append(GenMob(
                cls_name="CrystalSpire",
                pos=pos,
                depth=level.depth,
                extra={"color_variant": rng.IntMax(3)},
            ))
            Painter.set(level, p, terrain.EMPTY)

        elif quest_type == BlacksmithQuestState.GNOLL:
            Painter.fill_ellipse(level, self, 3, terrain.EMPTY)
            doors = _lock_gnoll_doors(self, rng)

            for p in self.get_points():
                cell = level.point_to_cell(p)
                if level.map[cell] == terrain.EMPTY:
                    dist = 1000.0
                    for d in doors:
                        dist = min(dist, _point_distance(p, d))
                    dist = gate(1.0, dist - 0.5, 3.1)
                    val = rng.FloatMax(dist * dist)
                    if val <= 0.75 or dist <= 1.0:
                        Painter.set(level, cell, terrain.MINE_BOULDER)
                    elif val <= 5.0 and dist <= 3.0:
                        Painter.set(level, cell, terrain.EMPTY_DECO)

            center = self.center(rng)
            center_area = Rect(center.x - 2, center.y - 2, center.x + 3, center.y + 3)
            Painter.fill_ellipse(level, center_area, 0, terrain.MINE_BOULDER)
            Painter.fill(level, center_area, 2, terrain.EMPTY_DECO)

            level.mobs.append(GenMob(
                cls_name="GnollGeomancer",
                pos=level.point_to_cell(center),
                depth=level.depth,
                extra={"rock_armor": 50},
            ))
        else:
            Painter.fill_ellipse(level, self, 3, terrain.EMPTY)


class MineLargeRoom(_MineCaveRoom):
    def __init__(self) -> None:
        super().__init__()
        self.size_cat = SizeCategory.LARGE

    def size_cat_probs(self) -> List[float]:
        return [0.0, 1.0, 0.0]

    def min_height(self) -> int:
        return 11

    def min_width(self) -> int:
        return 11

    def _fill(self) -> float:
        return 0.55

    def mob_spawn_weight(self) -> int:
        return 1

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        super().paint(level, rng)

        w = level.width()
        quest_type = getattr(level, "quest_type", BlacksmithQuestState.CRYSTAL)

        if quest_type == BlacksmithQuestState.CRYSTAL:
            Painter.fill_ellipse(level, self, 3, terrain.MINE_CRYSTAL)
            Painter.fill_ellipse(level, self, 4, terrain.EMPTY)

            p = self.random(rng, 5)
            start_cell = level.point_to_cell(p)
            internal_cells = self._find_internal_cells(level, start_cell)
            internal_set = set(internal_cells)

            circle8 = tuple(dx + dy * w for dx, dy in _CIRCLE8_OFFSETS)
            for cell in internal_cells:
                for off in circle8:
                    nb = cell + off
                    if nb not in internal_set and level.map[nb] != terrain.MINE_CRYSTAL:
                        level.map[cell] = terrain.MINE_CRYSTAL
                        break

            for _ in range((self.width() * self.height()) // 4):
                r = self.random(rng, 1)
                if level.map[level.point_to_cell(r)] != terrain.WALL:
                    Painter.set(level, r, terrain.MINE_CRYSTAL)

            level.mobs.append(GenMob(
                cls_name="CrystalGuardian",
                pos=start_cell,
                depth=level.depth,
                extra={"color_variant": rng.IntMax(3)},
            ))
            Painter.set(level, p, terrain.EMPTY)

        elif quest_type == BlacksmithQuestState.GNOLL:
            Painter.fill_ellipse(level, self, 3, terrain.EMPTY)
            doors = _lock_gnoll_doors(self, rng)

            sapper_pos = level.point_to_cell(self.random(rng, 5))
            pair_id = f"gnoll_pair_{sapper_pos}"
            level.mobs.append(GenMob(
                cls_name="GnollSapper",
                pos=sapper_pos,
                depth=level.depth,
                extra={
                    "spawn_pos": (sapper_pos % w, sapper_pos // w),
                    "pair_id": pair_id,
                },
            ))

            neighbours8 = _neighbours8(w)
            empty_adj = [sapper_pos + nb for nb in neighbours8 if level.map[sapper_pos + nb] == terrain.EMPTY]
            if empty_adj:
                while True:
                    guard_pos = sapper_pos + neighbours8[rng.IntMax(8)]
                    if level.map[guard_pos] == terrain.EMPTY:
                        break
            else:
                guard_pos = sapper_pos + neighbours8[0]
                Painter.set(level, guard_pos, terrain.EMPTY)

            level.mobs.append(GenMob(
                cls_name="GnollGuard",
                pos=guard_pos,
                depth=level.depth,
                extra={"pair_id": pair_id},
            ))

            barricades = 2 if rng.IntMax(2) == 0 else 1
            placed_barricades = 0
            barricade_tries = 0
            while placed_barricades < barricades and barricade_tries < 50:
                barricade_tries += 1
                b_pos = sapper_pos + neighbours8[rng.IntMax(8)]
                if level.map[b_pos] == terrain.EMPTY and b_pos != guard_pos:
                    Painter.set(level, b_pos, terrain.BARRICADE)
                    placed_barricades += 1

            traps = 3 if self.square() > 150 else 2
            placed_traps = 0
            trap_tries = 0
            while placed_traps < traps and trap_tries < 200:
                trap_tries += 1
                r = self.random(rng, 2)
                rcell = level.point_to_cell(r)
                if (level.map[rcell] == terrain.EMPTY
                        and rcell != sapper_pos
                        and rcell != guard_pos):
                    Painter.set(level, r, terrain.TRAP)
                    level.set_trap(GnollRockfallTrap().reveal(), rcell)
                    placed_traps += 1

            for p in self.get_points():
                cell = level.point_to_cell(p)
                if level.map[cell] == terrain.EMPTY and cell != sapper_pos and cell != guard_pos:
                    dist = 1000.0
                    for d in doors:
                        dist = min(dist, _point_distance(p, d))
                    dist = gate(1.0, dist - 0.5, 4.0)
                    val = rng.FloatMax(dist * dist)
                    if val <= 0.75 or dist <= 1.0:
                        Painter.set(level, cell, terrain.MINE_BOULDER)
                    elif val <= 5.0 and dist <= 3.0:
                        Painter.set(level, cell, terrain.EMPTY_DECO)
        else:
            Painter.fill_ellipse(level, self, 3, terrain.EMPTY)

    def _find_internal_cells(self, level: GenLevel, start: int) -> List[int]:
        w = level.width()
        neighbours4 = _neighbours4(w)
        visited = {start}
        result = [start]
        queue = deque([start])
        while queue:
            cell = queue.popleft()
            for off in neighbours4:
                nb = cell + off
                if nb in visited or not _inside_map(level, nb):
                    continue
                if level.map[nb] not in (terrain.MINE_CRYSTAL, terrain.WALL):
                    visited.add(nb)
                    result.append(nb)
                    queue.append(nb)
        return result


class MineSmallRoom(_MineCaveRoom):
    def __init__(self) -> None:
        super().__init__()
        self.size_cat = SizeCategory.NORMAL

    def min_width(self) -> int:
        return max(6, super().min_width())

    def min_height(self) -> int:
        return max(6, super().min_height())

    def size_cat_probs(self) -> List[float]:
        return [1.0, 0.0, 0.0]

    def _fill(self) -> float:
        return 0.40

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        super().paint(level, rng)

        quest_type = getattr(level, "quest_type", BlacksmithQuestState.CRYSTAL)
        if quest_type == BlacksmithQuestState.CRYSTAL:
            for _ in range((self.width() * self.height()) // 3):
                r = self.random(rng, 1)
                if level.map[level.point_to_cell(r)] != terrain.WALL:
                    Painter.set(level, r, terrain.MINE_CRYSTAL)
        elif quest_type == BlacksmithQuestState.GNOLL:
            doors = _lock_gnoll_doors(self, rng)
            for p in self.get_points():
                cell = level.point_to_cell(p)
                if level.map[cell] == terrain.EMPTY:
                    dist = 1000.0
                    for d in doors:
                        dist = min(dist, _point_distance(p, d))
                    dist = gate(1.0, dist, 5.0)
                    val = rng.FloatMax(dist * dist)
                    if val <= 0.75 or dist <= 1.0:
                        Painter.set(level, cell, terrain.MINE_BOULDER)
                    elif val <= 5.0 and dist <= 2.0:
                        Painter.set(level, cell, terrain.EMPTY_DECO)


class MineSecretRoom(SecretRoom):
    def max_width(self) -> int:
        return 7

    def max_height(self) -> int:
        return 7

    def paint(self, level: GenLevel, rng: SPDRandom) -> None:
        Painter.fill(level, self, terrain.WALL)
        ent = self.entrance()
        if ent is not None:
            ent.set(DoorType.HIDDEN)

        quest_type = getattr(level, "quest_type", BlacksmithQuestState.CRYSTAL)
        if quest_type == BlacksmithQuestState.CRYSTAL:
            Painter.fill(level, self, 1, terrain.MINE_CRYSTAL)
        elif quest_type == BlacksmithQuestState.GNOLL:
            Painter.fill(level, self, 1, terrain.EMPTY_SP)
            qty = rng.NormalIntRange(4, 5)
            heap = level.drop(
                frozenset({"DarkGold", f"qty:{qty}"}),
                level.point_to_cell(self.center(rng)),
            )
            heap.type = "CHEST"
            return
        else:
            Painter.fill(level, self, 1, terrain.EMPTY)

        gold_amount = rng.NormalIntRange(4, 5)
        for _ in range(gold_amount):
            while True:
                cell = level.point_to_cell(self.random(rng, 1))
                if level.map[cell] != terrain.WALL_DECO:
                    break
            Painter.set(level, cell, terrain.WALL_DECO)


class MiningLevelPainter(CavesPainter):
    def __init__(self) -> None:
        super().__init__()
        self.gold_to_add = 0

    def padding(self, level: GenLevel) -> int:
        return 3

    def set_gold(self, amount: int) -> "MiningLevelPainter":
        self.gold_to_add = amount
        return self

    def _generate_gold(self, rng: SPDRandom, level: GenLevel, rooms: List[Room] = None) -> None:
        m = level.map
        w = level.width()
        neighbours4 = _neighbours4(w)

        for i in range(level.length()):
            if m[i] == terrain.WALL_DECO:
                self.gold_to_add -= 1

        for heap in level.heaps.values():
            for item in getattr(heap, "items", []):
                if isinstance(item, frozenset) and "DarkGold" in item:
                    qty = 1
                    for tag in item:
                        if isinstance(tag, str) and tag.startswith("qty:"):
                            qty = int(tag[4:])
                    self.gold_to_add -= qty

        room_list = list(rooms or [])
        safety = 0
        while self.gold_to_add > 0 and safety < 200:
            safety += 1
            rng.shuffle(room_list)
            placed_any = False
            for r in room_list:
                if isinstance(r, MineSecretRoom):
                    continue
                candidates: List[int] = []
                for p in r.get_points():
                    i = level.point_to_cell(p)
                    if _inside_map(level, i) and self.gold_to_add > 0 and m[i] == terrain.WALL:
                        for off in neighbours4:
                            if _inside_map(level, i + off) and m[i + off] != terrain.WALL:
                                candidates.append(i)
                                break

                if self.gold_to_add > 0 and candidates:
                    pos = rng.element(candidates)
                    m[pos] = terrain.WALL_DECO
                    self.gold_to_add -= 1
                    placed_any = True

                    if self.gold_to_add > 0:
                        off = neighbours4[rng.IntMax(4)]
                        if _inside_map(level, pos + off) and m[pos + off] == terrain.WALL:
                            m[pos + off] = terrain.WALL_DECO
                            self.gold_to_add -= 1
                        if self.gold_to_add > 0 and rng.IntMax(2) == 0:
                            off = neighbours4[rng.IntMax(4)]
                            if _inside_map(level, pos + off) and m[pos + off] == terrain.WALL:
                                m[pos + off] = terrain.WALL_DECO
                                self.gold_to_add -= 1
            if not placed_any:
                break

    def _paint_doors(self, rng: SPDRandom, l: GenLevel, rooms: List[Room]) -> None:
        room_merges: dict = {}
        hidden_door_chance = 0.90

        for r in rooms:
            for n in list(r.connected.keys()):
                d = r.connected[n]
                if d is None:
                    continue
                door = d.x + d.y * l.width()

                if d.type in (DoorType.WALL, DoorType.HIDDEN):
                    l.map[door] = terrain.WALL
                else:
                    if rng.Float() < hidden_door_chance:
                        d.type = DoorType.HIDDEN
                        graph.build_distance_map(rooms, r)
                        if n.distance == graph.INFINITY:
                            l.map[door] = terrain.EMPTY
                            d.type = DoorType.EMPTY
                        else:
                            l.map[door] = terrain.WALL
                    else:
                        l.map[door] = terrain.EMPTY
                        d.type = DoorType.EMPTY

                if l.map[door] == terrain.EMPTY:
                    if room_merges.get(r) is n or room_merges.get(n) is r:
                        continue
                    if self._merge_rooms(rng, l, r, n, d, terrain.EMPTY):
                        room_merges[r] = n
                        room_merges[n] = r

    def decorate(self, rng: SPDRandom, level: GenLevel, rooms: List[Room]) -> None:
        super().decorate(rng, level, rooms)
        for i in range(level.length()):
            if level.map[i] == terrain.CHASM:
                level.map[i] = terrain.EMPTY


def _init_mining_rooms(rng: SPDRandom) -> List[Room]:
    init_rooms: List[Room] = []
    entrance = MineEntrance()
    entrance.init_size_cat(rng)
    init_rooms.append(entrance)

    giant = MineGiantRoom()
    giant.init_size_cat(rng)
    init_rooms.append(giant)

    for _ in range(3):
        large = MineLargeRoom()
        large.init_size_cat(rng)
        init_rooms.append(large)

    small_count = rng.NormalIntRange(6, 8)
    for _ in range(small_count):
        small = MineSmallRoom()
        small.init_size_cat(rng)
        init_rooms.append(small)

    for _ in range(2):
        init_rooms.append(MineSecretRoom())

    return init_rooms


def _add_border_darkening(level: GenLevel) -> None:
    w = level.width()
    h = level.height()
    level.custom_tiles.append({
        "texture": "caves_quest",
        "x": 0,
        "y": 0,
        "w": w,
        "h": 1,
        "tiles": [[1] * w],
    })

    wall_tiles: List[List[int]] = []
    for y in range(h):
        row: List[int] = []
        for x in range(w):
            if x == 0 or x == w - 1:
                row.append(1)
            elif y >= h - 2:
                row.append(2)
            else:
                row.append(-1)
        wall_tiles.append(row)
    level.custom_walls.append({
        "texture": "caves_quest",
        "x": 0,
        "y": 0,
        "w": w,
        "h": h,
        "tiles": wall_tiles,
    })


def _create_mining_mobs(rng: SPDRandom, level: GenLevel, quest_type: int) -> None:
    mobs_to_spawn = max(1, (3 + level.depth % 5 + rng.IntMax(3)) - 1)
    mob_cls = "CrystalWisp" if quest_type == BlacksmithQuestState.CRYSTAL else "GnollGuard"

    std_rooms: List[Room] = []
    for r in level.rooms:
        if isinstance(r, StandardRoom):
            for _ in range(r.mob_spawn_weight()):
                std_rooms.append(r)
    rng.shuffle(std_rooms)

    width = level.width()
    entrance_cell = level.entrance()
    entrance_fov = [False] * level.length()
    c = level.cell_to_point(entrance_cell)
    cast_shadow(c.x, c.y, width, entrance_fov, level.los_blocking, 8)

    entrance_walkable = [not s for s in level.solid]
    re = level.room_entrance
    if re is not None:
        for y in range(re.top + 1, re.bottom):
            for x in range(re.left + 1, re.right):
                cell = x + y * width
                if level.passable[cell]:
                    entrance_walkable[cell] = True
    distance = build_distance_map_limited(entrance_cell, entrance_walkable, width, level.height(), 8)

    def _rejected(pos: int, room: Room) -> bool:
        return (
            level.find_mob(pos) is not None
            or entrance_fov[pos]
            or distance[pos] is not None
            or not level.passable[pos]
            or level.solid[pos]
            or not room.can_place_character(level.cell_to_point(pos), level)
            or level.traps.get(pos) is not None
            or level.plants.get(pos) is not None
        )

    def _make_mob() -> GenMob:
        extra = {"color_variant": rng.IntMax(3)} if mob_cls == "CrystalWisp" else None
        return GenMob(cls_name=mob_cls, depth=level.depth, extra=extra)

    room_idx = 0
    total_attempts = 0
    max_attempts = max(200, len(std_rooms) * 20)

    while mobs_to_spawn > 0 and total_attempts < max_attempts:
        total_attempts += 1
        if room_idx >= len(std_rooms):
            room_idx = 0
        room = std_rooms[room_idx]
        room_idx += 1

        mob = _make_mob()
        placed = False
        for _ in range(31):
            pos = level.point_to_cell(room.random(rng))
            if not _rejected(pos, room):
                mob.pos = pos
                placed = True
                break

        if placed:
            mobs_to_spawn -= 1
            level.mobs.append(mob)

    for m in level.mobs:
        if 0 <= m.pos < level.length() and level.map[m.pos] in (terrain.HIGH_GRASS, terrain.FURROWED_GRASS):
            level.map[m.pos] = terrain.GRASS
            level.los_blocking[m.pos] = False


def _mining_random_drop_cell(rng: SPDRandom, level: GenLevel, room_type) -> int:
    for _ in range(100):
        rng.shuffle(level.rooms)
        room = next((r for r in level.rooms if isinstance(r, room_type)), None)
        if room is None:
            return -1
        if room is level.room_entrance:
            continue
        pos = level.point_to_cell(room.random(rng))
        if (level.passable[pos]
                and not level.solid[pos]
                and level.heaps.get(pos) is None
                and room.can_place_item(level.cell_to_point(pos), level)
                and level.find_mob(pos) is None
                and level.traps.get(pos) is None):
            return pos
    return -1


def _create_mining_items(rng: SPDRandom, level: GenLevel, quest_type: int) -> None:
    food_count = 2 if quest_type == BlacksmithQuestState.GNOLL else 1
    for _ in range(food_count):
        cell = _mining_random_drop_cell(rng, level, MineSmallRoom)
        if cell == -1:
            cell = _mining_random_drop_cell(rng, level, StandardRoom)
        if cell != -1:
            if level.map[cell] in (terrain.HIGH_GRASS, terrain.FURROWED_GRASS):
                level.map[cell] = terrain.GRASS
                level.los_blocking[cell] = False
            level.drop(frozenset({"Food"}), cell)


def build_mining_level(
    rng: SPDRandom,
    depth: int,
    run_state: Optional[RunState] = None,
    quest_type: int = BlacksmithQuestState.CRYSTAL,
) -> Tuple[GenLevel, List[Room]]:
    if quest_type not in (BlacksmithQuestState.CRYSTAL, BlacksmithQuestState.GNOLL):
        quest_type = BlacksmithQuestState.CRYSTAL

    region = "caves_crystal" if quest_type == BlacksmithQuestState.CRYSTAL else "caves_gnoll"

    level = GenLevel(depth, Feeling.NONE)
    level.run_state = run_state
    level.branch = 1
    level.region = region
    level.quest_type = quest_type

    while True:
        builder = (
            FigureEightBuilder()
            .set_path_length(0.8, [1.0])
            .set_tunnel_length([1.0], [1.0])
        )
        init_rooms = _init_mining_rooms(rng)
        rng.shuffle(init_rooms)
        for r in init_rooms:
            r.neighbours.clear()
            r.connected.clear()
        rooms = builder.build(list(init_rooms), rng, depth)
        if rooms is not None:
            break

    level.layout_kind = "figure_eight"

    painter = (
        MiningLevelPainter()
        .set_gold(rng.NormalIntRange(45, 47))
        .set_water(0.35, 6)
        .set_grass(0.10, 3)
    )
    painter.paint(rng, level, rooms)
    _add_border_darkening(level)

    level.rooms = rooms
    level.room_entrance = next(r for r in rooms if r.is_entrance())
    level.room_exit = None
    level.build_flag_maps()

    _create_mining_mobs(rng, level, quest_type)
    _create_mining_items(rng, level, quest_type)

    return level, rooms
