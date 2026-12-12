import time

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.mobs.npcs import Shopkeeper
from app.engine.entities.mobs.sewers import Rat
from app.engine.game.constants import (
    TICK_DURATION,
    TIME_TO_MOVE_BASE,
    TURN_MOVE_TIME_SCALE,
)
from app.engine.turn.exploration import hero_sees_hostile
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg
from app.schemas.common import Direction

MOVE = TIME_TO_MOVE_BASE * TURN_MOVE_TIME_SCALE


@pytest.fixture
def room():
    g = TurnBasedGameInstance("exploration")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
    floor.rebuild_flags()
    floor.mobs.clear()
    return g


def _hero(g, pid, x, y):
    p = g.add_player(pid, pid)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    return p


def _mob(g, x, y, mob_cls=Rat, **fields):
    mob = mob_cls(id=f"mob-{x}-{y}", pos=Position(x=x, y=y), **fields)
    mob.ai_state = "sleeping"
    g._get_or_create_floor(1).mobs[mob.id] = mob
    return mob


def _pump(g, ticks=4):
    for _ in range(ticks):
        for p in g.players.values():
            p.movement._cooldown_until = 0.0
        g.update_tick(TICK_DURATION)


def _move(direction=Direction.RIGHT):
    return msg.Move(type="MOVE", direction=direction)


def test_idle_explorer_does_not_stall_a_teammates_far_tap_walk(room):
    walker = _hero(room, "walker", 3, 3)
    idler = _hero(room, "idler", 3, 12)
    _pump(room)

    assert room.submit_turn_action(walker.id, msg.TapCell(type="TAP_CELL", x=9, y=3))
    _pump(room, 12)

    assert (walker.pos.x, walker.pos.y) == (9, 3)
    assert room.scheduler.now == pytest.approx(6 * MOVE)
    assert (idler.pos.x, idler.pos.y) == (3, 12)
    assert room.turn_state_for(idler.id)["is_my_turn"] is True


def test_all_idle_explorers_leave_the_clock_alone(room):
    _hero(room, "a", 3, 3)
    _hero(room, "b", 12, 12)
    _pump(room, 40)

    assert room.scheduler.now == 0.0


def test_sleeping_hostile_in_view_makes_the_hero_block_the_clock_and_arms_the_timer(room):
    hero = _hero(room, "a", 3, 3)
    _mob(room, 7, 3)
    _pump(room)

    assert hero_sees_hostile(room, hero) is True
    assert room.scheduler.now == 0.0
    assert room.turn_timer_remaining() is not None
    state = room.turn_state_for(hero.id)
    assert state["exploring"] is False
    assert state["timer"] is not None
    assert state["order"][0]["needs_input"] is True


def test_hostile_out_of_view_does_not_count(room):
    hero = _hero(room, "a", 3, 3)
    floor = room._get_or_create_floor(1)
    for y in range(20):
        floor.grid[y][6] = TileType.WALL
    floor.rebuild_flags()
    _mob(room, 10, 3)

    assert hero_sees_hostile(room, hero) is False


def test_neutral_and_friendly_characters_in_view_do_not_count(room):
    hero = _hero(room, "a", 3, 3)
    _mob(room, 7, 3, faction=Faction.NEUTRAL)
    _mob(room, 7, 5, Shopkeeper)
    _pump(room)

    assert hero_sees_hostile(room, hero) is False
    assert room.turn_timer_remaining() is None
    assert room.turn_state_for(hero.id)["exploring"] is True


def test_invisible_hostile_does_not_count(room):
    hero = _hero(room, "a", 3, 3)
    mob = _mob(room, 7, 3)
    mob.invisible = 5

    assert hero_sees_hostile(room, hero) is False


def test_timer_does_not_force_wait_a_parked_hero(room):
    hero = _hero(room, "a", 3, 3)
    _pump(room)
    assert room.turn_timer_remaining() is None

    room._turn_deadline = time.monotonic() - 1.0
    _pump(room, 10)

    assert room._player_actors[hero.id].scheduled_time == 0.0
    assert room.scheduler.now == 0.0


def test_parked_hero_acts_the_moment_input_arrives(room):
    hero = _hero(room, "a", 3, 3)
    other = _hero(room, "b", 12, 12)
    _pump(room, 40)
    assert room.scheduler.now == 0.0

    assert room.submit_turn_action(hero.id, _move()) is True
    _pump(room, 1)

    assert (hero.pos.x, hero.pos.y) == (4, 3)
    assert room._player_actors[hero.id].scheduled_time == pytest.approx(MOVE)
    assert room.turn_state_for(other.id)["is_my_turn"] is True


def test_parked_hero_stays_due_while_the_world_advances(room):
    walker = _hero(room, "walker", 3, 3)
    idler = _hero(room, "idler", 3, 12)
    _pump(room)
    assert room.submit_turn_action(walker.id, msg.TapCell(type="TAP_CELL", x=9, y=3))
    _pump(room, 6)

    assert room.scheduler.now > 0.0
    assert room._player_actors[idler.id].scheduled_time >= room.scheduler.now
    assert room._hero_due(room._player_actors[idler.id])
    assert room.submit_turn_action(idler.id, _move()) is True


def test_turn_payload_reports_exploring_and_needs_input(room):
    a = _hero(room, "a", 3, 3)
    b = _hero(room, "b", 12, 12)
    _mob(room, 15, 12)
    _pump(room)

    sa = room.turn_state_for(a.id)
    sb = room.turn_state_for(b.id)
    assert sa["exploring"] is True and sa["is_my_turn"] is True and sa["timer"] is None
    assert sb["exploring"] is False and sb["is_my_turn"] is True and sb["timer"] is not None
    entries = {e["id"]: e for e in sa["order"] if e["kind"] == "player"}
    assert entries[a.id]["exploring"] is True and entries[a.id]["needs_input"] is False
    assert entries[b.id]["exploring"] is False and entries[b.id]["needs_input"] is True
    assert room.turn_state_for("nobody")["exploring"] is False


def test_hero_in_combat_still_blocks_while_a_teammate_explores(room):
    fighter = _hero(room, "fighter", 3, 3)
    _hero(room, "explorer", 3, 15)
    _mob(room, 6, 3)
    _pump(room, 20)

    assert room.scheduler.now == 0.0
    assert room.turn_state_for(fighter.id)["is_my_turn"] is True


def test_a_normal_hero_makes_two_steps_per_time_unit(room):
    hero = _hero(room, "a", 3, 3)
    _mob(room, 12, 3)
    _pump(room)

    for _ in range(2):
        assert room.submit_turn_action(hero.id, _move()) is True
        _pump(room, 2)

    assert (hero.pos.x, hero.pos.y) == (5, 3)
    assert room.scheduler.now == pytest.approx(1.0)
