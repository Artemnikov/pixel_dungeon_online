"""Per-hero SPD time in turn rooms: each hero's `scheduled_time`, the world
clock that only advances while no active hero is due, and the hero time API.
"""

import time

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.mobs.sewers import Rat
from app.engine.game.boss_targets import hero_cooldown_turns
from app.engine.game.constants import TICK_DURATION, TIME_TO_WAIT
from app.engine.manager import GameInstance
from app.engine.turn import instance as turn_instance
from app.engine.turn.actions import TurnAction
from app.engine.turn.instance import TurnBasedGameInstance
from app.schemas import messages as msg
from app.schemas.common import Direction

TICK = TICK_DURATION
WAIT = msg.Wait(type="WAIT")


@pytest.fixture
def room():
    g = TurnBasedGameInstance("hero-time")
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
    watcher = Rat(id=f"watcher-{pid}", pos=Position(x=x, y=y + 3))
    watcher.ai_state = "sleeping"
    g._get_or_create_floor(1).mobs[watcher.id] = watcher
    return p


def _pump(g, ticks=3):
    for _ in range(ticks):
        for p in g.players.values():
            p.movement._cooldown_until = 0.0
        g.update_tick(TICK)


def _actor(g, hero):
    return g._player_actors[hero.id]


def _costed(g, hero, cost, run=None):
    action = TurnAction(cost, run or (lambda game, player, message: None), "TEST", WAIT)
    return action


def _submit(g, hero, action, monkeypatch):
    monkeypatch.setattr(turn_instance, "build_turn_action", lambda game, player, message: action)
    return g.submit_turn_action(hero.id, WAIT)


def test_long_action_keeps_hero_busy_while_the_other_waits(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    b = _hero(room, "b", 10, 10)
    _pump(room)
    assert _submit(room, a, _costed(room, a, 3.0), monkeypatch)
    monkeypatch.undo()
    _pump(room)
    assert room.scheduler.now == 0.0
    assert _actor(room, a).scheduled_time == 3.0
    for expected in (1.0, 2.0, 3.0):
        assert room.submit_turn_action(b.id, WAIT) is True
        _pump(room)
        assert room.scheduler.now == expected
        assert room.turn_state_for(b.id)["is_my_turn"] is True
        due_a = room.turn_state_for(a.id)["is_my_turn"]
        assert due_a is (expected == 3.0)
    assert room.turn_state_for(a.id)["turn"] == 3


def test_hasted_hero_moves_twice_as_often_as_a_normal_hero(room, monkeypatch):
    fast = _hero(room, "fast", 2, 2)
    slow = _hero(room, "slow", 2, 10)
    original = type(fast).get_movement_speed
    monkeypatch.setattr(
        type(fast), "get_movement_speed",
        lambda self, enemies_nearby=False: 2.0 if self is fast else original(self, enemies_nearby))
    _pump(room)
    moves = {fast.id: 0, slow.id: 0}
    while room.scheduler.now < 1.0:
        for hero in (fast, slow):
            actor = _actor(room, hero)
            if room.scheduler.now < 1.0 and room._hero_due(actor):
                before = hero.pos.x
                assert room.submit_turn_action(hero.id, msg.Move(type="MOVE", direction=Direction.RIGHT))
                _pump(room, 1)
                moves[hero.id] += hero.pos.x - before
        _pump(room, 1)
    assert moves == {fast.id: 4, slow.id: 2}


def test_spend_overrides_listed_cost(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _pump(room)

    def run(game, player, message):
        game.spend_hero(player, 2.0)
        game.spend_hero(player, 0.5)

    assert _submit(room, a, _costed(room, a, 1.0, run), monkeypatch)
    _pump(room, 1)
    assert _actor(room, a).scheduled_time == 2.5
    assert room.hero_cooldown(a) == 2.5 - room.scheduler.now


def test_refund_makes_the_action_free(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _pump(room)

    def run(game, player, message):
        game.refund_hero_turn(player)

    assert _submit(room, a, _costed(room, a, 1.0, run), monkeypatch)
    _pump(room, 1)
    assert room.scheduler.now == 0.0
    assert room._hero_due(_actor(room, a))
    assert room.turn_state_for(a.id)["is_my_turn"] is True


def test_costed_submission_rejected_when_busy_but_free_accepted(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _hero(room, "b", 10, 10)
    _pump(room)
    assert _submit(room, a, _costed(room, a, 3.0), monkeypatch)
    monkeypatch.undo()
    _pump(room, 1)
    assert not room._hero_due(_actor(room, a))
    assert room.submit_turn_action(a.id, WAIT) is False
    assert room.submit_turn_action(a.id, msg.Move(type="MOVE", direction=Direction.RIGHT)) is False
    free = TurnAction(0.0, lambda game, player, message: None, "FREE", WAIT)
    assert _submit(room, a, free, monkeypatch) is True


def test_timer_force_wait_only_hits_due_heroes(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    b = _hero(room, "b", 10, 10)
    _pump(room)
    assert _submit(room, a, _costed(room, a, 3.0), monkeypatch)
    monkeypatch.undo()
    _pump(room, 1)
    assert room.scheduler.now == 0.0
    assert room._turn_deadline is not None
    room._turn_deadline = time.monotonic() - 1.0
    _pump(room, 1)
    assert _actor(room, a).scheduled_time == 3.0
    assert room.scheduler.now == 1.0
    assert _actor(room, b).scheduled_time == TIME_TO_WAIT


def test_payload_is_consistent_for_busy_and_due_heroes(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    b = _hero(room, "b", 10, 10)
    _pump(room)
    assert _submit(room, a, _costed(room, a, 3.0), monkeypatch)
    monkeypatch.undo()
    assert room.submit_turn_action(b.id, WAIT)
    _pump(room, 1)
    assert room.scheduler.now == 1.0

    sa = room.turn_state_for(a.id)
    sb = room.turn_state_for(b.id)
    assert sa["time"] == 1.0 and sa["my_time"] == 3.0 and sa["busy_turns"] == 2.0
    assert sb["time"] == 1.0 and sb["my_time"] == 1.0 and sb["busy_turns"] == 0.0
    assert sa["is_my_turn"] is False and sb["is_my_turn"] is True
    assert sa["timer"] is None and sb["timer"] is not None
    entries = {e["id"]: e for e in sa["order"]}
    assert entries[a.id]["due"] is False and entries[a.id]["ready_in"] == 2.0
    assert entries[a.id]["has_acted"] is True and entries[a.id]["needs_input"] is False
    assert entries[b.id]["due"] is True and entries[b.id]["ready_in"] == 0.0
    assert entries[b.id]["needs_input"] is True
    gone = room.turn_state_for("nobody")
    assert gone["time"] == 1.0 and gone["my_time"] is None and gone["busy_turns"] == 0.0


def test_mobs_act_before_a_hero_due_at_the_same_time(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    mob = Rat(id="rat", pos=Position(x=15, y=15))
    room._get_or_create_floor(1).mobs[mob.id] = mob
    _pump(room)
    log = []
    monkeypatch.setattr(room, "_tick_mob", lambda m, fl, fid: log.append(("mob", room.scheduler.now)))
    real_take_turn = _actor(room, a).take_turn

    def hero_turn(game):
        log.append(("hero", room.scheduler.now))
        return real_take_turn(game)

    monkeypatch.setattr(_actor(room, a), "take_turn", hero_turn)
    assert room.submit_turn_action(a.id, WAIT)
    _pump(room, 1)
    assert room.scheduler.now == 1.0
    assert room.submit_turn_action(a.id, WAIT)
    _pump(room, 1)
    kinds = [k for k, _ in log]
    assert kinds[:2] == ["hero", "mob"]
    assert room.turn_state_for(a.id)["is_my_turn"] is True


def test_upkeep_runs_when_now_crosses_an_integer(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _pump(room)
    calls = []
    monkeypatch.setattr(turn_instance, "run_turn_upkeep", lambda game: calls.append(game.scheduler.now))
    base = room._upkeep_units
    assert _submit(room, a, _costed(room, a, 2.5), monkeypatch)
    monkeypatch.undo()
    monkeypatch.setattr(turn_instance, "run_turn_upkeep", lambda game: calls.append(game.scheduler.now))
    _pump(room, 1)
    assert room.scheduler.now == 2.5
    assert room._upkeep_units - base == 2
    assert len(calls) == 2


def test_downed_hero_does_not_block_the_world(room):
    a = _hero(room, "a", 3, 3)
    b = _hero(room, "b", 10, 10)
    _pump(room)
    a.is_downed = True
    assert room.submit_turn_action(b.id, WAIT)
    _pump(room, 1)
    assert room.scheduler.now == 1.0
    assert room.turn_state_for(a.id)["is_my_turn"] is False


def test_joining_hero_starts_due_at_the_current_time(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _pump(room)
    for _ in range(2):
        assert room.submit_turn_action(a.id, WAIT)
        _pump(room, 1)
    assert room.scheduler.now == 2.0
    c = _hero(room, "c", 10, 10)
    _pump(room, 1)
    assert _actor(room, c).scheduled_time == 2.0
    assert room.turn_state_for(c.id)["is_my_turn"] is True


def test_hero_cooldown_is_scheduled_time_minus_now(room, monkeypatch):
    a = _hero(room, "a", 3, 3)
    _hero(room, "b", 10, 10)
    _pump(room)
    assert room.hero_cooldown(a) == 0.0
    assert _submit(room, a, _costed(room, a, 2.0), monkeypatch)
    _pump(room, 1)
    assert room.hero_cooldown(a) == 2.0
    assert hero_cooldown_turns(room, a) == 2.0
    assert hero_cooldown_turns(room, None) == 1.0


def test_realtime_hero_time_api_is_inert():
    g = GameInstance("rt")
    p = g.add_player("p1", "Hero")
    g.spend_hero(p, 3.0)
    g.refund_hero_turn(p)
    p.action_until = 0.0
    assert g.hero_cooldown(p) == 1.0
    p.action_until = time.time() + 5.0
    assert 4.0 < g.hero_cooldown(p) <= 5.0
