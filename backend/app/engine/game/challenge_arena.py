# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `ScrollOfChallenge.ChallengeArena`.

`setup(pos)` builds an arena of every passable cell within 1-3 steps (by how
open the surroundings are; 1 on boss floors 5/10/20). The hero takes 67% damage
while it lasts; it ends after 100 turns, on leaving the arena, or on changing
floor.
"""

from collections import deque

from app.engine.entities.buffs import add_buff, has_buff, remove_buff

CHALLENGE_ARENA_DURATION = 100.0
_BOSS_DEPTHS = (5, 10, 20)
_NEIGHBOURS8 = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))


def _arena_distance(game, floor, pos, depth: int) -> int:
    if depth in _BOSS_DEPTHS:
        return 1
    visible = game.get_visible_tiles(pos, radius=8, floor_id=floor.floor_id)
    count = len(visible)
    if count < 30:
        return 1
    if count >= 100:
        return 3
    return 2


def setup_challenge_arena(game, player) -> None:
    floor = game._get_or_create_floor(player.floor_id)
    start = (player.pos.x, player.pos.y)
    dist = _arena_distance(game, floor, player.pos, player.floor_id)
    cells = {start}
    queue = deque([(start, 0)])
    flags = floor.flags
    while queue:
        (x, y), d = queue.popleft()
        if d >= dist:
            continue
        for dx, dy in _NEIGHBOURS8:
            nx, ny = x + dx, y + dy
            if (nx, ny) in cells or not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if flags is None or not (flags.passable[ny][nx] or flags.avoid[ny][nx]):
                continue
            cells.add((nx, ny))
            queue.append(((nx, ny), d + 1))
    player.challenge_arena_cells = cells
    player.challenge_arena_floor = player.floor_id
    add_buff(player.buffs, "challenge_arena", duration=CHALLENGE_ARENA_DURATION, level=1)


def challenge_arena_turn(player) -> None:
    """ChallengeArena.act / Level.activateTransition: leaving ends it."""
    if not has_buff(player.buffs, "challenge_arena"):
        return
    if player.floor_id != player.challenge_arena_floor \
            or (player.pos.x, player.pos.y) not in player.challenge_arena_cells:
        remove_buff(player.buffs, "challenge_arena")
