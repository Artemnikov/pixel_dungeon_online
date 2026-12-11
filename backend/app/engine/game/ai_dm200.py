import time

from app.engine.game.ai_ranged_common import ranged_approach
from app.engine.game.blobs import seed_gas
from app.engine.game.constants import DM200_VENT_PATH_GAS, DM200_VENT_TARGET_GAS
from app.engine.systems.ballistica import ballistica_path


"""DM-200 / DM-201: vents toxic gas along the line to its target at range with
cooldown (SPD DM200.zap). The vent deals no direct damage; the gas does."""


def _update_dm200(game, mob, floor, floor_id: int) -> bool:
    approach = ranged_approach(game, mob, floor_id)
    if approach is None:
        return False
    target, dist, in_los = approach

    vent_cooldown = getattr(mob, "vent_cooldown", 0)
    if vent_cooldown > 0:
        mob.vent_cooldown = max(0, vent_cooldown - 1)

    if dist <= mob.attack_range and in_los and vent_cooldown <= 0:
        _dm200_vent_gas(game, mob, target, floor, floor_id)
        return True

    return False


def _dm200_vent_gas(game, mob, target, floor, floor_id: int):
    bolt_type = getattr(mob, "bolt_type", "toxic_gas")
    game.add_event("RANGED_ATTACK", {
        "source": mob.id,
        "x": mob.pos.x,
        "y": mob.pos.y,
        "target_x": target.pos.x,
        "target_y": target.pos.y,
        "projectile": bolt_type,
        "is_wand": True,
        "sound": "GAS",
        "crit": False,
        "grim_proc": False,
    }, floor_id=floor_id)
    game.add_event("PLAY_SOUND", {"sound": "GAS"}, floor_id=floor_id)

    mob.last_attack_time = time.time()
    mob.vent_cooldown = 30

    path = ballistica_path(mob.pos.x, mob.pos.y, target.pos.x, target.pos.y,
                           floor.flags, floor.width, floor.height)
    for cell in path:
        seed_gas(floor, "toxic_gas", cell, DM200_VENT_PATH_GAS)
    seed_gas(floor, "toxic_gas", path[-1], DM200_VENT_TARGET_GAS)
