"""GeyserTrap.activate and AquaBrew.shatter: water floods the cells within two steps, fire is put out, every adjacent
character is thrown two cells away, the one on the trap along a random or aimed line."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.models import TrapInfo
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.actions import action_throw
from app.engine.entities.items.potions import AquaBrew
from app.engine.entities.mobs import Rat
from app.engine.game import geyser
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


class _Dice:
    def __init__(self, cell_roll=1, pick=0):
        self.cell_roll, self.pick = cell_roll, pick

    def randrange(self, n):
        return self.cell_roll

    def choice(self, seq):
        return seq[self.pick]


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def scene(request):
    g = request.param("geyser")
    hero = g.add_player("h", "Hero", "warrior")
    floor = g._get_or_create_floor(hero.floor_id)
    floor.grid = [[TileType.FLOOR] * 14 for _ in range(14)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.custom_tiles = []
    floor.rebuild_flags()
    hero.pos = Position(x=1, y=7)
    return g, floor, hero


def _rat(floor, x, y, mid="rat", props=()):
    rat = Rat(id=mid, pos=Position(x=x, y=y), hp=500, max_hp=500, faction=Faction.DUNGEON,
              properties=list(props))
    floor.mobs[mid] = rat
    return rat


def _geyser_trap(g, floor, x, y):
    floor.grid[y][x] = TileType.TRAP
    floor.traps[(x, y)] = TrapInfo(x=x, y=y, trap_type="geyser_trap", hidden=False, active=True)
    floor.rebuild_flags()


def _patched_tiles(g):
    tiles = {}
    for e in g.events:
        if e["type"] == "MAP_PATCH":
            for t in e["data"]["tiles"]:
                tiles[(t["x"], t["y"])] = t["tile"]
    return tiles


def test_the_trap_floods_two_steps_around_without_electricity(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(cell_roll=1))
    _geyser_trap(g, floor, 6, 7)
    floor.grid[6][6] = TileType.FLOOR_GRASS
    floor.blob_areas["fire"] = {"type": "fire", "cells": {(7, 7), (12, 7)}, "volume": {(7, 7): 4, (12, 7): 4}}
    hero.pos = Position(x=6, y=7)
    g.events.clear()

    g._trigger_trap_if_needed(floor, hero, floor.floor_id)

    for y in range(5, 10):
        for x in range(4, 9):
            assert floor.grid[y][x] == TileType.FLOOR_WATER, (x, y)
    assert floor.grid[7][3] == TileType.FLOOR and floor.grid[7][9] == TileType.FLOOR
    assert (6, 7) not in floor.traps
    assert _patched_tiles(g)[(6, 7)] == TileType.FLOOR_WATER
    assert floor.blob_areas["fire"]["cells"] == {(12, 7)}
    assert not any(b["type"] == "electricity" for b in floor.blob_areas.values())
    assert any(e["type"] == "GEYSER_SPLASH" for e in g.events)


def test_the_outer_ring_floods_only_on_two_rolls_in_three(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(cell_roll=0))
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert floor.grid[7][9] == TileType.FLOOR
    assert floor.grid[7][8] == TileType.FLOOR_WATER and floor.grid[8][8] == TileType.FLOOR_WATER


def test_walls_doors_and_custom_tiles_stay_dry(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(cell_roll=1))
    floor.grid[7][8] = TileType.WALL
    floor.grid[8][7] = TileType.DOOR
    floor.grid[6][7] = TileType.FLOOR
    floor.custom_tiles = [{"texture": "t", "x": 6, "y": 6, "w": 1, "h": 1, "tiles": [[3]]}]
    floor.rebuild_flags()
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert floor.grid[7][8] == TileType.WALL
    assert floor.grid[8][7] == TileType.DOOR
    assert floor.grid[6][6] == TileType.FLOOR
    assert floor.grid[7][7] == TileType.FLOOR_WATER


def test_an_adjacent_character_is_thrown_two_cells_directly_away(scene):
    g, floor, hero = scene
    rat = _rat(floor, 8, 7)
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert (rat.pos.x, rat.pos.y) == (10, 7)
    assert any(e["type"] == "PUSH" and e["data"]["target"] == "rat" for e in g.events)


def test_a_thrown_character_that_hits_a_wall_is_hurt_and_paralysed(scene):
    g, floor, hero = scene
    floor.grid[7][10] = TileType.WALL
    floor.rebuild_flags()
    rat = _rat(floor, 8, 7)
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert (rat.pos.x, rat.pos.y) == (9, 7)
    assert rat.hp < 500 and rat.has_buff("paralysis")


def test_a_fiery_neighbour_is_scalded_for_two_thirds_and_its_burning_put_out(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "normal_int_range", lambda lo, hi: 20)
    elemental = _rat(floor, 8, 7, props=["FIERY"])
    elemental.add_buff("burning", duration=4.0)
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert elemental.hp == 500 - int(20 * 0.67)
    assert not elemental.has_buff("burning")


def test_a_fiery_character_on_the_trap_takes_the_full_bomb_damage(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "normal_int_range", lambda lo, hi: 20)
    elemental = _rat(floor, 7, 7, props=["FIERY"])
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert elemental.hp == 480


def test_a_hero_on_the_trap_is_thrown_two_cells_away_from_a_hazard(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(pick=0))
    for x in range(14):
        floor.grid[8][x] = TileType.CHASM
    floor.rebuild_flags()
    hero.pos = Position(x=7, y=7)
    hero.add_buff("burning", duration=4.0)
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert max(abs(hero.pos.x - 7), abs(hero.pos.y - 7)) == 2
    assert hero.pos.y <= 7
    assert not hero.has_buff("burning")


def test_a_mob_on_the_trap_is_thrown_toward_a_random_neighbour(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(pick=4))
    rat = _rat(floor, 7, 7)
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert (rat.pos.x, rat.pos.y) == (9, 7)


def test_a_mob_killed_by_the_knockback_dies_normally(scene, monkeypatch):
    g, floor, hero = scene
    floor.grid[7][10] = TileType.WALL
    floor.rebuild_flags()
    rat = _rat(floor, 8, 7)
    rat.hp = 1
    deaths = []
    monkeypatch.setattr(g, "handle_mob_death", lambda mob, *a: deaths.append(mob.id))
    geyser.activate_geyser(g, floor, floor.floor_id, 7, 7)
    assert not rat.is_alive and deaths == ["rat"]
    assert any(e["type"] == "DEATH" and e["data"]["target"] == "rat" for e in g.events)


def _throw_brew(g, floor, hero, tx, ty):
    brew = AquaBrew(id="brew")
    hero.belongings.backpack.collect(brew)
    g.events.clear()
    action_throw(g, hero, brew, tx, ty)


def test_aqua_brew_floods_and_knocks_the_target_along_the_throw(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(cell_roll=1))
    rat = _rat(floor, 6, 7)
    _throw_brew(g, floor, hero, 6, 7)
    assert floor.grid[7][6] == TileType.FLOOR_WATER and floor.grid[5][6] == TileType.FLOOR_WATER
    assert (rat.pos.x, rat.pos.y) == (8, 7)
    assert not any(e["type"] == "SPLASH" for e in g.events)


def test_aqua_brew_does_not_press_the_cell_but_the_flood_disarms_a_trap(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", _Dice(cell_roll=1))
    floor.grid[7][6] = TileType.TRAP
    floor.traps[(6, 7)] = TrapInfo(x=6, y=7, trap_type="alarm_trap", hidden=False, active=True)
    floor.rebuild_flags()
    _throw_brew(g, floor, hero, 6, 7)
    assert (6, 7) not in floor.traps
    assert floor.grid[7][6] == TileType.FLOOR_WATER
    assert not any(e["type"] == "TRAP_TRIGGERED" for e in g.events)


def test_aqua_brew_kill_credits_the_thrower(scene, monkeypatch):
    g, floor, hero = scene
    floor.grid[7][9] = TileType.WALL
    floor.rebuild_flags()
    rat = _rat(floor, 7, 7)
    rat.hp = 1
    killers = []
    monkeypatch.setattr("app.engine.game.dot_death.roll_drops", lambda mob, *a, **k: killers.append(k["killer"]) or [])
    _throw_brew(g, floor, hero, 6, 7)
    assert not rat.is_alive and killers == [hero]
