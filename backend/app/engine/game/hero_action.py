# Copyright (C) 2026 ArtemNikov
#
"""SPD's `HeroAction` model for far taps: `Hero.handle` decides what a tap means
once, `Hero.act` runs the stored intent one step at a time, and `Hero.getCloser`
re-plans the route toward the target on every step it needs one.

The intent lives on `PlayerMovementController.hero_action`; the route cached
between steps is the controller's `path_queue` (unit deltas still to walk).
"""

from enum import Enum
from typing import List, Optional, Sequence, Set, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import chebyshev_distance
from app.engine.entities.items.union import Chest
from app.engine.game.ally_warp import interact_reach
from app.engine.game.boss_targets import player_fov
from app.engine.game.constants import HERO_PATH_DETOUR_FACTOR
from app.engine.game.movement.controller import ALCHEMY, ATTACK, INTERACT, MOVE, HeroAction
from app.engine.game.movement.melee import hero_bump_attacks, is_ally_bump, is_npc_target
from app.engine.game.visited_cells import refresh_visited
from app.engine.mechanics.spd_pathfinder import find_path_to_goals

_ORTHOGONAL = ((0, -1), (1, 0), (0, 1), (-1, 0))

# Tiles whose bump-to-enter resolves as an interaction rather than a step; mirrors the tile branches in
# MovementMixin.move_entity. A plain wall is not in this set.
INTERACTABLE_TILES = frozenset(
    {
        TileType.DOOR,
        TileType.OPEN_DOOR,
        TileType.HERO_LKD_DR,
        TileType.LOCKED_DOOR,
        TileType.CRYSTAL_DOOR,
        TileType.LOCKED_EXIT,
        TileType.SECRET_DOOR,
        TileType.WELL,
        TileType.CHASM,
    }
)

Cell = Tuple[int, int]


class HeroActionResult(Enum):
    STEPPED = "stepped"
    ACTED_ATTACK = "acted_attack"
    ACTED_FREE = "acted_free"
    BUMPED = "bumped"
    BLOCKED = "blocked"
    REJECTED = "rejected"
    WAITING = "waiting"
    CANCELLED = "cancelled"


def _is_alchemy_cell(floor, x: int, y: int) -> bool:
    return floor.grid[y][x] == TileType.ALCHEMY or (x, y) in floor.alchemy_pots


def _is_free_interaction_target(mob) -> bool:
    return is_npc_target(mob) and getattr(mob, "name", "") != "Sheep"


def resolve_hero_action(game, player, x: int, y: int) -> Optional[HeroAction]:
    """`Hero.handle`: what a tap on (x, y) asks the hero to do, or None for nothing."""
    floor = game._get_or_create_floor(player.floor_id)
    if floor is None or not (0 <= x < floor.width and 0 <= y < floor.height):
        return None
    if (x, y) == (player.pos.x, player.pos.y):
        return None
    floor_id = player.floor_id
    if _is_alchemy_cell(floor, x, y):
        return HeroAction(ALCHEMY, x, y, floor_id)
    mob = next((m for m in floor.mobs.values() if m.is_alive and (m.pos.x, m.pos.y) == (x, y)), None)
    if mob is not None and (x, y) in player_fov(game, player):
        kind = ATTACK if hero_bump_attacks(player, mob) else INTERACT
        return HeroAction(kind, x, y, floor_id, mob.id)
    if not _cell_responds_to_bump(game, floor, x, y):
        return None
    return HeroAction(MOVE, x, y, floor_id)


def _cell_responds_to_bump(game, floor, x: int, y: int) -> bool:
    """Whether walking into the cell does anything: a bare wall never does (SPD offers no such move)."""
    if floor.grid[y][x] in INTERACTABLE_TILES:
        return True
    if any(isinstance(item, Chest) for item in game._items_at(floor, x, y)):
        return True
    if floor.flags is None:
        floor.rebuild_flags()
    return bool(floor.flags.passable[y][x] or floor.flags.avoid[y][x])


def _walkable_mask(game, player, floor) -> List[bool]:
    """`level.passable[i] && (visited[i] || mapped[i])` for this hero (avoid-cells too when she flies)."""
    if floor.flags is None:
        floor.rebuild_flags()
    refresh_visited(game, player, floor)
    flags = floor.flags
    w = floor.width
    visited = floor.visited.get(player.id)
    mapped = set(floor.mapped_tiles) if floor.mapped else set()
    flying = bool(getattr(player, "flying", False))
    mask = [False] * (w * floor.height)
    for y in range(floor.height):
        for x in range(w):
            if not (flags.passable[y][x] or (flying and flags.avoid[y][x])):
                continue
            if (visited is not None and visited[y * w + x]) or (x, y) in mapped:
                mask[y * w + x] = True
    return mask


def _occupied_cells(game, player, floor) -> Set[Cell]:
    cells = {(m.pos.x, m.pos.y) for m in floor.mobs.values() if m.is_alive}
    cells.update(
        (p.pos.x, p.pos.y) for p in game._players_on_floor(player.floor_id)
        if p.is_active and p.id != player.id
    )
    return cells


def _cached_step(player, floor, goals: Set[Cell], occupied: Set[Cell], passable) -> Optional[Cell]:
    """The cached route's next delta while it still leads from here to a goal and nothing blocks it."""
    queue = player.movement.path_queue
    if not queue:
        return None
    x, y = player.pos.x, player.pos.y
    cells = []
    for dx, dy in queue:
        x, y = x + dx, y + dy
        cells.append((x, y))
    if cells[-1] not in goals:
        return None
    dx, dy = queue[0]
    nx, ny = player.pos.x + dx, player.pos.y + dy
    if not (0 <= nx < floor.width and 0 <= ny < floor.height):
        return None
    if not passable(nx, ny) or (nx, ny) in occupied:
        return None
    return dx, dy


def hero_step_toward(game, player, floor, goals: Sequence[Cell]) -> Optional[Cell]:
    """`Hero.getCloser`: the (dx, dy) of the hero's next step toward the nearest goal, or None.

    Re-plans only when the cached route stopped being valid. Cells the hero has
    neither seen nor mapped are never routed through, and every character she
    can see blocks the way except on a goal cell."""
    if floor.flags is None:
        floor.rebuild_flags()
    w = floor.width
    goal_set = set(goals)
    flying = bool(getattr(player, "flying", False))
    flags = floor.flags
    occupied = _occupied_cells(game, player, floor)

    def passable(x: int, y: int) -> bool:
        return bool(flags.passable[y][x] or (flying and flags.avoid[y][x]))

    cached = _cached_step(player, floor, goal_set, occupied, passable)
    if cached is not None:
        player.movement.path_queue.popleft()
        return cached

    old_len = len(player.movement.path_queue)
    walkable = _walkable_mask(game, player, floor)
    fov = player_fov(game, player)
    blocked = walkable[:]
    for cx, cy in occupied:
        if (cx, cy) in fov and (cx, cy) not in goal_set:
            blocked[cx + cy * w] = False
    frm = player.pos.x + player.pos.y * w
    path = find_path_to_goals(w, floor.height, frm, [gx + gy * w for gx, gy in goal_set], blocked)
    if not path or (old_len and len(path) > HERO_PATH_DETOUR_FACTOR * old_len):
        player.movement.path_queue.clear()
        return None
    cells = [(c % w, c // w) for c in path]
    prev = (player.pos.x, player.pos.y)
    deltas = []
    for cx, cy in cells:
        deltas.append((cx - prev[0], cy - prev[1]))
        prev = (cx, cy)
    first = deltas[0]
    player.movement.path_queue.clear()
    player.movement.path_queue.extend(deltas[1:])
    return first


def _goal_cells(game, player, floor, action: HeroAction, mob) -> List[Cell]:
    if action.kind == ALCHEMY:
        return [
            (action.x + dx, action.y + dy) for dx, dy in _ORTHOGONAL
            if 0 <= action.x + dx < floor.width and 0 <= action.y + dy < floor.height
            and floor.flags.passable[action.y + dy][action.x + dx]
        ]
    if mob is not None:
        return [(mob.pos.x, mob.pos.y)]
    return [(action.x, action.y)]


def _move_toward(game, player, floor, goals: Sequence[Cell]) -> HeroActionResult:
    step = hero_step_toward(game, player, floor, goals)
    if step is None:
        return HeroActionResult.BLOCKED
    dx, dy = step
    nx, ny = player.pos.x + dx, player.pos.y + dy
    if (nx, ny) in _occupied_cells(game, player, floor):
        player.movement.path_queue.clear()
        return HeroActionResult.BLOCKED
    pre = (player.pos.x, player.pos.y)
    game.move_entity(player.id, dx, dy)
    if (player.pos.x, player.pos.y) == pre:
        player.movement.path_queue.clear()
        return HeroActionResult.REJECTED
    return HeroActionResult.STEPPED


def _bump(game, player, dx: int, dy: int) -> None:
    player.movement.clear_hero_action()
    game.move_entity(player.id, dx, dy)


def _alchemy_arrived(player, action: HeroAction) -> bool:
    return abs(player.pos.x - action.x) + abs(player.pos.y - action.y) <= 1


def _open_alchemy(game, player) -> HeroActionResult:
    player.movement.clear_hero_action()
    game.add_event("OPEN_ALCHEMY", {"player": player.id}, player_id=player.id)
    return HeroActionResult.ACTED_FREE


def _target_mob(game, player, floor, action: HeroAction):
    mob = floor.mobs.get(action.target_id)
    if mob is None or not mob.is_alive or (mob.pos.x, mob.pos.y) not in player_fov(game, player):
        return None
    return mob


def free_interaction_in_range(game, player, action: Optional[HeroAction]) -> bool:
    """Whether `action` is an NPC talk or alchemy pot the hero can already reach, which costs no time."""
    if action is None or action.floor_id != player.floor_id:
        return False
    floor = game._get_or_create_floor(player.floor_id)
    if action.kind == ALCHEMY:
        return _alchemy_arrived(player, action)
    if action.kind != INTERACT:
        return False
    mob = floor.mobs.get(action.target_id)
    return (
        mob is not None and mob.is_alive and _is_free_interaction_target(mob)
        and chebyshev_distance(player.pos.x, player.pos.y, mob.pos.x, mob.pos.y) <= 1
    )


def hero_action_step(game, player) -> HeroActionResult:
    """`Hero.act`: advance the stored intent by one step, or perform it when the hero has arrived."""
    action = player.movement.hero_action
    if action is None:
        return HeroActionResult.CANCELLED
    floor = game._get_or_create_floor(player.floor_id)
    if floor is None or action.floor_id != player.floor_id or player.is_downed or not player.is_alive:
        player.movement.clear_hero_action()
        return HeroActionResult.CANCELLED
    if game.action_blocked(player):
        return HeroActionResult.WAITING

    px, py = player.pos.x, player.pos.y
    if action.kind == MOVE:
        if chebyshev_distance(px, py, action.x, action.y) <= 1:
            _bump(game, player, action.x - px, action.y - py)
            return HeroActionResult.BUMPED
        return _move_toward(game, player, floor, [(action.x, action.y)])

    if action.kind == ALCHEMY:
        if _alchemy_arrived(player, action):
            return _open_alchemy(game, player)
        result = _move_toward(game, player, floor, _goal_cells(game, player, floor, action, None))
        if result == HeroActionResult.STEPPED and _alchemy_arrived(player, action):
            _open_alchemy(game, player)
        return result

    mob = _target_mob(game, player, floor, action)
    if mob is None:
        player.movement.clear_hero_action()
        return HeroActionResult.CANCELLED

    if action.kind == ATTACK:
        if not game.can_attack_mob(player, mob, floor):
            return _move_toward(game, player, floor, _goal_cells(game, player, floor, action, mob))
        if not game.attack_ready(player, player.get_attack_delay()):
            return HeroActionResult.WAITING
        player.movement.clear_hero_action()
        game.attack_mob(player.id, mob.id)
        return HeroActionResult.ACTED_ATTACK

    dist = chebyshev_distance(px, py, mob.pos.x, mob.pos.y)
    if dist <= 1:
        _bump(game, player, mob.pos.x - px, mob.pos.y - py)
        moved = (player.pos.x, player.pos.y) != (px, py)
        return HeroActionResult.ACTED_FREE if _is_free_interaction_target(mob) and not moved else HeroActionResult.BUMPED
    if is_ally_bump(player, mob) and 0 < interact_reach(player, mob) >= dist:
        player.movement.clear_hero_action()
        game.ally_interact(player.id, mob.id)
        game.refund_hero_turn(player)
        return HeroActionResult.ACTED_FREE
    result = _move_toward(game, player, floor, _goal_cells(game, player, floor, action, mob))
    if (
        result == HeroActionResult.STEPPED and _is_free_interaction_target(mob)
        and chebyshev_distance(player.pos.x, player.pos.y, mob.pos.x, mob.pos.y) <= 1
    ):
        _bump(game, player, mob.pos.x - player.pos.x, mob.pos.y - player.pos.y)
    return result
