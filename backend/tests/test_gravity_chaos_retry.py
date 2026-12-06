"""GravityChaosTracker.act: a char with another right in its way waits and is pushed again once the others moved."""

import pytest

from app.engine.entities.base import Position
from app.engine.entities.mobs import Rat
from app.engine.game import gravity_chaos
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(24, 12) if request.param == "realtime" else TurnBasedGameInstance("gravity")
    g.players = {}
    floor = g._get_or_create_floor(1)
    if request.param == "turn":
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR] * 24 for _ in range(12)]
        floor.mobs.clear()
        floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=2, y=2)
    p.floor_id = 1
    return g, floor, p


def _mob(floor, mid, x, y, **kw):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=100, max_hp=100, **kw)
    floor.mobs[mid] = mob
    return mob


def _pulse(g, p, monkeypatch, direction=(1, 0)):
    gravity_chaos.start_gravity_chaos(p, positive_only=False)
    p.get_buff("gravity_chaos").state.wait = 0
    monkeypatch.setattr(gravity_chaos.random, "choice", lambda seq: direction)
    gravity_chaos.gravity_chaos_turn(g, p)


def test_a_char_blocked_by_another_is_pushed_after_the_blocker_moves(room, monkeypatch):
    g, floor, p = room
    back = _mob(floor, "a", 5, 8)
    mid = _mob(floor, "b", 6, 8)
    front = _mob(floor, "c", 7, 8)
    _pulse(g, p, monkeypatch)
    assert [(m.pos.x, m.pos.y) for m in (back, mid, front)] == [(8, 8), (9, 8), (10, 8)]


def test_a_char_behind_one_that_cannot_move_stays_put(room, monkeypatch):
    g, floor, p = room
    back = _mob(floor, "a", 5, 8)
    _mob(floor, "b", 6, 8, properties=["IMMOVABLE"])
    _pulse(g, p, monkeypatch)
    assert (back.pos.x, back.pos.y) == (5, 8)


def test_the_push_counts_down_once_however_many_chars_were_blocked(room, monkeypatch):
    g, floor, p = room
    _mob(floor, "a", 5, 8)
    _mob(floor, "b", 6, 8)
    gravity_chaos.start_gravity_chaos(p, positive_only=False)
    left = p.get_buff("gravity_chaos").level
    p.get_buff("gravity_chaos").state.wait = 0
    monkeypatch.setattr(gravity_chaos.random, "choice", lambda seq: (1, 0))
    gravity_chaos.gravity_chaos_turn(g, p)
    assert p.get_buff("gravity_chaos").level == left - 1
