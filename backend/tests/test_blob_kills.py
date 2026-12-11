"""A mob a blob kills takes the whole `Mob.die` path: DEATH event, death hooks, loot with the releasing hero's
credit, and her exp (ToxicGas.evolve -> Char.damage -> Mob.die)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.mobs import Rat
from app.engine.game.constants import GAS_TICK_INTERVAL
from app.engine.game.terrain_primitives import _create_gas
from app.engine.game.tick_steps import run_blob_round_upkeep
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request, monkeypatch):
    g = request.param("blob-kill")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 20 for _ in range(20)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    hero = g.add_player("h", "Hero", "mage")
    hero.pos = Position(x=2, y=2)
    hero.floor_id = 1
    g.sim_unit = 1.0
    g.sim_ticks = GAS_TICK_INTERVAL
    killers = []

    def roll_drops(mob, *args, **kwargs):
        killers.append(kwargs.get("killer"))
        return []

    monkeypatch.setattr("app.engine.game.dot_death.roll_drops", roll_drops)
    deaths = []
    original = g.handle_mob_death
    monkeypatch.setattr(g, "handle_mob_death", lambda mob, *a: (deaths.append(mob.id), original(mob, *a)))
    return g, floor, hero, killers, deaths


def _doomed_rat(floor, x=8, y=8):
    rat = Rat(id="rat", pos=Position(x=x, y=y), hp=1, max_hp=1, faction=Faction.DUNGEON)
    floor.mobs[rat.id] = rat
    return rat


def _run(g):
    g.events.clear()
    run_blob_round_upkeep(g, [1])


def test_a_mob_killed_by_a_heros_toxic_gas_dies_normally_with_her_credit(room):
    g, floor, hero, killers, deaths = room
    rat = _doomed_rat(floor)
    _create_gas(floor, (8, 8), 20, "toxic_gas", owner=hero.id)
    exp_before = hero.experience + hero.level * 1000
    _run(g)
    assert not rat.is_alive
    assert deaths == [rat.id]
    assert any(e["type"] == "DEATH" and e["data"]["target"] == rat.id for e in g.events)
    assert killers == [hero]
    assert hero.experience + hero.level * 1000 > exp_before


def test_toxic_gas_nobody_released_kills_without_credit_or_exp(room):
    g, floor, hero, killers, deaths = room
    rat = _doomed_rat(floor)
    _create_gas(floor, (8, 8), 20, "toxic_gas")
    exp_before = hero.experience
    _run(g)
    assert not rat.is_alive
    assert deaths == [rat.id]
    assert killers == [None]
    assert hero.experience == exp_before


def test_an_electricity_blob_kill_goes_through_the_same_death_path(room):
    g, floor, hero, killers, deaths = room
    rat = _doomed_rat(floor)
    floor.grid[8][8] = TileType.FLOOR_WATER
    floor.rebuild_flags()
    floor.blob_areas["electric_trap_8_8"] = {"type": "electricity", "cells": {(8, 8)}, "volume": {(8, 8): 3},
                                       "tick_counter": 0, "origin": (8, 8), "owner": hero.id}
    _run(g)
    assert not rat.is_alive
    assert deaths == [rat.id]
    assert killers == [hero]


def test_a_pylon_energy_kill_goes_through_the_same_death_path(room):
    g, floor, hero, killers, deaths = room
    floor.grid[14][8] = TileType.FLOOR_WATER
    floor.rebuild_flags()
    rat = _doomed_rat(floor, 8, 14)
    rat.hp = 1
    floor.blob_areas["pylon"] = {"type": "pylon_energy", "cells": {(8, 14)}, "volume": {(8, 14): 1},
                                 "tick_counter": GAS_TICK_INTERVAL - 1}
    _run(g)
    assert not rat.is_alive
    assert deaths == [rat.id]
