"""Skeleton.die: the bone explosion goes through doubled DR, its own reductions and Char.damage."""

import pytest

from app.engine.entities.base import Position
from app.engine.entities.buffs import add_buff
from app.engine.entities.mobs import Rat, Skeleton
from app.engine.entities.player import CharacterClass
from app.engine.game.constants import TICK_DURATION
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(12, 12) if request.param == "realtime" else TurnBasedGameInstance("burst")
    g.players = {}
    floor = g._get_or_create_floor(1)
    if request.param == "turn":
        from app.engine.dungeon.constants import TileType
        floor.grid = [[TileType.FLOOR] * 12 for _ in range(12)]
        floor.mobs.clear()
        floor.rebuild_flags()
        g.update_tick(TICK_DURATION)
    return g, floor


def _hero(g, x=5, y=5, cls=CharacterClass.WARRIOR):
    p = g.add_player("h", "Hero", cls)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    p.belongings.armor = None
    p.dr_min = p.dr_max = 0
    return p


def _burst(floor, players, x=6, y=5):
    skel = Skeleton(id="s", pos=Position(x=x, y=y))
    skel.is_alive = False
    skel.die(floor_mobs=floor.mobs, tile_x=x, tile_y=y, players=players)
    return skel


def test_burst_hits_all_eight_neighbours_but_not_cells_at_range_two(room):
    g, floor = room
    near = _hero(g, 5, 5)
    far = g.add_player("f", "Far", CharacterClass.WARRIOR)
    far.pos = Position(x=8, y=5)
    far.floor_id = 1
    far.hp = far.max_hp = 100
    far.dr_min = far.dr_max = 0
    _burst(floor, [near, far])
    assert near.hp < 100 and far.hp == 100


def test_burst_is_reduced_by_doubled_dr(room, monkeypatch):
    from app.engine.game import skeleton_burst
    g, floor = room
    p = _hero(g)
    monkeypatch.setattr(type(p), "dr_roll", lambda self: 5)
    monkeypatch.setattr(skeleton_burst, "normal_int_range", lambda lo, hi: 12)
    _burst(floor, [p])
    assert p.hp == 98


def test_burst_goes_through_shields(room):
    g, floor = room
    p = _hero(g)
    p.add_shield("test", 1000)
    _burst(floor, [p])
    assert p.hp == 100 and p.get_shield("test").amount < 1000


def test_burst_damages_neighbouring_mobs(room):
    g, floor = room
    rat = Rat(id="r", pos=Position(x=6, y=6), hp=100, max_hp=100)
    floor.mobs["r"] = rat
    _burst(floor, [])
    assert rat.hp < 100


def test_holy_ward_blocks_two_or_six_for_a_paladin(room, monkeypatch):
    from app.engine.game import skeleton_burst
    g, floor = room
    p = _hero(g, cls=CharacterClass.CLERIC)
    add_buff(p.buffs, "holy_ward", 50.0)
    monkeypatch.setattr(skeleton_burst, "normal_int_range", lambda lo, hi: 10)
    _burst(floor, [p])
    assert p.hp == 100 - (10 - 2)


def test_shield_of_light_from_this_skeleton_blocks_twice(room, monkeypatch):
    from app.engine.game import skeleton_burst
    g, floor = room
    p = _hero(g)
    add_buff(p.buffs, "shield_of_light_tracker", 5.0, level=2, source_id="s")
    monkeypatch.setattr(skeleton_burst, "normal_int_range", lambda lo, hi: lo)
    _burst(floor, [p])
    assert p.hp == 100 - max(0, 6 - 3 - 3)
    p.hp = 100
    p.buffs.get("shield_of_light_tracker").source_id = "other"
    _burst(floor, [p])
    assert p.hp == 100 - 6
