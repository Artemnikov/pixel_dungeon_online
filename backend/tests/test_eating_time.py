"""Food.eatingTime (items/food/Food.java, Berry.java, SupplyRation.java): one
shortened time for any of the six meal talents, never stacking, in real-time
and turn rooms."""

import pytest

from app.engine.dungeon.constants import TileType
from app.engine.entities.base import Position
from app.engine.entities.items.consumables import Berry, Food, Pasty, SupplyRation
from app.engine.entities.talent_enum import Talent
from app.engine.game.constants import TICK_DURATION
from app.engine.manager import GameInstance
from app.engine.turn.instance import TurnBasedGameInstance

MEAL_TALENTS = {
    "warrior": Talent.IRON_STOMACH,
    "mage": Talent.ENERGIZING_MEAL,
    "rogue": Talent.MYSTICAL_MEAL,
    "huntress": Talent.INVIGORATING_MEAL,
    "duelist": Talent.FOCUSED_MEAL,
    "cleric": Talent.ENLIGHTENING_MEAL,
}
OTHER_FOODS = [Food(id="f", name="Ration"), Pasty(id="p"), SupplyRation(id="s")]


def _hero(cls, game_cls=GameInstance):
    g = game_cls("eat")
    g.players = {}
    floor = g._get_or_create_floor(1)
    floor.grid = [[TileType.FLOOR for _ in range(10)] for _ in range(10)]
    floor.mobs.clear()
    floor.rebuild_flags()
    p = g.add_player("h", "Hero", cls)
    p.pos = Position(x=5, y=5)
    p.floor_id = 1
    if game_cls is TurnBasedGameInstance:
        g.update_tick(TICK_DURATION)
    return g, p


def _set(p, **points):
    for name, pts in points.items():
        p.talent_info.talents[name] = pts


@pytest.mark.parametrize("cls", MEAL_TALENTS)
def test_every_meal_talent_takes_two_turns_off(cls):
    g, p = _hero(cls)
    assert g.eating_time(p, Food(id="f", name="Ration")) == 3.0
    _set(p, **{MEAL_TALENTS[cls]: 1})
    assert g.eating_time(p, Food(id="f", name="Ration")) == 1.0
    assert g.eating_time(p, Pasty(id="p")) == 1.0
    assert g.eating_time(p, Berry(id="b")) == 0.0
    assert g.eating_time(p, SupplyRation(id="s")) == 0.0


def test_two_meal_talents_do_not_stack():
    g, p = _hero("rogue")
    _set(p, **{Talent.MYSTICAL_MEAL: 2, Talent.IRON_STOMACH: 1, Talent.ENERGIZING_MEAL: 1,
               Talent.INVIGORATING_MEAL: 2, Talent.FOCUSED_MEAL: 1, Talent.ENLIGHTENING_MEAL: 1})
    assert g.eating_time(p, Food(id="f", name="Ration")) == 1.0
    assert g.eating_time(p, Berry(id="b")) == 0.0


def test_no_meal_talent_keeps_base_times():
    g, p = _hero("mage")
    _set(p, **{Talent.EMPOWERING_MEAL: 2})
    assert [g.eating_time(p, f) for f in OTHER_FOODS] == [3.0, 3.0, 1.0]
    assert g.eating_time(p, Berry(id="b")) == 1.0


@pytest.mark.parametrize("game_cls", [GameInstance, TurnBasedGameInstance], ids=["realtime", "turn"])
def test_eating_spends_the_shortened_time(game_cls):
    g, p = _hero("mage", game_cls)
    _set(p, **{Talent.ENERGIZING_MEAL: 1, Talent.EMPOWERING_MEAL: 1})
    food = Food(id="f1", name="Ration")
    p.belongings.backpack.collect(food)
    spent = []
    g.spend_hero = lambda player, turns: spent.append(turns)
    g.execute_item_action(p.id, food.id, "EAT")
    assert spent == [1.0]


def test_turn_room_charges_the_hero_the_shortened_time():
    g, p = _hero("mage", TurnBasedGameInstance)
    _set(p, **{Talent.ENERGIZING_MEAL: 1})
    food = Food(id="f1", name="Ration")
    p.belongings.backpack.collect(food)
    actor = g._player_actors[p.id]
    actor.spent = None
    g.execute_item_action(p.id, food.id, "EAT")
    assert actor.spent == 1.0
