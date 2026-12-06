"""Repulsion.java: the attacker is thrown along a MAGIC_BOLT Ballistica, closing doors and hurting on collision."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.armors.armor_glyphs import apply_glyph_proc
from app.engine.entities.base import Position
from app.engine.entities.items.equip import Armor, ArmorEnchantment
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    g = make_open_game(14, 14) if request.param == "realtime" else TurnBasedGameInstance("repulse")
    g.players = {}
    floor = g._get_or_create_floor(1)
    if request.param == "turn":
        floor.grid = [[TileType.FLOOR] * 14 for _ in range(14)]
        floor.mobs.clear()
        floor.rebuild_flags()
    p = g.add_player("h", "Hero", CharacterClass.WARRIOR)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    armor = Armor(name="Cloth Armor", tier=1, strength_requirement=10)
    armor.enchantment = ArmorEnchantment(type="repulsion")
    p.belongings.armor = armor
    return g, floor, p, armor


def _proc(g, floor, p, armor, attacker, events):
    return apply_glyph_proc("repulsion", p, attacker, armor, 5, floor.mobs, 5, 5, floor,
                            add_event=lambda *a, **k: events.append((a[0], a[1])), game=g)


def _rat(floor, x, y):
    rat = Rat(id="r", pos=Position(x=x, y=y), hp=100, max_hp=100)
    floor.mobs["r"] = rat
    return rat


def test_attacker_is_thrown_two_cells_along_the_line_away(room, monkeypatch):
    g, floor, p, armor = room
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.0)
    rat = _rat(floor, 6, 6)
    events = []
    _proc(g, floor, p, armor, rat, events)
    assert (rat.pos.x, rat.pos.y) == (8, 8)
    assert [k for k, _ in events] == ["PUSH", "REPULSION_PROC"]
    assert rat.hp == 100


def test_a_wall_behind_the_attacker_stops_and_hurts_it(room, monkeypatch):
    g, floor, p, armor = room
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.0)
    floor.grid[5][8] = TileType.WALL
    floor.rebuild_flags()
    rat = _rat(floor, 6, 5)
    _proc(g, floor, p, armor, rat, [])
    assert (rat.pos.x, rat.pos.y) == (7, 5)
    assert rat.hp < 100 and rat.has_buff("paralysis")


def test_a_non_adjacent_attacker_is_not_thrown(room, monkeypatch):
    g, floor, p, armor = room
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.0)
    rat = _rat(floor, 8, 5)
    _proc(g, floor, p, armor, rat, [])
    assert (rat.pos.x, rat.pos.y) == (8, 5)


def test_a_failed_roll_does_nothing(room, monkeypatch):
    g, floor, p, armor = room
    monkeypatch.setattr("app.engine.entities.armors.armor_glyphs.random.random", lambda: 0.99)
    rat = _rat(floor, 6, 5)
    _proc(g, floor, p, armor, rat, [])
    assert (rat.pos.x, rat.pos.y) == (6, 5)
