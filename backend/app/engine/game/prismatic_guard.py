# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `PrismaticGuard` / `ScrollOfPrismaticImage`.

Reading the scroll fully heals an existing image; otherwise the hero holds a
PrismaticGuard with `10 + floor(lvl*2.5)` HP. Each turn the guard regains 0.1
HP and, once a hostile that is hunting is visible within 4 tiles, steps out
as a Prismatic Image next to the hero (on the cell nearest that enemy).
"""

import math
import uuid

from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff, get_buff, remove_buff

PRISMATIC_GUARD_DURATION = 1.0e9
_NEIGHBOURS8 = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))


def prismatic_max_hp(player) -> int:
    return 10 + int(math.floor(player.level * 2.5))


def _images(floor, player):
    return [m for m in floor.mobs.values()
            if m.is_alive and getattr(m, "mob_type", None) == "prismatic_image"
            and getattr(m, "owner_id", None) == player.id]


def read_prismatic_image(game, player) -> None:
    floor = game._get_or_create_floor(player.floor_id)
    images = _images(floor, player)
    for img in images:
        img.hp = img.max_hp
    if images:
        return
    buff = add_buff(player.buffs, "prismatic_guard", duration=PRISMATIC_GUARD_DURATION, level=1)
    if buff is not None:
        player.prismatic_hp = float(prismatic_max_hp(player))


def spawn_prismatic_image(game, player, floor, x: int, y: int, hp: int):
    from app.engine.entities.player import Mob
    img = Mob(
        id=f"prismatic_{uuid.uuid4().hex[:8]}", type="mob", mob_type="prismatic_image",
        name="Prismatic Image", pos=Position(x=x, y=y),
        hp=max(1, hp), max_hp=prismatic_max_hp(player),
        attack=player.attack, defense=player.defense,
        damage_min=getattr(player, "damage_min", 1), damage_max=getattr(player, "damage_max", 4),
        faction="player", owner_id=player.id,
    )
    img.ai_state = "hunting"
    floor.mobs[img.id] = img
    game.add_event("SUMMON", {"id": img.id, "x": x, "y": y, "name": "Prismatic Image"},
                   floor_id=player.floor_id)
    return img


def prismatic_guard_turn(game, player) -> None:
    if get_buff(player.buffs, "prismatic_guard") is None:
        return
    floor = game._get_or_create_floor(player.floor_id)
    visible = set(game.get_visible_tiles(player.pos, radius=game._view_distance(player),
                                         floor_id=player.floor_id, viewer_id=player.id))
    closest, best = None, None
    for mob in floor.mobs.values():
        if not mob.is_alive or mob.faction == player.faction or (mob.pos.x, mob.pos.y) not in visible:
            continue
        if getattr(mob, "ai_state", "") in ("passive", "wandering", "sleeping"):
            continue
        d = max(abs(mob.pos.x - player.pos.x), abs(mob.pos.y - player.pos.y))
        if best is None or d < best:
            closest, best = mob, d
    if closest is not None and best < 5:
        spot = None
        spot_d = None
        for dx, dy in _NEIGHBOURS8:
            nx, ny = player.pos.x + dx, player.pos.y + dy
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                continue
            if not (floor.flags and floor.flags.passable[ny][nx]):
                continue
            if game._entity_at(floor, player.floor_id, nx, ny, "") is not None:
                continue
            d = math.hypot(nx - closest.pos.x, ny - closest.pos.y)
            if spot is None or d < spot_d:
                spot, spot_d = (nx, ny), d
        if spot is not None:
            spawn_prismatic_image(game, player, floor, spot[0], spot[1], int(math.floor(player.prismatic_hp)))
            remove_buff(player.buffs, "prismatic_guard")
            return
    if player.prismatic_hp < prismatic_max_hp(player):
        player.prismatic_hp = min(float(prismatic_max_hp(player)), player.prismatic_hp + 0.1)
