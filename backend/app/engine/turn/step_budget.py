import math
from typing import Tuple

from app.engine.game.constants import TURN_TIME_EPSILON
from app.engine.turn.actions import _move_cost_for_speed, _move_speed


def step_budget(game, actor) -> Tuple[int, int]:
    """(steps left before the next whole time unit, steps per whole unit)."""
    player = actor.player
    speed = _move_speed(game, player)
    if speed <= 0:
        return 0, 0
    cost = _move_cost_for_speed(speed)
    per_turn = max(1, round(1 / cost))
    now = game.scheduler.now
    next_unit = math.floor(now + TURN_TIME_EPSILON) + 1.0
    remaining = max(0.0, next_unit - max(actor.scheduled_time, now))
    left = min(per_turn, int(math.floor(remaining / cost + TURN_TIME_EPSILON)))
    return left, per_turn
