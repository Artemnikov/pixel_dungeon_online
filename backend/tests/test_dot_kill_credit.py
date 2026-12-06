"""A hero's damage-over-time on a mob is tagged with her, so a DoT kill credits her (Wealth, Bounty Hunter)."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.actions import _SHATTER_HANDLERS
from app.engine.entities.mobs import Rat
from app.engine.entities.player import CharacterClass
from app.engine.entities.wands import WandOfCorrosion
from app.engine.game.blobs import tick_blob_areas
from app.engine.game.constants import GAS_TICK_INTERVAL
from app.engine.game.dot_death import _dot_killer
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def room(request):
    g = request.param("dot")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR] * 20 for _ in range(20)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", CharacterClass.MAGE)
    p.pos = Position(x=2, y=2)
    p.floor_id = 1
    return g, floor, p


def _mob(floor, x=8, y=8, mid="m"):
    mob = Rat(id=mid, pos=Position(x=x, y=y), hp=500, max_hp=500, faction=Faction.DUNGEON)
    floor.mobs[mid] = mob
    return mob


def _tick(g, floor, n=3):
    for _ in range(n):
        tick_blob_areas({1: floor}, g.players, 1.0, GAS_TICK_INTERVAL)


class _Potion:
    def __init__(self, effect):
        self.effect = effect


def _killer(g, floor, mob):
    return _dot_killer(g, mob, floor)


def test_a_thrown_liquid_flame_credits_the_thrower_for_burning(room):
    g, floor, p = room
    mob = _mob(floor)
    _SHATTER_HANDLERS["liquid_flame"](g, p, _Potion("liquid_flame"), 8, 8)
    _tick(g, floor)
    assert mob.has_buff("burning") and _killer(g, floor, mob) is p


def test_fire_spreading_from_a_heros_fire_keeps_her_credit(room):
    g, floor, p = room
    for x in range(9, 15):
        floor.grid[8][x] = TileType.FLOOR_GRASS
    floor.rebuild_flags()
    mob = _mob(floor, x=14, y=8)
    _SHATTER_HANDLERS["liquid_flame"](g, p, _Potion("liquid_flame"), 9, 8)
    _tick(g, floor, 40)
    assert mob.has_buff("burning") and _killer(g, floor, mob) is p


def test_a_thrown_corrosive_gas_credits_the_thrower_for_corrosion(room):
    g, floor, p = room
    mob = _mob(floor)
    _SHATTER_HANDLERS["corrosive_gas"](g, p, _Potion("corrosive_gas"), 8, 8)
    _tick(g, floor)
    assert mob.has_buff("corrosion") and _killer(g, floor, mob) is p


def test_a_caustic_brew_credits_the_thrower_for_ooze(room):
    g, floor, p = room
    mob = _mob(floor)
    _SHATTER_HANDLERS["caustic_brew"](g, p, _Potion("caustic_brew"), 8, 8)
    assert mob.has_buff("ooze") and _killer(g, floor, mob) is p


def test_an_unstable_brew_gas_or_fire_is_the_throwers(room, monkeypatch):
    g, floor, p = room
    mob = _mob(floor)
    monkeypatch.setattr("app.engine.entities.items.actions.random.choice", lambda seq: "corrosive_gas")
    _SHATTER_HANDLERS["unstable_brew"](g, p, _Potion("unstable_brew"), 8, 8)
    _tick(g, floor)
    assert _killer(g, floor, mob) is p


def test_a_drunk_dragons_breath_blob_is_the_drinkers(room):
    from app.engine.game.potion_effects import potion_effect
    g, floor, p = room
    _mob(floor, x=3, y=2)
    potion_effect("dragons_breath").apply(g, p, None, None, None)
    assert any(b.get("owner") == p.id for b in floor.blob_areas.values() if b["type"] == "fire")


def test_wand_of_corrosion_gas_and_ooze_are_the_zappers(room, monkeypatch):
    g, floor, p = room
    mob = _mob(floor)
    wand = WandOfCorrosion(id="w")
    monkeypatch.setattr("app.engine.entities.wands.utility._random.random", lambda: 0.0)
    wand.on_hit(p, mob, 1, floor=floor, add_event=lambda *a, **k: None)
    assert mob.has_buff("ooze") and _killer(g, floor, mob) is p


def test_a_burning_mob_seeds_fire_that_stays_the_heros(room):
    g, floor, p = room
    floor.grid[8][8] = TileType.FLOOR_GRASS
    floor.rebuild_flags()
    mob = _mob(floor)
    mob.add_buff("burning", duration=8.0, level=1, stack_mode="extend")
    mob.buffs.get("burning").source_id = p.id
    g._ignite_floor_if_flammable(mob, floor, 1)
    assert floor.blob_areas[f"burning_footprint_{mob.id}"]["owner"] == p.id


def test_merging_fire_keeps_an_owner(room):
    from app.engine.game.blobs import _merge_same_type_blobs
    g, floor, p = room
    floor.blob_areas["a"] = {"type": "fire", "cells": {(1, 1), (1, 2)}, "volume": {(1, 1): 3, (1, 2): 3}}
    floor.blob_areas["b"] = {"type": "fire", "cells": {(5, 5)}, "volume": {(5, 5): 3}, "owner": p.id}
    _merge_same_type_blobs(floor, "fire")
    assert floor.blob_areas["a"]["owner"] == p.id
