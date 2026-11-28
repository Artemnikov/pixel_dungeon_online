from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Faction, Position
from app.engine.entities.items.consumables import Gold, Key
from app.engine.entities.mobs import Mimic
from app.engine.game.floor_state import FloorState
from app.engine.manager import GameInstance


def _explore_floor(floor_id=3):
    grid = [[TileType.FLOOR for _ in range(20)] for _ in range(20)]
    floor = FloorState(floor_id=floor_id, grid=grid, rooms=[], mobs={}, items={})
    floor.generation_meta["explore_rooms"] = [
        (0, 0, 6, 6, "EmptyRoom"),
        (6, 0, 12, 6, "StatueRoom"),
        (12, 0, 18, 6, "EmptyRoom"),
    ]
    return floor


def _item(floor, cls, x, y, **kw):
    item = cls(id=f"{cls.__name__}-{x}-{y}", pos=Position(x=x, y=y), **kw)
    item.levelgen = True
    floor.items[item.id] = item
    return item


def test_explore_percent_counts_missed_rooms():
    game = GameInstance("score-explore")
    floor = _explore_floor()
    assert game.level_explore_percent(floor) == 1.0

    unseen = _item(floor, Gold, 2, 2, quantity=5)
    assert game.level_explore_percent(floor) == 0.5
    unseen.seen = True
    assert game.level_explore_percent(floor) == 1.0

    key = _item(floor, Key, 3, 3)
    key.seen = True
    assert game.level_explore_percent(floor) == 0.5

    floor.mobs["m"] = Mimic(id="m", pos=Position(x=14, y=2), faction=Faction.DUNGEON)
    assert game.level_explore_percent(floor) == 0.2

    floor.grid[6][9] = TileType.LOCKED_DOOR
    floor.generation_meta["levelgen_statue_ids"] = []
    assert game.level_explore_percent(floor) == 0.0


def test_runtime_drops_do_not_count():
    game = GameInstance("score-runtime")
    floor = _explore_floor()
    drop = Gold(id="g", pos=Position(x=2, y=2), quantity=3)
    floor.items[drop.id] = drop
    assert game.level_explore_percent(floor) == 1.0


def test_boss_floor_is_not_explore_scored():
    game = GameInstance("score-boss")
    assert game.level_explore_percent(_explore_floor(floor_id=5)) is None


def test_calculate_score_matches_spd_formula():
    game = GameInstance("score-formula")
    player = game.add_player("p", "P", "mage")
    game.floors = {}
    player.belongings.backpack.items = []
    player.level = 10
    player.floors_explored = 12
    player.gold_collected = 900
    game.floors_explored_pct = {1: 1.0, 2: 0.5, 3: 0.0}
    game.boss_scores = {0: 1000, 1: -300, 2: 0, 3: 0, 4: 0}
    game.quest_scores = {0: 1000, 1: -100, 2: 0, 3: 4000, 4: 0}

    b = game._score_breakdown(player, victory=False)
    held = game._held_item_value(player)
    assert b["progress_score"] == 10 * 12 * 65
    assert b["treasure_score"] == 900 + held
    assert b["explore_score"] == round(1.0 * 150) + round(0.5 * 150) + 0
    assert b["boss_score"] == 1000 and b["quest_score"] == 5000
    base = b["progress_score"] + b["treasure_score"] + b["explore_score"] + 6000
    assert b["total_score"] == base and b["win_multiplier"] is None

    game.game_won = True
    assert game._score_breakdown(player, victory=True)["total_score"] == int(base * 2.0)
    game.ascended = True
    game.challenges = {"stronger_bosses"}
    won = game._score_breakdown(player, victory=True)
    assert won["win_multiplier"] == 2.5 and won["challenge_multiplier"] == 1.25
    assert won["total_score"] == int(base * 2.5 * 1.25)


def test_gold_pickup_counts_toward_gold_collected():
    game = GameInstance("score-gold")
    player = game.add_player("p", "P")
    floor = game._get_or_create_floor(1)
    gold = Gold(id="g", pos=Position(x=player.pos.x, y=player.pos.y), quantity=42)
    floor.items[gold.id] = gold
    game.pickup_floor_items(player.id)
    assert player.gold_collected == 42


def test_quest_awards():
    game = GameInstance("score-quests")
    game.add_quest_score(0, 1000)
    game.add_quest_score(0, -50)
    assert game.quest_scores[0] == 950
