import random
import time

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import is_immune
from app.engine.entities.player import Player
from app.engine.game.ai_ranged_common import ranged_approach
from app.engine.game.blobs import seed_gas
from app.engine.game.constants import (
    BURNING_DURATION, NEWBORN_FIRE_CENTRE_VOLUME, NEWBORN_FIRE_WATER_VOLUME,
)
from app.engine.game.run_score import QUEST_WANDMAKER
from app.engine.systems.ballistica import ballistica_path


"""NewbornFireElemental (Wandmaker quest, Ceremonial Candle variant): a
cooldown-gated fireball that deals no direct damage -- it sets fire to the 3x3
around a cell next to its target (SPD Elemental.NewbornFireElemental.zap).
Java charges the fireball for a turn so it can be dodged; this fires on the
same turn instead, matching the DM-200 vent pattern (ai_dm200.py) rather than
adding multi-turn-commit AI infrastructure for this one mob."""

_NEIGHBOURS8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def _update_newborn_elemental(game, mob, floor, floor_id: int) -> bool:
    approach = ranged_approach(game, mob, floor_id)
    if approach is None:
        return False
    target, dist, in_los = approach

    cooldown = getattr(mob, "ranged_cooldown", 0)
    if cooldown > 0:
        mob.ranged_cooldown = max(0, cooldown - 1)

    if dist <= mob.attack_range and in_los and cooldown <= 0:
        _newborn_elemental_fire_bolt(game, mob, target, floor_id)
        return True

    return False


def _clear_shot(floor, src, cell) -> bool:
    path = ballistica_path(src.x, src.y, cell[0], cell[1], floor.flags, floor.width, floor.height)
    return path[-1] == cell


def _newborn_elemental_fire_bolt(game, mob, target, floor_id: int):
    floor = game._get_or_create_floor(floor_id)
    candidates = []
    for dx, dy in _NEIGHBOURS8:
        cell = (target.pos.x + dx, target.pos.y + dy)
        if cell != (mob.pos.x, mob.pos.y) and _clear_shot(floor, mob.pos, cell):
            candidates.append(cell)

    mob.last_attack_time = time.time()
    mob.ranged_cooldown = 40
    if not candidates:
        return

    centre = random.choice(candidates)
    game.add_event("RANGED_ATTACK", {
        "source": mob.id,
        "x": mob.pos.x,
        "y": mob.pos.y,
        "target_x": centre[0],
        "target_y": centre[1],
        "projectile": "fire_bolt",
        "is_wand": True,
        "sound": "BLAST",
        "crit": False,
        "grim_proc": False,
    }, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "BLAST"}, floor_id=floor_id)

    chars = list(game._players_on_floor(floor_id)) + [m for m in floor.mobs.values() if m.is_alive]
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cell = (centre[0] + dx, centre[1] + dy)
            if not (0 <= cell[0] < floor.width and 0 <= cell[1] < floor.height) or floor.flags.solid[cell[1]][cell[0]]:
                continue
            water = floor.grid[cell[1]][cell[0]] == TileType.FLOOR_WATER
            seed_gas(floor, "fire", cell, NEWBORN_FIRE_WATER_VOLUME if water else NEWBORN_FIRE_CENTRE_VOLUME)
            for ch in chars:
                if ch is mob or not ch.is_alive or (ch.pos.x, ch.pos.y) != cell or is_immune(ch, "burning"):
                    continue
                ch.add_buff("burning", duration=BURNING_DURATION, level=1, stack_mode="extend")
                if isinstance(ch, Player):
                    game.add_quest_score(QUEST_WANDMAKER, -200)
