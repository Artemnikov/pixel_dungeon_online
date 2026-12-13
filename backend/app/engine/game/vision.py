# Copyright (C) 2026 ArtemNikov
#
"""Vision / line-of-sight / pathfinding for GameInstance.

Shadowcasting-based FOV (mirrors Shattered Pixel Dungeon), per-tick caches, and
BFS pathfinding used by mob AI and tap-to-travel.
"""

from collections import deque
from typing import Callable, List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position, chebyshev_distance, factions_hostile
from app.engine.game.constants import LIGHT_DISTANCE
from app.engine.mechanics import shadowcaster

from app.engine.game.floor_state import FloorState


MAGICAL_SIGHT_DISTANCE = 12  # MagicalSight.DISTANCE


class VisionMixin:
    def _find_nearest_player(self, pos: Position, floor_id: int, faction: Optional[str] = Faction.DUNGEON):
        candidates = [p for p in self._players_on_floor(floor_id)
                      if p.is_alive and not p.is_downed and not p.has_buff("time_stasis")
                      and (faction is None or p.faction != faction)]
        if not candidates:
            return None

        nearest = None
        min_dist = float("inf")
        for player in candidates:
            distance = self._get_distance(pos, player.pos)
            if distance < min_dist:
                min_dist = distance
                nearest = player
        return nearest

    def _find_nearest_hostile(self, pos: Position, floor_id: int, faction: str = Faction.DUNGEON, exclude_id: Optional[str] = None):
        """Nearest alive enemy entity (Player or Mob of opposing faction) on `floor_id`."""
        candidates: List = [
            p for p in self._players_on_floor(floor_id)
            if (exclude_id is None or p.id != exclude_id) and p.is_alive and not p.is_downed
            and not p.has_buff("time_stasis") and factions_hostile(faction, p.faction)
        ]
        floor = self.floors.get(floor_id)
        if floor is not None:
            candidates.extend(
                m for m in floor.mobs.values()
                if (exclude_id is None or m.id != exclude_id) and m.is_alive and factions_hostile(faction, m.faction)
            )

        nearest = None
        min_dist = float("inf")
        for entity in candidates:
            distance = self._get_distance(pos, entity.pos)
            if distance < min_dist:
                min_dist = distance
                nearest = entity
        return nearest

    def _find_nearest_entity(self, pos: Position, floor_id: int, exclude_id: str):
        """Nearest alive entity (Player or Mob) on `floor_id`, excluding
        `exclude_id`. Used for Amok-buffed mobs, which (per SPD) target the
        nearest creature of any faction rather than only players."""
        candidates: List = [
            p for p in self._players_on_floor(floor_id)
            if p.id != exclude_id and p.is_alive and not p.is_downed
            and not p.has_buff("time_stasis")
        ]
        floor = self.floors.get(floor_id)
        if floor is not None:
            candidates.extend(
                m for m in floor.mobs.values()
                if m.id != exclude_id and m.is_alive
            )

        nearest = None
        min_dist = float("inf")
        for entity in candidates:
            distance = self._get_distance(pos, entity.pos)
            if distance < min_dist:
                min_dist = distance
                nearest = entity
        return nearest

    def _get_distance(self, p1: Position, p2: Position) -> int:
        return chebyshev_distance(p1.x, p1.y, p2.x, p2.y)

    def _get_open_doors(self, floor: FloorState):
        return [
            [x, y]
            for y in range(floor.height)
            for x in range(floor.width)
            if floor.grid[y][x] == TileType.OPEN_DOOR
        ]

    def _invalidate_fov_cache(self):
        """Drop cached shadowcasting results. Call whenever positions, doors, or
        terrain change (every tick and on movement)."""
        self._fov_cache.clear()
        self._blocking_cache.clear()

    def _view_distance(self, entity) -> int:
        """Resolve an entity's effective vision radius. Single hook point for
        Light/Blindness/Farsight buffs, per-floor overrides, and the EyeOfNewt
        trinket's vision-range multiplier (mirrors SPD Level.updateFieldOfView's
        viewDist scaling). Clamped to the shadowcaster's supported range; missing
        field defaults to SPD's 8."""
        from app.engine.entities.trinkets import EyeOfNewt as _EyeOfNewt
        from app.engine.entities.trinkets import trinket_level

        # Per-floor override (SPD Level.viewDistance, e.g. Halls boss arena)
        # is forced onto the heroes only -- mobs keep their own sight. A
        # hero with Light sees at least Light.DISTANCE (Light.attachTo).
        floor_id = getattr(entity, "floor_id", None)
        if floor_id is not None and getattr(entity, "type", None) == "player":
            floor = self.floors.get(floor_id)
            if floor is not None and floor.view_distance is not None:
                vd = floor.view_distance
                if entity.has_buff("light"):
                    vd = max(vd, LIGHT_DISTANCE)
                return max(0, min(vd, shadowcaster.MAX_DISTANCE))

        dist = getattr(entity, "view_distance", 8)
        # Farsight talent: check for dynamic override
        get_view = getattr(entity, "get_view_distance", None)
        if get_view:
            dist = get_view()
        # EyeOfNewt trinket: multiply vision range (reduces FOV radius)
        lvl = trinket_level(entity, "eye_of_newt")
        if lvl >= 0:
            mult = _EyeOfNewt.vision_range_multiplier(lvl)
            dist = int(dist * mult)
        return max(0, min(dist, shadowcaster.MAX_DISTANCE))

    def _effective_blocking(self, floor: "FloorState", viewer_id: Optional[str] = None) -> List[bool]:
        """Flat (y*w+x) LOS-blocking map with open doors cleared and Warden
        exception for high grass.

        SPD bakes door open-state into losBlocking; here DOOR tiles are always
        LOS-blocking and OPEN_DOOR tiles (22) are not, so we just read the flag
        map directly without any occupancy-based override.

        If `viewer_id` is a Warden, HIGH_GRASS and FURROWED_GRASS cells do not
        block LOS."""
        cache_key = (floor.floor_id, viewer_id or "")
        cached = self._blocking_cache.get(cache_key)
        if cached is not None:
            return cached

        w, h = floor.width, floor.height
        los = floor.flags.los_blocking if floor.flags else None
        blocking = [False] * (w * h)

        # Check if viewer is a Warden (sees through high grass)
        is_warden = False
        if viewer_id:
            viewer = self.players.get(viewer_id)
            if viewer:
                subclass_info = getattr(viewer, "subclass_info", None)
                if subclass_info and subclass_info.subclass == "warden":
                    is_warden = True

        for y in range(h):
            row = los[y] if los else None
            grid_row = floor.grid[y]
            base = y * w
            for x in range(w):
                block = row[x] if row else True
                # Warden sees through high/furrowed grass
                if block and is_warden and grid_row[x] in (TileType.HIGH_GRASS, TileType.FURROWED_GRASS):
                    block = False
                blocking[base + x] = block

        self._blocking_cache[cache_key] = blocking
        return blocking

    def _fov_from(self, src: Position, floor: "FloorState", distance: int, viewer_id: Optional[str] = None) -> List[bool]:
        """Shadowcast FOV (flat bool list) from `src` on `floor`, cached per tick."""
        cache_key = (floor.floor_id, src.x, src.y, distance, viewer_id or "")
        cached = self._fov_cache.get(cache_key)
        if cached is not None:
            return cached

        blocking = self._effective_blocking(floor, viewer_id=viewer_id)
        fov = shadowcaster.compute_fov(blocking, floor.width, floor.height, src.x, src.y, distance)
        self._fov_cache[cache_key] = fov
        return fov

    def _is_in_los(self, p1: Position, p2: Position, floor_id: Optional[int] = None,
                   distance: Optional[int] = None, viewer_id: Optional[str] = None) -> bool:
        """True iff p2 lies within p1's shadowcast field of view.

        Unified LOS: vision, mob sight, event audibility, and ranged targeting
        all go through the same recursive shadowcasting as SPD, so none of them
        leak through wall corners."""
        floor = self._get_or_create_floor(floor_id or self.current_floor_id)

        if not (0 <= p1.x < floor.width and 0 <= p1.y < floor.height):
            return False
        if not (0 <= p2.x < floor.width and 0 <= p2.y < floor.height):
            return False

        if distance is None:
            distance = shadowcaster.MAX_DISTANCE

        fov = self._fov_from(p1, floor, distance, viewer_id=viewer_id)
        return fov[p2.y * floor.width + p2.x]

    def _get_next_step_to(self, start: Position, target: Position, floor_id: Optional[int] = None, flying: bool = False,
                          large: bool = False, cell_mask: Optional[Callable[[int, int], bool]] = None) -> Optional[tuple]:
        floor = self._get_or_create_floor(floor_id or self.current_floor_id)

        queue = deque([(start.x, start.y, [])])
        visited = {(start.x, start.y)}

        while queue:
            x, y, path = queue.popleft()

            if x == target.x and y == target.y:
                if path and not (len(path) == 1 and cell_mask is not None and not cell_mask(x, y)):
                    return path[0]
                return None

            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]:
                nx, ny = x + dx, y + dy
                if (
                    0 <= nx < floor.width
                    and 0 <= ny < floor.height
                    and floor.flags
                    and (floor.flags.passable[ny][nx] or (flying and floor.flags.avoid[ny][nx]))
                    and (not large or floor.flags.open_space[ny][nx] or (nx == target.x and ny == target.y))
                    and (cell_mask is None or cell_mask(nx, ny) or (nx == target.x and ny == target.y))
                    and (nx, ny) not in visited
                ):
                    if dx != 0 and dy != 0:
                        if not floor.flags.passable[y][x + dx] or not floor.flags.passable[y + dy][x]:
                            continue

                    blocked = False
                    for mob in floor.mobs.values():
                        if mob.is_alive and mob.pos.x == nx and mob.pos.y == ny:
                            blocked = True
                            break

                    if not blocked:
                        visited.add((nx, ny))
                        queue.append((nx, ny, path + [(dx, dy)]))

            if len(visited) > 400:
                break

        return None

    def _mobs_in_fov(self, player, floor: "FloorState", floor_id: int, include_allies: bool = False) -> List:
        """Living mobs visible to `player` on `floor`, for AOE scrolls (Lullaby,
        Terror, Retribution, Rage). Excludes ally-faction mobs (e.g. shadow
        allies, mirror images) unless `include_allies=True`."""
        from app.engine.entities.base import Faction

        visible = set(self.get_visible_tiles(
            player.pos, radius=self._view_distance(player), floor_id=floor_id,
            viewer_id=player.id))

        result = []
        for mob in floor.mobs.values():
            if not mob.is_alive:
                continue
            if (mob.pos.x, mob.pos.y) not in visible:
                continue
            if not include_allies and mob.faction == Faction.PLAYER:
                continue
            result.append(mob)
        return result

    def get_visible_tiles(self, pos: Position, radius: int = 8, floor_id: Optional[int] = None, viewer_id: Optional[str] = None) -> List[Tuple[int, int]]:
        """Tiles visible from `pos` within `radius`, via recursive shadowcasting
        (matches SPD). The circular cutoff comes from the shadowcaster's ROUNDING
        table, not a separate dist_sq test."""
        floor = self._get_or_create_floor(floor_id or self.current_floor_id)
        w, h = floor.width, floor.height

        # SPD: a blinded (or "shadows"-debuffed) character has no shadowcast
        # FOV at all -- only the "discoverable" sense-radius fallback below.
        viewer = self.players.get(viewer_id) if viewer_id else None
        blind = viewer is not None and viewer.has_buff("blindness")

        if blind:
            fov = [False] * (w * h)
        else:
            distance = max(0, min(radius, shadowcaster.MAX_DISTANCE))
            fov = self._fov_from(pos, floor, distance, viewer_id=viewer_id)

        # Level.updateFieldOfView "sense": discoverable cells within a rounded
        # radius are seen through walls -- radius 1 when blind, MagicalSight's
        # 12 while it lasts.
        sense = 1
        if viewer is not None and viewer.has_buff("magical_sight"):
            sense = MAGICAL_SIGHT_DISTANCE
        if (blind or sense > 1) and floor.flags is not None:
            if not blind:
                fov = list(fov)
            rounding = shadowcaster.ROUNDING[sense]
            cx, cy = pos.x, pos.y
            for ny in range(max(0, cy - sense), min(h - 1, cy + sense) + 1):
                ady = abs(cy - ny)
                if rounding[ady] < ady:
                    left = cx - rounding[ady]
                else:
                    left = sense
                    while rounding[left] < rounding[ady]:
                        left -= 1
                    left = cx - left
                right = min(w - 1, cx + cx - left)
                for nx in range(max(0, left), right + 1):
                    if floor.flags.discoverable[ny][nx]:
                        fov[ny * w + nx] = True

        visible = []
        for y in range(h):
            base = y * w
            for x in range(w):
                if fov[base + x]:
                    visible.append((x, y))
        return visible
