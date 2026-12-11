"""Per-hero `Level.visited` (Dungeon.observe) gating Flash.java and WarpBeacon.java targets."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.player import CharacterClass
from app.engine.entities.subclasses import ArmorAbilityType
from app.engine.entities.talent_enum import Talent
from app.engine.game.visited_cells import is_visited_or_mapped
from app.engine.game.warp_beacon import WarpBeaconArmorAbility
from app.engine.turn.instance import TurnBasedGameInstance
from tests.conftest import make_open_game
from tests.test_cleric_ascended import _ascend, _cleric

WALL_X = 7


def _room(kind):
    g = make_open_game(20, 20) if kind == "realtime" else TurnBasedGameInstance("v-room")
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 20 for _ in range(20)]
    for y in range(2, 9):
        floor.grid[y][WALL_X] = TileType.WALL
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.rebuild_flags()
    g.players = {}
    return g, floor


@pytest.fixture(params=["realtime", "turn"])
def room(request):
    return _room(request.param)


def _mage(g, x, y):
    p = g.add_player("m", "Mage", CharacterClass.MAGE)
    p.pos = Position(x=x, y=y)
    p.floor_id = 1
    p.armor_ability = ArmorAbilityType.WARP_BEACON
    p.armor_charge = 100.0
    p.talent_info.talents[Talent.REMOTE_BEACON] = 3
    return p


def test_visited_records_the_field_of_view_per_hero(room):
    g, floor = room
    a = _cleric(g, 3, 5, pid="a")
    b = _cleric(g, 12, 5, pid="b")
    g.get_state("a")
    g.get_state("b")
    assert is_visited_or_mapped(g, a, floor, 3, 8) and not is_visited_or_mapped(g, a, floor, 10, 5)
    assert is_visited_or_mapped(g, b, floor, 10, 5) and not is_visited_or_mapped(g, b, floor, 3, 8)
    assert len(floor.visited["a"]) == 400


def test_visited_persists_after_the_hero_moves_on(room):
    g, floor = room
    a = _cleric(g, 3, 5)
    g.get_state("c")
    a.pos = Position(x=12, y=5)
    assert is_visited_or_mapped(g, a, floor, 3, 5)


def test_flash_refuses_cells_never_seen_and_accepts_mapped_ones(room):
    g, floor = room
    p = _cleric(g, 6, 5, **{Talent.FLASH: 3})
    _ascend(g, p)
    assert not g.cast_spell(p, "flash", 9, 5)
    assert (p.pos.x, p.pos.y) == (6, 5)
    floor.mapped = True
    floor.mapped_tiles = [(9, 5)]
    assert g.cast_spell(p, "flash", 9, 5)
    assert (p.pos.x, p.pos.y) == (9, 5)


def test_flash_accepts_a_previously_visited_cell(room):
    g, floor = room
    p = _cleric(g, 9, 5, **{Talent.FLASH: 3})
    _ascend(g, p)
    g.get_state("c")
    p.pos = Position(x=6, y=5)
    assert g.cast_spell(p, "flash", 9, 5)


def test_warp_beacon_target_must_be_visited_or_mapped(room):
    g, floor = room
    p = _mage(g, 6, 5)
    ability = WarpBeaconArmorAbility()
    assert not ability.use(g, p, 9, 5)
    assert p.warp_beacon is None and p.armor_charge == 100.0
    floor.mapped = True
    floor.mapped_tiles = [(9, 5)]
    assert ability.use(g, p, 9, 5)
    assert (p.warp_beacon.x, p.warp_beacon.y) == (9, 5)


def test_warping_trap_wipes_visited_up_close(room):
    from app.engine.game.world import _trap_warping
    g, floor = room
    a = _cleric(g, 3, 5, pid="a")
    _cleric(g, 3, 15, pid="far")
    g.get_state("a")
    g.get_state("far")
    _trap_warping(g, floor, a, 1, True, [])
    assert "a" not in floor.visited and "far" in floor.visited
