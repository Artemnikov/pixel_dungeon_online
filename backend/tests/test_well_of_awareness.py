"""WaterOfAwareness.affectHero / affectItem: only the worn items identify, every secret is discovered and Awareness
shows the heaps' surroundings; an unidentified item that lands in the well is identified, an identified one bounces."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.models import TrapInfo
from app.engine.entities.base import Position
from app.engine.entities.items.actions import action_throw
from app.engine.entities.items.artifacts import HornOfPlenty
from app.engine.entities.items.consumables import Ration
from app.engine.entities.items.equip import Armor, Dagger
from app.engine.entities.items.potions import PotionOfStrength
from app.engine.entities.trinkets import ShardOfOblivion
from app.engine.entities.wands import WandOfMagicMissile
from app.engine.game import shard_of_oblivion as shard
from app.engine.game.constants import AWARENESS_DURATION
from app.engine.game.visited_cells import mind_vision_cells
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance

WELL = (7, 5)


@pytest.fixture(params=[GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def scene(request):
    g = request.param("awareness")
    hero = g.add_player("h", "Hero", "warrior")
    floor = g._get_or_create_floor(hero.floor_id)
    floor.grid = [[TileType.FLOOR] * 14 for _ in range(14)]
    floor.mobs.clear()
    floor.items.clear()
    floor.traps.clear()
    floor.hidden_doors = {}
    floor.grid[WELL[1]][WELL[0]] = TileType.WELL
    floor.generation_meta["magic_wells"] = [{"pos": WELL, "water_type": "awareness", "used": False}]
    floor.rebuild_flags()
    hero.belongings.backpack.items.clear()
    hero.pos = Position(x=5, y=5)
    return g, floor, hero


def _unknown(item):
    item.level_known = False
    item.cursed_known = False
    return item


def _drink(g, floor, hero):
    g.events.clear()
    g._drink_from_well(hero, floor, floor.floor_id, *WELL)


def test_only_the_worn_items_identify(scene):
    g, floor, hero = scene
    worn = _unknown(Dagger(id="worn"))
    hero.belongings.weapon = worn
    armor = _unknown(Armor(name="Cloth Armor", tier=1, strength_requirement=10, id="armor"))
    hero.belongings.armor = armor
    carried = _unknown(Dagger(id="carried"))
    potion = _unknown(PotionOfStrength(id="pot"))
    hero.belongings.backpack.collect(carried)
    hero.belongings.backpack.collect(potion)
    _drink(g, floor, hero)
    assert worn.is_identified() and armor.is_identified()
    assert not carried.is_identified() and not potion.is_identified()
    assert carried.cursed_known and not carried.level_known


def test_with_the_shard_worn_gear_is_only_made_ready_but_an_artifact_identifies(scene):
    g, floor, hero = scene
    hero.belongings.backpack.collect(ShardOfOblivion(id="shard"))
    worn = _unknown(Dagger(id="worn"))
    worn.uses_left_to_id = 5.0
    hero.belongings.weapon = worn
    horn = _unknown(HornOfPlenty(id="horn"))
    hero.belongings.artifact = horn
    _drink(g, floor, hero)
    assert not worn.is_identified() and shard.ready_to_identify(worn)
    assert horn.is_identified()
    assert any("worn items are now all ready" in e["data"].get("text", "") for e in g.events if e["type"] == "MESSAGE")


def test_every_secret_on_the_level_is_discovered(scene):
    g, floor, hero = scene
    floor.hidden_doors[(1, 1)] = TileType.DOOR
    floor.grid[1][1] = TileType.SECRET_DOOR
    floor.grid[12][12] = TileType.SECRET_TRAP
    floor.traps[(12, 12)] = TrapInfo(x=12, y=12, trap_type="alarm_trap", hidden=True, active=True)
    floor.rebuild_flags()
    _drink(g, floor, hero)
    assert floor.grid[1][1] == TileType.DOOR and not floor.hidden_doors
    assert floor.grid[12][12] == TileType.TRAP and not floor.traps[(12, 12)].hidden
    assert floor.grid[WELL[1]][WELL[0]] == TileType.FLOOR


def test_awareness_senses_the_cells_around_every_heap_and_expires(scene):
    g, floor, hero = scene
    far = PotionOfStrength(id="far", pos=Position(x=12, y=12))
    floor.items["far"] = far
    assert (12, 12) not in mind_vision_cells(g, hero, floor)
    _drink(g, floor, hero)
    buff = hero.get_buff("awareness")
    assert buff is not None and buff.remaining == AWARENESS_DURATION
    assert {(11, 11), (12, 12), (13, 13)} <= mind_vision_cells(g, hero, floor)
    visited = floor.visited[hero.id]
    assert visited[12 * floor.width + 12]
    hero.remove_buff("awareness")
    assert (12, 12) not in mind_vision_cells(g, hero, floor)


def test_a_thrown_unidentified_item_is_identified_and_uses_the_well_up(scene):
    g, floor, hero = scene
    wand = _unknown(WandOfMagicMissile(id="wand"))
    hero.belongings.backpack.collect(wand)
    g.events.clear()
    action_throw(g, hero, wand, *WELL)
    assert floor.items["wand"].is_identified()
    assert floor.generation_meta["magic_wells"][0]["used"] is True
    assert floor.grid[WELL[1]][WELL[0]] == TileType.FLOOR
    assert not hero.has_buff("awareness")


def test_a_thrown_identified_item_bounces_to_a_neighbouring_cell(scene):
    g, floor, hero = scene
    food = Ration(id="food")
    hero.belongings.backpack.collect(food)
    action_throw(g, hero, food, *WELL)
    landed = floor.items["food"].pos
    assert max(abs(landed.x - WELL[0]), abs(landed.y - WELL[1])) == 1
    assert floor.generation_meta["magic_wells"][0]["used"] is False
    assert floor.grid[WELL[1]][WELL[0]] == TileType.WELL


def test_a_thrown_unknown_item_under_the_shard_is_only_made_ready(scene):
    g, floor, hero = scene
    hero.belongings.backpack.collect(ShardOfOblivion(id="shard"))
    wand = _unknown(WandOfMagicMissile(id="wand"))
    hero.belongings.backpack.collect(wand)
    action_throw(g, hero, wand, *WELL)
    landed = floor.items["wand"]
    assert not landed.is_identified() and shard.ready_to_identify(landed)
