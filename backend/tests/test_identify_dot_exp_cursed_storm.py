"""Scroll of Identify on wands, exp for DoT kills, the Cursed Wand geyser and Storm Clouds not pressing cells."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.models import TrapInfo
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.actions import _SHATTER_HANDLERS, action_throw
from app.engine.entities.items.potions import PotionOfStormClouds
from app.engine.entities.mobs import Rat
from app.engine.entities.scroll_actions import _apply_identify
from app.engine.entities.wands import WandOfMagicMissile
from app.engine.entities.wands import cursed_dispatcher
from app.engine.game import geyser
from app.engine.game.blobs import seed_storm_clouds, tick_blob_areas
from app.engine.game.constants import GAS_TICK_INTERVAL
from app.engine.game.dot_death import finish_dot_kill, tag_dot_source
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def scene(request):
    g = request.param("misc")
    hero = g.add_player("h", "Hero", "warrior")
    floor = g._get_or_create_floor(hero.floor_id)
    floor.grid = [[TileType.FLOOR] * 14 for _ in range(14)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.plants.clear()
    floor.custom_tiles = []
    floor.rebuild_flags()
    hero.belongings.backpack.items.clear()
    hero.pos = Position(x=1, y=7)
    return g, floor, hero


def _rat(floor, x, y, props=(), hp=500):
    rat = Rat(id="rat", pos=Position(x=x, y=y), hp=hp, max_hp=hp, faction=Faction.DUNGEON, properties=list(props))
    floor.mobs["rat"] = rat
    return rat


def test_scroll_of_identify_identifies_a_wand_fully(scene):
    g, floor, hero = scene
    wand = WandOfMagicMissile(id="w")
    wand.level_known = wand.cursed_known = wand.cur_charge_known = False
    _apply_identify(g, hero, wand)
    assert wand.cur_charge_known and wand.level_known and wand.is_identified()


def test_a_bleeding_kill_gives_the_tagged_hero_exp(scene):
    g, floor, hero = scene
    rat = _rat(floor, 8, 8, hp=1)
    rat.add_buff("bleeding", duration=5.0, level=3)
    tag_dot_source(rat, hero.id, "bleeding")
    before = (hero.level, hero.experience)
    rat.hp = 0
    rat.is_alive = False
    finish_dot_kill(g, rat, floor.floor_id)
    assert (hero.level, hero.experience) != before


def test_a_dot_kill_with_no_credited_hero_gives_no_exp(scene):
    g, floor, hero = scene
    rat = _rat(floor, 8, 8, hp=1)
    before = (hero.level, hero.experience)
    rat.is_alive = False
    finish_dot_kill(g, rat, floor.floor_id)
    assert (hero.level, hero.experience) == before


def test_the_cursed_wand_geyser_floods_the_bolt_collision_cell(scene, monkeypatch):
    g, floor, hero = scene
    monkeypatch.setattr(geyser, "random", type("D", (), {"randrange": staticmethod(lambda n: 1),
                                                         "choice": staticmethod(lambda s: s[0])}))
    mob = _rat(floor, 6, 7)
    wand = WandOfMagicMissile(id="w")
    cursed_dispatcher._geyser(g, hero, wand, 9, 7, floor, False)
    assert floor.grid[7][5] == TileType.FLOOR_WATER and floor.grid[7][6] == TileType.FLOOR_WATER
    assert floor.grid[7][9] == TileType.FLOOR
    assert any(e["type"] == "GEYSER_SPLASH" and (e["data"]["x"], e["data"]["y"]) == (6, 7) for e in g.events)
    assert mob.hp == 500


def test_a_stormcloud_throw_does_not_press_the_cell_but_floods_it(scene):
    g, floor, hero = scene
    floor.grid[7][6] = TileType.TRAP
    floor.traps[(6, 7)] = TrapInfo(x=6, y=7, trap_type="alarm_trap", hidden=False, active=True)
    floor.rebuild_flags()
    potion = PotionOfStormClouds(id="p")
    hero.belongings.backpack.collect(potion)
    g.events.clear()
    action_throw(g, hero, potion, 6, 7)
    assert not any(e["type"] == "TRAP_TRIGGERED" for e in g.events)
    assert floor.traps[(6, 7)].active
    blob = next(b for b in floor.blob_areas.values() if b["type"] == "storm_cloud")
    assert blob["volume"][(6, 7)] == 120
    g.sim_unit, g.sim_ticks = 1.0, GAS_TICK_INTERVAL
    events = tick_blob_areas({floor.floor_id: floor}, g.players, 1.0, GAS_TICK_INTERVAL)
    assert floor.grid[7][6] == TileType.FLOOR_WATER and (6, 7) not in floor.traps
    assert any(e["type"] == "MAP_PATCH" for e in events)


def test_storm_cloud_seeds_extra_volume_at_the_centre_for_solid_neighbours(scene):
    g, floor, hero = scene
    floor.grid[7][7] = TileType.WALL
    floor.rebuild_flags()
    seed_storm_clouds(floor, (6, 7))
    vol = next(b for b in floor.blob_areas.values() if b["type"] == "storm_cloud")["volume"]
    assert vol[(6, 7)] == 240 and (7, 7) not in vol and vol[(5, 7)] == 120


def test_a_stormcloud_scalds_a_fiery_mob_for_toxic_gas_damage(scene):
    g, floor, hero = scene
    elemental = _rat(floor, 6, 7, props=["FIERY"])
    seed_storm_clouds(floor, (6, 7))
    tick_blob_areas({floor.floor_id: floor}, g.players, 1.0, GAS_TICK_INTERVAL)
    assert elemental.hp == 499
