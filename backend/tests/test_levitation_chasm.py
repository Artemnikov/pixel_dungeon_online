"""A levitating hero crosses a chasm without the jump prompt, and falls when levitation
ends over one, in real-time and turn rooms.

Java references: actors/buffs/Levitation.java (attachTo/detach -> Level.occupyCell),
actors/Char.java (flying), levels/features/Chasm.java (heroFall, heroLand)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.game.constants import MAX_FLOOR_ID
from app.engine.game.tick_steps import run_buff_upkeep
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("levitation-chasm")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 8 for _ in range(8)]
    floor.grid[3][4] = TileType.CHASM
    floor.grid[3][5] = TileType.CHASM
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", "warrior")
    p.pos = Position(x=3, y=3)
    p.floor_id = 1
    p.hp = p.max_hp = 100
    g.flush_events()
    return g, floor, p


def _events(g, kind):
    return [e for e in g.flush_events() if e["type"] == kind]


def test_a_walking_hero_is_still_asked_before_jumping(room):
    g, floor, p = room
    g.move_entity(p.id, 1, 0)
    assert (p.pos.x, p.pos.y) == (3, 3)
    assert p.pending_chasm_fall == (4, 3)
    assert len(_events(g, "CHASM_PROMPT")) == 1


def test_a_levitating_hero_walks_over_a_chasm_without_a_prompt(room):
    g, floor, p = room
    p.add_buff("levitation", duration=20.0)
    g.move_entity(p.id, 1, 0)
    g.move_entity(p.id, 1, 0)
    assert (p.pos.x, p.pos.y) == (5, 3)
    assert p.pending_chasm_fall is None
    assert p.floor_id == 1
    assert not _events(g, "CHASM_PROMPT")


def test_levitation_ending_over_a_chasm_drops_the_hero_a_floor(room):
    g, floor, p = room
    p.add_buff("levitation", duration=20.0)
    g.move_entity(p.id, 1, 0)
    g.flush_events()
    run_buff_upkeep(g, p, floor, 1, True, 25.0)
    assert not p.has_buff("levitation")
    assert p.floor_id == 2
    assert p.has_buff("cripple") and p.has_buff("bleeding")
    assert p.hp < p.max_hp
    assert len(_events(g, "CHASM_FALL")) == 1


def test_levitation_ending_on_solid_ground_keeps_the_hero_on_the_floor(room):
    g, floor, p = room
    p.add_buff("levitation", duration=20.0)
    run_buff_upkeep(g, p, floor, 1, True, 25.0)
    assert p.floor_id == 1
    assert p.hp == p.max_hp


def test_levitation_with_time_left_does_not_drop_the_hero(room):
    g, floor, p = room
    p.add_buff("levitation", duration=20.0)
    g.move_entity(p.id, 1, 0)
    run_buff_upkeep(g, p, floor, 1, True, 5.0)
    assert p.floor_id == 1 and p.has_buff("levitation")


def test_a_stale_jump_prompt_cannot_be_confirmed_while_levitating(room):
    g, floor, p = room
    g.move_entity(p.id, 1, 0)
    assert p.pending_chasm_fall == (4, 3)
    p.add_buff("levitation", duration=20.0)
    g.confirm_chasm_fall(p.id, 4, 3)
    assert p.floor_id == 1 and p.pending_chasm_fall is None


def test_the_bottom_floor_has_nowhere_to_fall(room):
    g, floor, p = room
    deep = g._get_or_create_floor(MAX_FLOOR_ID)
    deep.grid = [row[:] for row in floor.grid]
    deep.rebuild_flags()
    p.floor_id = MAX_FLOOR_ID
    p.add_buff("levitation", duration=20.0)
    g.move_entity(p.id, 1, 0)
    run_buff_upkeep(g, p, deep, MAX_FLOOR_ID, True, 25.0)
    assert p.floor_id == MAX_FLOOR_ID
