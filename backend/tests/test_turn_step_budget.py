from unittest.mock import patch

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.turn.instance import TurnBasedGameInstance
from app.engine.turn.step_budget import step_budget


@pytest.fixture
def room():
    g = TurnBasedGameInstance("step-budget")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
    floor.rebuild_flags()
    floor.mobs.clear()
    return g


def _hero(g, pid="hero"):
    p = g.add_player(pid, pid)
    p.pos = Position(x=3, y=3)
    p.floor_id = 1
    g._reconcile_actors()
    return g._player_actors[pid]


def test_fresh_hero_has_full_budget(room):
    actor = _hero(room)
    assert step_budget(room, actor) == (2, 2)


def test_budget_shrinks_after_each_step(room):
    actor = _hero(room)
    actor.scheduled_time = room.scheduler.now + 0.5
    assert step_budget(room, actor) == (1, 2)
    actor.scheduled_time = room.scheduler.now + 1.0
    assert step_budget(room, actor) == (0, 2)


def test_hasted_hero_has_more_steps(room):
    actor = _hero(room)
    with patch.object(type(actor.player), "get_movement_speed", return_value=2.0):
        assert step_budget(room, actor) == (4, 4)


def test_hero_busy_past_next_unit_has_no_steps(room):
    actor = _hero(room)
    actor.scheduled_time = room.scheduler.now + 1.5
    assert step_budget(room, actor) == (0, 2)


def test_immobilized_hero_reports_zero(room):
    actor = _hero(room)
    with patch.object(type(actor.player), "get_movement_speed", return_value=0.0):
        assert step_budget(room, actor) == (0, 0)


def test_payload_carries_budget_top_level_and_in_order(room):
    actor = _hero(room)
    actor.scheduled_time = room.scheduler.now + 0.5
    state = room.turn_state_for("hero")
    assert (state["steps_left"], state["steps_per_turn"]) == (1, 2)
    entry = next(e for e in state["order"] if e["id"] == "hero")
    assert (entry["steps_left"], entry["steps_per_turn"]) == (1, 2)


def test_inactive_viewer_payload_defaults_to_zero(room):
    state = room.turn_state_for("nobody")
    assert (state["steps_left"], state["steps_per_turn"]) == (0, 0)
